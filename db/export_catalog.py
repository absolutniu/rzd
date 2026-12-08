# -*- coding: utf-8 -*-
"""
Экспортирует ПОЛНУЮ базу rzd.db в JSON-пакет для сайта-каталога (прототипа).
Один вагон -> одна запись specs, независимо от того, в какой из 11 таблиц
характеристик (gondola_char, tank_char, ... dump_car_char) она физически лежит.

Запуск: python export_catalog.py
Результат: catalog_data.json рядом со скриптом.
"""
import json
import sqlite3
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE = Path(__file__).parent
DB_PATH = BASE / "rzd.db"
OUT_PATH = BASE.parent / "docs" / "data" / "catalog_data.json"
PHOTOS_DIR = BASE.parent / "docs" / "photos"
LOGOS_MANIFEST = BASE.parent / "docs" / "logos" / "manifest.json"  # пишет build_logos.py
ILLUSTRATIONS = BASE.parent / "docs" / "illustrations" / "manifest.json"  # пишет build_illustrations.py

# таблица характеристик -> её "тип семейства" (T00x), для приоритета при разборе конфликтов
CHAR_TABLES = {
    "gondola_char": "T001",
    "tank_char": "T002",
    "hopper_char": "T003",
    "universal_platform_char": "T004",
    "fitting_platform_char": "T004",
    "timber_platform_char": "T004",
    "rolled_metal_platform_char": "T004",
    "other_platform_char": "T004",
    "covered_wagon_char": "T005",
    "reefer_char": "T006",
    "dump_car_char": "T007",
}
# порядок предпочтения таблиц внутри T004 при неоднозначности (2 вагона на 256 - крайний случай)
PLATFORM_PRIORITY = ["universal_platform_char", "fitting_platform_char", "timber_platform_char",
                      "rolled_metal_platform_char", "other_platform_char"]


def main():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    def rows(sql, params=()):
        cur.execute(sql, params)
        return [dict(r) for r in cur.fetchall()]

    def clean_specs(d):
        return {k: v for k, v in d.items() if k != "vagon_id" and v is not None}

    # ---- характеристики: по каждому вагону подобрать нужную таблицу ----
    specs_by_vagon = {}
    for table, type_id in CHAR_TABLES.items():
        for r in rows(f"SELECT * FROM {table}"):
            vid = r["vagon_id"]
            candidate = (table, clean_specs(r))
            if vid not in specs_by_vagon:
                specs_by_vagon[vid] = candidate
                continue
            # конфликт: уже есть запись для этого вагона из другой таблицы
            prev_table, prev_specs = specs_by_vagon[vid]
            cur.execute("SELECT vagon_type_id FROM vagons WHERE id=?", (vid,))
            vtype = cur.fetchone()[0]
            prev_matches = CHAR_TABLES[prev_table] == vtype
            new_matches = type_id == vtype
            if new_matches and not prev_matches:
                specs_by_vagon[vid] = candidate
            elif new_matches == prev_matches:
                # оба (не)совпадают по типу - берём более полную запись,
                # при равенстве - по PLATFORM_PRIORITY
                if len(candidate[1]) > len(prev_specs):
                    specs_by_vagon[vid] = candidate
                elif len(candidate[1]) == len(prev_specs) and table in PLATFORM_PRIORITY and prev_table in PLATFORM_PRIORITY:
                    if PLATFORM_PRIORITY.index(table) < PLATFORM_PRIORITY.index(prev_table):
                        specs_by_vagon[vid] = candidate

    # ---- справочники ----
    vagon_types = rows("SELECT id, name FROM vagon_types")
    vagon_kinds = rows("SELECT id, vagon_type_id, name FROM vagon_kinds")
    railways = rows("SELECT id, name FROM railways")
    repair_types = rows("SELECT id, name FROM repair_types")
    repair_holdings = rows("SELECT id, full_name, short_name, country, enterprise_type, website, telegram FROM repair_holdings")
    repair_holding_contacts = {}  # holdingId -> [{name, phone, email}]
    for r in rows("SELECT holding_id, contact_name, phone, email FROM repair_holding_contacts"):
        repair_holding_contacts.setdefault(r["holding_id"], []).append({
            "name": r["contact_name"], "phone": r["phone"], "email": r["email"],
        })
    features = rows("SELECT id, name FROM vagon_features")
    container_sizes = rows("SELECT id, name FROM container_sizes")

    manufacturers = rows("""
        SELECT id, parent_id, full_name, short_name, country, region, city, enterprise_type,
               produces_25tf_vagons, website, telegram_1, telegram_2, telegram_3, stamp_number
        FROM manufacturers
    """)
    mfr_cap = {r["manufacturer_id"]: r for r in rows("SELECT * FROM manufacturer_capacity")}
    mfr_types = {}
    mfr_type_ids = {}
    for r in rows("""SELECT mvt.manufacturer_id, vt.id as type_id, vt.name FROM manufacturer_vagon_types mvt
                      JOIN vagon_types vt ON vt.id = mvt.vagon_type_id"""):
        mfr_types.setdefault(r["manufacturer_id"], []).append(r["name"])
        mfr_type_ids.setdefault(r["manufacturer_id"], []).append(r["type_id"])
    logos = json.loads(LOGOS_MANIFEST.read_text(encoding="utf-8")) if LOGOS_MANIFEST.exists() else {}
    for m in manufacturers:
        cap = mfr_cap.get(m["id"])
        m["capacity"] = cap["capacity_thousand_vagons_year"] if cap else None
        m["staff"] = cap["staff_thousand"] if cap else None
        m["capYear"] = cap["data_year"] if cap else None
        m["vagonTypes"] = mfr_types.get(m["id"], [])
        m["vagonTypeIds"] = mfr_type_ids.get(m["id"], [])
        logo = logos.get(m["id"])
        m["logo"] = logo["file"] if logo else None
        m["logoPlate"] = logo["plate"] if logo else None

    manufacturer_departments = rows("SELECT id, name, sort_order FROM manufacturer_departments ORDER BY sort_order")

    manufacturer_output = {}  # mfrId -> [{year, volume, share}]
    for r in rows("""SELECT manufacturer_id, year, volume_thousand_vagons, share_percent
                      FROM manufacturer_output ORDER BY manufacturer_id, year"""):
        manufacturer_output.setdefault(r["manufacturer_id"], []).append({
            "year": r["year"], "volume": r["volume_thousand_vagons"], "share": r["share_percent"],
        })

    manufacturer_contacts = {}  # mfrId -> [{deptId, name, phone, email, primaryForVagonCard}]
    for r in rows("""SELECT manufacturer_id, department_id, contact_name, phone, email, is_primary_for_vagon_card
                      FROM manufacturer_contacts ORDER BY manufacturer_id"""):
        manufacturer_contacts.setdefault(r["manufacturer_id"], []).append({
            "deptId": r["department_id"], "name": r["contact_name"], "phone": r["phone"], "email": r["email"],
            "primary": r["is_primary_for_vagon_card"] == "да",
        })

    bogies = rows("""SELECT id, model, model_note, manufacturer_id, axle_load_tf, axle_load_kn,
                             rd9246_manufacturer_label FROM bogies""")
    vagon_bogie = {}
    for r in rows("SELECT vagon_id, bogie_id FROM vagon_bogies"):
        vagon_bogie.setdefault(r["vagon_id"], []).append(r["bogie_id"])

    # ---- запчасти: часть (Z) -> комплект (ZT) -> деталь (X), чертежи (YU) ----
    vagon_parts = rows("SELECT id, name FROM vagon_parts ORDER BY id")
    part_kits = rows("SELECT id, part_id AS partId, name FROM part_kits ORDER BY id")
    part_details = rows("SELECT id, kit_id AS kitId, name FROM part_details ORDER BY id")
    drawings = {}  # YU -> {n, kit, det, mfrId, mfr}
    for r in rows("""SELECT id, kit_id, detail_id, number, manufacturer_id, manufacturer_label
                      FROM drawings ORDER BY id"""):
        drawings[r["id"]] = {"n": r["number"], "kit": r["kit_id"], "det": r["detail_id"],
                             "mfrId": r["manufacturer_id"], "mfr": r["manufacturer_label"]}
    bogie_kit_drawings = {}  # bogie_id -> [[drawingId, fromManufacturer(0/1)], ...]
    for r in rows("SELECT bogie_id, drawing_id, from_manufacturer FROM bogie_kit_drawings ORDER BY id"):
        bogie_kit_drawings.setdefault(r["bogie_id"], []).append([r["drawing_id"], r["from_manufacturer"]])
    vagon_kit_drawings = {}  # vagon_id -> [[drawingId, fromManufacturer], ...]
    for r in rows("SELECT vagon_id, drawing_id, from_manufacturer FROM vagon_kit_drawings ORDER BY id"):
        vagon_kit_drawings.setdefault(r["vagon_id"], []).append([r["drawing_id"], r["from_manufacturer"]])

    # Прил.Е РД 32 ЦВ 052-2009: чертежи при производстве конкретной модели тележки (это и есть
    # «от производителя тележки») + чертёж тележки в сборе + общий ремонтный список по комплекту
    # (запасной вариант для тележек, которых нет в «Тележ-Комплект (черт)» Excel-основы)
    bogie_assembly_drawings = {}
    for r in rows("SELECT bogie_id, drawing_number FROM bogie_drawings ORDER BY bogie_id, id"):
        bogie_assembly_drawings.setdefault(r["bogie_id"], []).append(r["drawing_number"])
    bogie_production = {}  # bogie_id -> [[kitId, detailId|null, drawingNumber], ...]
    for r in rows("""SELECT bogie_id, kit_id, detail_id, drawing_number FROM bogie_components
                      ORDER BY bogie_id, kit_id, detail_id, sort_order"""):
        bogie_production.setdefault(r["bogie_id"], []).append([r["kit_id"], r["detail_id"], r["drawing_number"]])
    repair_fallback = {}  # "ZT001" | "ZT004/X010" -> [drawingNumber, ...]
    for r in rows("""SELECT kit_id, detail_id, drawing_number FROM component_repair_drawings
                      ORDER BY kit_id, detail_id, sort_order"""):
        key = r["kit_id"] + (f"/{r['detail_id']}" if r["detail_id"] else "")
        repair_fallback.setdefault(key, []).append(r["drawing_number"])

    # скрытые депо (show_on_site = 0) остаются в базе, но на сайт не выгружаются — вместе со связанными строками
    depots = rows("""
        SELECT id, holding_id, name, stamp_code, railway_id, adjoining_station, station_code,
               latitude, longitude, website, registration_date, inn, address,
               stamp_status, cert_number, cert_valid_until, cert_url, map_icon
        FROM depots WHERE show_on_site = 1
    """)
    shown = "depot_id IN (SELECT id FROM depots WHERE show_on_site = 1)"
    depot_competencies = rows(f"SELECT depot_id, repair_type_id, vagon_type_id, vagon_kind_id, note FROM depot_competencies WHERE {shown}")
    depot_authorizations = rows(f"SELECT depot_id, repair_type_id, vagon_id, note FROM depot_authorizations WHERE {shown}")
    depot_services = rows("SELECT id, name FROM depot_services ORDER BY id")
    depot_service_links = rows(f"SELECT depot_id, service_id, note FROM depot_service_links WHERE {shown}")
    depot_contacts = {}
    for r in rows(f"SELECT depot_id, contact_name, phone, email FROM depot_contacts WHERE {shown} ORDER BY id"):
        depot_contacts.setdefault(r["depot_id"], []).append({
            "name": r["contact_name"], "phone": r["phone"], "email": r["email"],
        })

    feature_links = {}
    for r in rows("SELECT vagon_id, feature_id FROM vagon_feature_links"):
        feature_links.setdefault(r["vagon_id"], []).append(r["feature_id"])

    certs = {}
    for r in rows("SELECT vagon_id, id, cert_number, valid_from, valid_to, status FROM certificates"):
        certs[r["vagon_id"]] = {"id": r["id"], "number": r["cert_number"], "from": r["valid_from"],
                                 "to": r["valid_to"], "status": r["status"]}

    overhaul = {}
    for r in rows("""SELECT vagon_id, criterion, dr_after_build_years, dr_after_build_km_thousand,
                             dr_after_dr_years, dr_after_dr_km_thousand, dr_after_kr_years,
                             dr_after_kr_km_thousand, kr_after_build_years, kr_after_kr_years
                      FROM vagon_overhaul_intervals ORDER BY vagon_id, id"""):
        overhaul.setdefault(r["vagon_id"], []).append({
            "c": r["criterion"], "drBuild": r["dr_after_build_years"], "drBuildKm": r["dr_after_build_km_thousand"],
            "drDr": r["dr_after_dr_years"], "drDrKm": r["dr_after_dr_km_thousand"],
            "drKr": r["dr_after_kr_years"], "drKrKm": r["dr_after_kr_km_thousand"],
            "krBuild": r["kr_after_build_years"], "krKr": r["kr_after_kr_years"],
        })

    platform_containers = {}
    for r in rows("SELECT vagon_id, container_size_id FROM platform_containers"):
        platform_containers.setdefault(r["vagon_id"], []).append(r["container_size_id"])

    cargo_types = rows("SELECT id, name, etsng_code FROM cargo_types")
    vagon_cargo = [[r["vagon_id"], r["cargo_id"]] for r in rows("SELECT vagon_id, cargo_id FROM vagon_cargo")]

    # ---- вагоны ----
    vagons = []
    illustrations = json.loads(ILLUSTRATIONS.read_text(encoding="utf-8")) if ILLUSTRATIONS.exists() else {}
    for v in rows("""
        SELECT id, vagon_type_id, vagon_kind_id, model, model_note, manufacturer_id, kd_number,
               accounting_specialization, europallet_count, requires_authorization, axle_load_25,
               smgr_code, tu_number
        FROM vagons ORDER BY id
    """):
        table, specs = specs_by_vagon.get(v["id"], (None, {}))
        bogie_ids = vagon_bogie.get(v["id"], [])
        has_photo = (PHOTOS_DIR / f"{v['id']}.jpg").exists()
        illus = illustrations.get(v["id"], {})
        vagons.append({
            "id": v["id"],
            "typeId": v["vagon_type_id"],
            "kindId": v["vagon_kind_id"],
            "model": v["model"],
            "modelNote": v["model_note"],
            "mfrId": v["manufacturer_id"],
            "kdNumber": v["kd_number"],
            "tuNumber": v["tu_number"],
            "smgrCode": v["smgr_code"],
            "specialization": v["accounting_specialization"],
            "europallets": v["europallet_count"],
            "requiresAuth": v["requires_authorization"] == "да",
            "axle25": v["axle_load_25"] == "да",
            "specs": specs,
            "bogieId": bogie_ids[0] if bogie_ids else None,
            "bogieIds": bogie_ids,
            "featureIds": feature_links.get(v["id"], []),
            "cert": certs.get(v["id"]),
            "overhaul": overhaul.get(v["id"], []),
            "cargoIds": None,  # заполним ниже из vagon_cargo (экономим место, не дублируем)
            "containerIds": platform_containers.get(v["id"]),
            "photo": f"photos/{v['id']}.jpg" if has_photo else None,
            "photoThumb": f"photos/thumb/{v['id']}.jpg" if has_photo else None,
            # рисунок «тип × предприятие» (вместо фото, если на сайте включён WAGON_PICS = "illustration")
            "illustration": illus.get("src"),
            "illustrationThumb": illus.get("thumb"),
        })

    vagon_cargo_map = {}
    for vid, cid in vagon_cargo:
        vagon_cargo_map.setdefault(vid, []).append(cid)
    for v in vagons:
        v["cargoIds"] = vagon_cargo_map.get(v["id"], [])

    bundle = {
        "vagonTypes": vagon_types,
        "vagonKinds": vagon_kinds,
        "manufacturers": manufacturers,
        "manufacturerDepartments": manufacturer_departments,
        "manufacturerOutput": manufacturer_output,
        "manufacturerContacts": manufacturer_contacts,
        "bogies": bogies,
        "depots": depots,
        "railways": railways,
        "repairTypes": repair_types,
        "repairHoldings": repair_holdings,
        "repairHoldingContacts": repair_holding_contacts,
        "depotCompetencies": depot_competencies,
        "depotAuthorizations": depot_authorizations,
        "depotServices": depot_services,
        "depotServiceLinks": depot_service_links,
        "depotContacts": depot_contacts,
        "features": features,
        "containerSizes": container_sizes,
        "cargoTypes": cargo_types,
        "vagonCargoLinks": vagon_cargo,
        "vagons": vagons,
        "vagonParts": vagon_parts,
        "partKits": part_kits,
        "partDetails": part_details,
        "drawings": drawings,
        "bogieKitDrawings": bogie_kit_drawings,
        "vagonKitDrawings": vagon_kit_drawings,
        "bogieAssemblyDrawings": bogie_assembly_drawings,
        "bogieProduction": bogie_production,
        "repairFallback": repair_fallback,
    }

    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(bundle, f, ensure_ascii=False, separators=(",", ":"))

    size_kb = OUT_PATH.stat().st_size / 1024
    photos_count = sum(1 for v in vagons if v["photo"])
    print(f"vagons: {len(vagons)} (с фото: {photos_count})")
    print(f"manufacturers: {len(manufacturers)} (с логотипом: {sum(1 for m in manufacturers if m['logo'])})")
    print(f"depots: {len(depots)}")
    print(f"cargoTypes: {len(cargo_types)}, vagonCargoLinks: {len(vagon_cargo)}")
    print(f"depotCompetencies: {len(depot_competencies)}, depotAuthorizations: {len(depot_authorizations)}")
    print(f"bogies: {len(bogies)}, drawings: {len(drawings)}, bogieKitDrawings: "
          f"{sum(len(v) for v in bogie_kit_drawings.values())}, vagonKitDrawings: "
          f"{sum(len(v) for v in vagon_kit_drawings.values())}")
    print(f"-> {OUT_PATH}  ({size_kb:.0f} KB)")


if __name__ == "__main__":
    main()

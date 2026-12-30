/* ============================================================
   Карточка вагона: #/vagon/W002
   ============================================================ */
const PART_LINKS = [ // часть вагона -> подпись в блоке «Запчасти для ремонта»
  ["Z003", "тормозного оборудования"],
  ["Z002", "автосцепного устройства"],
  ["Z004", "кузова и рамы вагона"],
];

// нормативы — строками, критерии (единичный / комбинированный) — столбцами; одинаковые значения КР — одной ячейкой
function overhaulTableHTML(rows) {
  if (!rows || !rows.length) return `<p class="no-data">данные по межремонтным срокам не внесены для этой модели</p>`;
  const years = y => y == null ? null : Number.isInteger(y) ? pl(y, "год", "года", "лет") : `${fmtNum(y)} года`;
  const cell = (y, km) => y == null && km == null ? "—" : [years(y), km != null ? `${fmtNum(km)} тыс. км` : null].filter(Boolean).join(" / ");
  const crit = rows.map(r => r.c);
  const norms = [
    ["ДР после постройки", r => cell(r.drBuild, r.drBuildKm)],
    ["ДР после ДР", r => cell(r.drDr, r.drDrKm)],
    ["ДР после КР", r => cell(r.drKr, r.drKrKm)],
    ["КР после постройки", r => cell(r.krBuild, null)],
    ["КР после КР", r => cell(r.krKr, null)],
  ].filter(([, get]) => rows.some(r => get(r) !== "—"));
  const head = c => /^един/i.test(c) ? "Единич. критерий" : /^комб/i.test(c) ? "Комб. критерий" : c;
  return `<div class="scroll-x"><table class="overhaul">
    <thead><tr><th>Нормативы</th>${crit.map(c => `<th>${esc(head(c))}</th>`).join("")}</tr></thead>
    <tbody>${norms.map(([name, get]) => {
      const vals = rows.map(get);
      return `<tr><td class="nm">${name}</td>${vals.every(v => v === vals[0]) && vals.length > 1 ? `<td colspan="${vals.length}" class="merged">${vals[0]}</td>` : vals.map(v => `<td>${v}</td>`).join("")}</tr>`;
    }).join("")}</tbody>
  </table></div>`;
}

function cargoChipsHTML(ids, uid, page = 24) {
  if (!ids.length) return `<p class="no-data">перечень перевозимых грузов не внесён — уточняйте у производителя</p>`;
  const chip = cid => `<span class="tag-chip alt link" onclick="nav(catalogHash({cargo:['${cid}']}))" title="Все модели, которые перевозят этот груз">${esc(CARGO_BY_ID.get(cid).name)}</span>`;
  return `<div class="tags" id="${uid}">${ids.slice(0, page).map(chip).join("")}<span class="more" style="display:none">${ids.slice(page).map(chip).join("")}</span></div>
    ${ids.length > page ? `<button class="more-link" onclick="const m=document.querySelector('#${uid} .more'); m.style.display='contents'; this.remove();">показать все ${ids.length}</button>` : ""}`;
}

function bogieLinesHTML(v) {
  const ids = v.bogieIds && v.bogieIds.length ? v.bogieIds : (v.bogieId ? [v.bogieId] : []);
  if (!ids.length) return `<p class="no-data">тележка не указана в источнике</p>`;
  return ids.map(id => {
    const b = BOGIE_BY_ID.get(id);
    if (!b) return "";
    const load = b.axle_load_tf ? `${fmtNum(b.axle_load_tf)} тс${b.axle_load_kn ? ` (${fmtNum(b.axle_load_kn)} кН)` : ""}` : "—";
    const note = b.model_note || (b.axle_load_tf >= 25 ? "повышенная нагрузка" : "типовая нагрузка");
    return `<div class="bogie-line">
      <span class="m">${esc(b.model)}</span><span class="l">${load}</span>
      <button class="to" onclick="nav('#/parts/Z001/${b.id}')" title="Чертежи и запчасти тележки">запчасти<b>→</b></button>
      <span class="s">${esc(bogieMfrLabel(b) || "")}</span><span class="s c">${esc(note)}</span>
    </div>`;
  }).join("");
}
function bogieMfrLabel(b) { return b ? (b.manufacturer_id ? mfrShort(b.manufacturer_id) : b.rd9246_manufacturer_label) : null; }

function purchaseHTML(v) {
  const m = MFR_BY_ID.get(v.mfrId);
  const ids = [v.mfrId, m?.parent_id].filter(Boolean);
  const c = ids.flatMap(id => DATA.manufacturerContacts[id] || []).find(c => c.primary);
  if (!c) return `<p class="no-data">контакт отдела продаж не внесён</p>`;
  return `<div class="contact-name">${esc(c.name)}</div>
    ${c.phone ? `<div class="contact-line">${esc(c.phone)}</div>` : ""}
    ${c.email ? `<div class="contact-line">${c.email.split(/[,;]/).map(e => `<a href="mailto:${esc(e.trim())}">${esc(e.trim())}</a>`).join(", ")}</div>` : ""}`;
}

function repairStatsHTML(v) {
  const info = depotsForVagon(v);
  const by = rt => {
    const ds = [...info.depots].filter(([, set]) => set.has(rt)).map(([id]) => DEPOT_BY_ID.get(id)).filter(Boolean);
    return { d: ds.length, r: new Set(ds.map(d => d.railway_id).filter(Boolean)).size };
  };
  const dr = by("RT001"), kr = by("RT002");
  // ремонт по авторизации и авторизованных депо нет — честные нули, а не «не внесены»
  if (!dr.d && !kr.d && info.mode !== "direct") return `<p class="no-data">данные о депо для этой модели пока не внесены</p>`;
  const row = (k, s) => `<div class="row"><span class="kind">${k}</span><span class="w">в</span><span class="num"><b>${s.d}</b><span>${plural(s.d, "депо", "депо", "депо")}</span></span><span class="w">на</span><span class="num"><b>${s.r}</b><span>${plural(s.r, "дороге", "дорогах", "дорогах")}</span></span></div>`;
  const both = info.mode === "direct";  // по авторизации — обе строки всегда, даже с нулями
  return `<div class="repair-stat">${dr.d || both ? row("ДР", dr) : ""}${kr.d || both ? row("КР", kr) : ""}</div>
    <p class="caption" style="font-size:12.5px;margin-top:10px">${info.mode === "direct" ? (info.depots.size ? "по авторизации на эту модель" : "ремонт по авторизации на модель — авторизованных депо пока нет") : `по компетенции депо для рода «${esc(kindName(v) || TYPE_META[v.typeId].name)}»`}</p>
    <div class="bcard-foot"><a class="go-link" href="#/depots/model/${v.id}">подробнее</a></div>`;
}

function partsLinksHTML(v) {
  const vk = DATA.vagonKitDrawings[v.id] || [];
  const byPart = new Map();
  vk.forEach(([did]) => { const d = DATA.drawings[did]; const p = d && KIT_BY_ID.get(d.kit)?.partId; if (p) byPart.set(p, (byPart.get(p) || 0) + 1); });
  const bogie = v.bogieIds?.[0] || v.bogieId;
  const items = [];
  if (bogie) items.push(`<a href="#/parts/Z001/${bogie}">тележки ${esc(BOGIE_BY_ID.get(bogie)?.model || "")}</a>`);
  PART_LINKS.forEach(([pid, label]) => items.push(`<a href="#/parts/${pid}/${v.id}">${label}${byPart.get(pid) ? `<span class="n">${pl(byPart.get(pid), "чертёж", "чертежа", "чертежей")}</span>` : `<span class="n">нет данных</span>`}</a>`));
  return `<div class="parts-links">${items.join("")}</div><div class="bcard-foot"><a class="go-link" href="#/parts">подробнее</a></div>`;
}

function renderVagon(params) {
  const v = VAGON_BY_ID.get(params[0]);
  if (!v) { $("view-vagon").innerHTML = bandHTML("Модель не найдена") + `<div class="wrap"><p class="empty-state">Такой модели нет в каталоге. <a href="#/catalog">Перейти в каталог</a></p></div>`; return; }
  const meta = TYPE_META[v.typeId];
  const kn = kindName(v);
  const fullType = TYPE_BY_ID.get(v.typeId) || meta.name;
  const m = MFR_BY_ID.get(v.mfrId);
  const cert = v.cert;
  const specRows = FIELD_ORDER.filter(k => v.specs[k] != null).map(k => {
    const [label, unit] = FIELD_LABELS[k];
    const raw = v.specs[k];
    return `<div class="row"><dt>${label}</dt><dd>${typeof raw === "number" ? fmtNum(raw) + unit : esc(raw)}</dd></div>`;
  }).join("");
  const cargo = vagonCargoIds(v);
  const containers = (v.containerIds || []).map(id => CONTAINER_BY_ID.get(id)).filter(Boolean);
  const features = (v.featureIds || []).map(id => FEATURE_BY_ID.get(id)).filter(Boolean);

  const crumbs = [["Главная", "#/"], ["Грузовые вагоны", "#/catalog"], [meta.plural, catalogHash({ type: v.typeId })]];
  if (kn) crumbs.push([kn.replace(/^./, c => c.toUpperCase()), catalogHash({ type: v.typeId, kind: v.kindId })]);
  crumbs.push(["модель " + v.model, null]);

  $("view-vagon").innerHTML = bandHTML("Грузовые вагоны") + `<div class="wrap">
    ${crumbsHTML(crumbs)}
    <div class="bento">
      <div class="bcard vhero c6">
        <h1>${esc(fullType)}${kn ? " " + esc(kn) : ""}</h1>
        <div class="model">${esc(v.model)}</div>
        ${v.modelNote ? `<div class="note">(${esc(v.modelNote)})</div>` : ""}
        <div class="vhero-media${wagonPicIsIll(v) ? " ill" : ""}">${wagonPic(v) ? `<img src="${wagonPic(v)}" alt="${esc(meta.name + " " + v.model)}">` : ICONS[v.typeId]}</div>
        <div class="vhero-foot">
          ${saveButton(v.id)}
          ${v.axle25 ? axleBadge("Повышенная осевая нагрузка 25 тс").replace('class="axle-badge"', 'class="axle-badge lg"') : "<span></span>"}
          <a class="btn ghost sm smgr-btn" href="#/smgr/${v.id}">Карточка вагона по СМГР →</a>
          <label class="vcard-compare" style="border:none;padding:0"><input type="checkbox" data-cmp="${v.id}" ${compareSet.has(v.id) ? "checked" : ""} onchange="toggleCompare('${v.id}')"> добавить к сравнению</label>
        </div>
      </div>

      <div class="c6 hero-side">
        <div class="bcard">
          <h3>Общие</h3>
          <dl class="kv-list">
            <div class="kv"><dt>Производитель</dt><dd><a href="#/mfr/${mfrPageId(v.mfrId)}" style="text-decoration:none">${esc(mfrFull(v.mfrId))}</a></dd></div>
            ${v.kdNumber ? `<div class="kv"><dt>Номер КД</dt><dd class="mono">${esc(v.kdNumber)}</dd></div>` : ""}
            ${v.tuNumber ? `<div class="kv"><dt>Номер ТУ</dt><dd class="mono">${esc(v.tuNumber)}</dd></div>` : ""}
            ${v.smgrCode ? `<div class="kv"><dt>Код модели по СМГР</dt><dd class="mono">${esc(v.smgrCode)}</dd></div>` : ""}
            ${v.specialization ? `<div class="kv"><dt>Учётная специализация</dt><dd>${esc(v.specialization)}</dd></div>` : ""}
          </dl>
          ${m?.website ? `<div class="bcard-foot">${siteLink(m.website, "на сайт производителя")}</div>` : ""}
        </div>
        <div class="bcard">
          <h3>Сертификат</h3>
          ${cert ? `<dl class="kv-list">
            <div class="kv"><dt>Статус</dt><dd><span class="status-dot ${certClass(cert.status)}">${esc(certShort(cert.status))}</span></dd></div>
            ${cert.number ? `<div class="kv"><dt>№ сертификата</dt><dd>${esc(cert.number)}</dd></div>` : ""}
            ${cert.to ? `<div class="kv"><dt>Действует до</dt><dd>${fmtDate(cert.to)}</dd></div>` : ""}
          </dl>` : `<p class="no-data">сертификат не внесён</p>`}
        </div>
        <div class="bcard">
          <h3>Тележка вагона</h3>
          ${bogieLinesHTML(v)}
        </div>
        <div class="bcard">
          <h3>Покупка</h3>
          ${purchaseHTML(v)}
        </div>
      </div>

      <div class="bcard c5">
        <h3>Конструктивные особенности</h3>
        ${features.length ? `<div class="tags">${features.map(f => `<span class="tag-chip">${esc(f)}</span>`).join("")}</div>` : `<p class="no-data">особенностей не отмечено</p>`}
      </div>
      <div class="bcard c7">
        <h3>Межремонтные нормативы</h3>
        ${overhaulTableHTML(v.overhaul)}
      </div>

      <div class="bcard c5">
        <h3>Характеристики</h3>
        ${specRows ? `<dl class="spec-table">${specRows}</dl>` : `<p class="no-data">характеристики не внесены</p>`}
      </div>
      <div class="bcard c7">
        <h3>Перевозимые грузы ${cargo.length ? `<span class="n">— ${pl(cargo.length, "наименование", "наименования", "наименований")}</span>` : ""}</h3>
        ${cargoChipsHTML(cargo, "vcargo")}
        ${cargo.length ? `<p class="caption" style="font-size:12px;text-align:right">Клик по грузу — все вагоны каталога, которые его перевозят.</p>` : ""}
      </div>

      <div class="bcard c4">
        <h3>Перевозка контейнеров</h3>
        ${containers.length ? `<div class="container-chips">${containers.map(n => `<span>${esc(n)}</span>`).join("")}</div>`
          : `<p class="no-data">${v.typeId === "T004" ? "типоразмеры контейнеров не внесены" : "не предназначен для перевозки контейнеров"}</p>`}
        ${v.typeId === "T004" || containers.length ? `<p class="caption">для вагонов-платформ</p>` : ""}
      </div>
      <div class="bcard c4">
        <h3>Ремонт</h3>
        ${repairStatsHTML(v)}
      </div>
      <div class="bcard c4">
        <h3>Запчасти для ремонта</h3>
        ${partsLinksHTML(v)}
      </div>
      <div class="bcard c12 kvh" id="kvh-box"><h3>История модели</h3><p class="no-data">загружаем решения КВХ…</p></div>
    </div>
  </div>`;
  kvhState.filter = "all"; kvhState.all = false;
  loadKvh().then(d => { if (location.hash.startsWith(`#/vagon/${v.id}`)) renderKvh(v, d); })
    .catch(() => { const b = $("kvh-box"); if (b) b.innerHTML = `<h3>История модели</h3><p class="no-data">не удалось загрузить решения КВХ</p>`; });
}

/* ---------- История модели: решения Комиссии вагонного хозяйства (docs/data/kvh.json, db/build_kvh.py) ----------
   «Биография» модели: коды в Справочнике моделей грузовых вагонов (СМГР) по изготовителям с годами выпуска и лента
   решений КВХ — согласование и изменения ТУ, внесение в СМГР, новые изготовители, изменения параметров. */
let KVH = null;
const kvhState = { filter: "all", all: false };
const loadKvh = () => KVH ? Promise.resolve(KVH) : fetch("data/kvh.json").then(r => r.json()).then(d => (KVH = d));
const KVH_KIND = { tu: "Согласование ТУ", notice: "Изменение ТУ", smgr_new: "Внесение в СМГР", maker: "Новый изготовитель",
                   smgr: "Изменение в СМГР", paint: "Окраска", class: "Классификатор" };
const KVH_FILTERS = [
  ["all", "Все", () => true],
  ["tu", "ТУ и извещения", e => e.kind === "tu" || e.kind === "notice"],
  ["smgr", "Справочник СМГР", e => ["smgr_new", "smgr", "class", "paint"].includes(e.kind)],
  ["maker", "Изготовители", e => e.kind === "maker"],
  ["no", "Не согласовано", e => e.status === "no"],
];
const kvhYears = c => c.from ? (c.to ? `${c.from}–${c.to}` : `с ${c.from}`) : (c.to ? `по ${c.to}` : "—");

function renderKvh(v, data) {
  const box = $("kvh-box");
  if (!box) return;
  const rec = data[v.id];
  if (!rec || !rec.events.length) { box.innerHTML = `<h3>История модели</h3><p class="no-data">решения Комиссии вагонного хозяйства по модели не внесены</p>`; return; }
  const ev = rec.events, codes = rec.codes;
  const first = Math.min(...[...codes.map(c => c.from), ...ev.map(e => e.year)].filter(Boolean));
  const nNo = ev.filter(e => e.status === "no").length;
  const flt = KVH_FILTERS.find(f => f[0] === kvhState.filter) || KVH_FILTERS[0];
  const list = ev.filter(flt[2]);
  const shown = kvhState.all ? list : list.slice(0, 8);
  const remaining = list.length - shown.length;
  let lastYear = null;
  const evHTML = shown.map(e => {
    const yr = e.year !== lastYear ? `<div class="kvh-year">${e.year || "—"}</div>` : "";
    lastYear = e.year;
    const notice = e.kind === "notice" ? e.doc.replace(/\s*об изменении ТУ\s*$/i, "") : "";
    const makers = e.makers || [];
    const chips = [
      e.dev ? `<span class="kvh-chip"><i>разработчик</i> ${esc(e.dev)}</span>` : "",
      makers.length === 1 && makers[0].name ? `<span class="kvh-chip"><i>изготовитель</i> ${esc(makers[0].name)}${makers[0].code ? ` <b class="mono">код ${esc(makers[0].code)}</b>` : ""}</span>` : "",
      makers.length === 1 && !makers[0].name && makers[0].code ? `<span class="kvh-chip"><i>код СМГР</i> <b class="mono">${esc(makers[0].code)}</b></span>` : "",
      e.tare != null ? `<span class="kvh-chip"><i>мин. масса тары в эксплуатации</i> ${fmtNum(e.tare)} т</span>` : "",
      makers.length === 1 && (makers[0].from || makers[0].to) ? `<span class="kvh-chip"><i>выпуск</i> ${kvhYears(makers[0])}${makers[0].to ? " · снят" : ""}</span>` : "",
    ].join("");
    const many = makers.length > 1 ? `<div class="kvh-makers"><span class="k">для ${pl(makers.length, "изготовителя", "изготовителей", "изготовителей")}:</span>
      ${makers.map(m => `<span class="kvh-chip">${esc(m.name || "—")}${m.code ? ` <b class="mono">${esc(m.code)}</b>` : ""}</span>`).join("")}</div>` : "";
    return `${yr}<div class="kvh-ev ${e.status || ""}">
      <div class="kvh-head"><span class="kvh-kind k-${e.kind}">${KVH_KIND[e.kind] || "Решение"}</span>
        ${e.status === "no" ? `<span class="kvh-st no">✕ не согласовано</span>` : e.status === "ok" ? `<span class="kvh-st ok">✓ согласовано</span>` : ""}</div>
      <div class="kvh-text${e.text.length > 260 ? " clamp" : ""}"${e.text.length > 260 ? ` title="развернуть" onclick="this.classList.toggle('clamp')"` : ""}>${esc(e.text)}</div>
      <div class="kvh-meta">${e.n ? `${e.n}-е заседание КВХ` : "КВХ"}${e.date ? ` · ${esc(e.date)}` : ""}${e.item ? ` · п. ${esc(e.item)}` : ""}${notice ? ` · ${esc(notice)}` : ""}</div>
      ${chips ? `<div class="kvh-chips">${chips}</div>` : ""}${many}
      ${e.note ? `<div class="kvh-note ${e.status === "no" ? "no" : ""}"><b>${e.status === "no" ? "Причина" : "Примечание"}:</b> ${esc(e.note)}</div>` : ""}
    </div>`;
  }).join("");
  box.innerHTML = `<div class="kvh-top"><h3>История модели</h3>
      <div class="kvh-sum">${isFinite(first) ? `<span>в СМГР с <b>${first}</b></span>` : ""}<span><b>${ev.length}</b> ${plural(ev.length, "решение", "решения", "решений")} КВХ</span>
        ${codes.length ? `<span><b>${codes.length}</b> ${plural(codes.length, "код", "кода", "кодов")} СМГР</span>` : ""}${nNo ? `<span class="no"><b>${nNo}</b> не согласовано</span>` : ""}</div></div>
    ${codes.length ? `<div class="kvh-codes"><div class="kvh-sub">Модель в Справочнике моделей грузовых вагонов (СМГР) — по изготовителям</div>
      <div class="scroll-x"><table class="grid-table kvh-codes-t"><thead><tr><th>Код СМГР</th><th>Изготовитель</th><th>Выпуск</th><th class="num">Мин. масса тары<br>в эксплуатации, т</th></tr></thead>
      <tbody>${codes.map(c => `<tr class="${c.code === String(v.smgrCode) ? "this" : ""}"><td class="mono"><b>${esc(c.code)}</b>${c.code === String(v.smgrCode) ? ` <span class="kvh-this">этот вагон</span>` : ""}</td>
        <td>${esc(c.maker || (c.code === String(v.smgrCode) ? mfrFull(v.mfrId) : "—"))}</td><td>${kvhYears(c)}${c.to ? ` <span class="kvh-off">снят с производства</span>` : ""}</td><td class="num">${c.tare != null ? fmtNum(c.tare) : "—"}</td></tr>`).join("")}</tbody></table></div></div>` : ""}
    <div class="kvh-sub" style="margin-top:22px">Решения Комиссии вагонного хозяйства — от новых к старым</div>
    <div class="kvh-filters">${KVH_FILTERS.map(([id, label, fn]) => { const n = ev.filter(fn).length; return n || id === "all" ? `<button class="chip-btn${kvhState.filter === id ? " on" : ""}${id === "no" ? " red" : ""}" onclick="kvhState.filter='${id}'; kvhState.all=false; renderKvh(VAGON_BY_ID.get('${v.id}'), KVH)">${label} <span>${n}</span></button>` : ""; }).join("")}</div>
    <div class="kvh-line">${evHTML || `<p class="no-data">нет решений этого вида</p>`}</div>
    ${remaining > 0 ? `<button class="more-link" onclick="kvhState.all=true; renderKvh(VAGON_BY_ID.get('${v.id}'), KVH)">показать ещё ${pl(remaining, "решение", "решения", "решений")}</button>` : ""}`;
}

/* ---------- Карточка вагона по СМГР: #/smgr/W001 — подраздел в подготовке (заработает после дополнения
   решениями Комиссии вагонного хозяйства, замечания 08.12.2026); пока — что уже известно по СМГР ---------- */
function renderSmgr(params) {
  const v = VAGON_BY_ID.get(params[0]);
  const back = v ? `#/vagon/${v.id}` : "#/catalog";
  const crumbs = [["Главная", "#/"], ["Грузовые вагоны", "#/catalog"]];
  if (v) crumbs.push(["модель " + v.model, back]);
  crumbs.push(["карточка по СМГР", null]);
  $("view-smgr").innerHTML = bandHTML("Карточка вагона по СМГР") + `<div class="wrap">
    ${crumbsHTML(crumbs)}
    <div class="bcard" style="max-width:760px;margin-top:26px">
      ${v ? `<h3>${esc(TYPE_BY_ID.get(v.typeId) || TYPE_META[v.typeId].name)} <span class="mono" style="color:var(--accent)">${esc(v.model)}</span></h3>
      <dl class="kv-list">
        <div class="kv"><dt>Код модели по СМГР</dt><dd class="mono">${esc(v.smgrCode || "не указан")}</dd></div>
        ${v.tuNumber ? `<div class="kv"><dt>Номер ТУ</dt><dd class="mono">${esc(v.tuNumber)}</dd></div>` : ""}
        <div class="kv"><dt>Производитель</dt><dd>${esc(mfrFull(v.mfrId))}</dd></div>
      </dl>` : ""}
      <p class="no-data" style="margin-top:16px">Раздел в подготовке: карточка вагона по Справочнику моделей грузовых вагонов (СМГР)
        появится после дополнения решениями Комиссии вагонного хозяйства.</p>
      <div class="bcard-foot"><a class="go-link" href="${back}">${v ? "к карточке модели" : "в каталог"}</a></div>
    </div>
  </div>`;
}

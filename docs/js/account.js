const accountKey = "vagonoteka.account";
function readAccount() {
  try {
    const data = JSON.parse(localStorage.getItem(accountKey));
    if (typeof data?.name === "string" && Array.isArray(data.saved))
      return {name:data.name, saved:data.saved.filter(k=>typeof k==="string")};
  } catch {}
  return {name:"", saved:[]};
}
let account = readAccount();
function saveAccount(next) {
  try { localStorage.setItem(accountKey, JSON.stringify(next)); }
  catch { alert("Браузер не разрешил сохранить данные. Разрешите хранение данных сайта."); return false; }
  account = next;
  accountHeader();
  document.querySelectorAll("[data-save]").forEach(b=>b.outerHTML=saveButton(b.dataset.save));
  return true;
}
function saveButton(key) {
  const saved = account.saved.includes(key);
  const label = key.includes("#") ? (saved?"В закладках":"В закладки") : (saved?"В избранном":"В избранное");
  return `<button type="button" class="save-item" data-save="${esc(key)}" aria-pressed="${saved}" onclick="toggleSaved(this.dataset.save)">
    <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 3h14v18l-7-5-7 5z"/></svg>${label}</button>`;
}
function toggleSaved(key) {
  const saved = account.saved.includes(key) ? account.saved.filter(k=>k!==key) : [key,...account.saved];
  if (saveAccount({...account,saved}) && $("view-account").classList.contains("active")) route();
}
function accountWagons() {
  return account.saved.map(id=>VAGON_BY_ID.get(id)).filter(Boolean);
}
function certificateAlert(v) {
  const c=v.cert;
  if (!c) return "";
  if (certClass(c.status)==="st-warn") return "Сертификат приостановлен";
  if (certClass(c.status)==="st-danger" || (c.to && new Date(c.to+"T23:59:59") < new Date())) return "Срок сертификата истёк";
  if (c.to && new Date(c.to+"T23:59:59")-Date.now()<=30*86400000) return "Срок истекает в ближайшие 30 дней";
  return "";
}
function accountHeader() {
  $("account-name").textContent=account.name || "Кабинет";
  const n=accountWagons().filter(certificateAlert).length;
  $("alert-count").hidden=!n;
  $("alert-count").textContent=n>9?"9+":n;
}
function renderAccount([tab]) {
  const wagons=accountWagons(), alerts=wagons.filter(certificateAlert);
  const docs=account.saved.filter(k=>/^(kvh|sjd)\d+\.pdf#\d+$/.test(k));
  const tabs=[
    ["wagons","Избранные вагоны",wagons.length],
    ["docs","Закладки протоколов",docs.length],
    ["alerts","Уведомления",alerts.length],
    ["profile","Мой профиль"]
  ];
  const [key,title]=tabs.find(t=>t[0]===tab) || tabs[0];
  const empty=(text,link,action)=>`<div class="ac-empty">${text}<br><a class="btn" href="#/${link}">${action} →</a></div>`;
  let content;
  if (key==="profile") {
    content=`<form id="ac-edit"><label>Имя в шапке сайта<input class="text-input" name="displayName" maxlength="40" placeholder="Как к вам обращаться?" value="${esc(account.name)}"></label>
      <button class="btn">Сохранить</button> <span role="status"></span></form>`;
  } else if (key==="docs") {
    content=docs.map(k=>{
      const [file,page]=k.split("#");
      return `<div class="ac-row"><a href="protocol.html?file=${file}&page=${page}" target="_blank" rel="noopener">
        Протокол ${file.startsWith("kvh")?"КВХ":"СЖД"} № ${parseInt(file.slice(3))} · стр. ${page} ↗</a>${saveButton(k)}</div>`;
    }).join("") || empty("Найдите решение и нажмите «В закладки» рядом со ссылкой на PDF.","protocols","Поиск по протоколам");
  } else {
    content=(key==="alerts"?alerts:wagons).map(v=>{
      const pic=wagonPic(v,true);
      return `<div class="ac-row"><a href="#/vagon/${v.id}">${pic?`<img alt="" src="${pic}">`:""}
        <span>${esc(TYPE_META[v.typeId].name)} ${esc(v.model)}
        <small>${esc(mfrShort(v.mfrId))}</small>
        <small class="${certificateAlert(v)?"ac-warning":""}">${certificateAlert(v)||esc(certShort(v.cert?.status))} ${v.cert?.to?"· "+fmtDate(v.cert.to):""}</small></span></a>
        ${saveButton(v.id)}</div>`;
    }).join("") || (key==="alerts" && wagons.length ? '<div class="ac-empty">Нет предупреждений по избранным вагонам.</div>' :
      empty("Откройте карточку вагона и нажмите «В избранное».","catalog","Выбрать вагон"));
    if(key==="alerts") content='<p>Здесь видны приостановленные и просроченные сертификаты избранных моделей, а также те, срок которых истекает в ближайшие 30 дней.</p>'+content;
  }
  $("view-account").innerHTML=bandHTML("Личный кабинет")+ `<div class="wrap">
    ${crumbsHTML([["Главная","#/"],["Личный кабинет",null]])}
    <div class="ac-layout">
      <aside class="bcard"><div class="ac-user"><span>${esc(Array.from(account.name)[0]?.toUpperCase()||"В")}</span>
        <div>${esc(account.name||"Мой кабинет")}<small>На этом устройстве</small></div></div>
        <nav>${tabs.map(([id,label,n])=>`<a href="#/account/${id}" ${key===id?'aria-current="page"':""}>${label} <b>${n??""}</b></a>`).join("")}</nav>
      </aside>
      <section class="bcard"><h3>${title}</h3>${content}</section>
    </div><p class="ac-note">Имя, избранное и закладки хранятся только в этом браузере. При очистке данных сайта они удалятся.</p></div>`;
  const form=$("ac-edit");
  if(form) form.onsubmit=e=>{
    e.preventDefault();
    if(saveAccount({...account,name:form.elements.displayName.value.trim()})){
      renderAccount(["profile"]);
      $("ac-edit").querySelector("[role=status]").textContent="Сохранено";
    }
  };
}

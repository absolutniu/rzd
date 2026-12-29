function renderProtocols() {
  const view = $("view-protocols");
  if (view.firstElementChild) return;
  view.innerHTML = bandHTML("Протоколы КВХ и СЖД","Архив заседаний за 2003–2026 годы") + `
  <div class="wrap archive">
    ${crumbsHTML([["Главная","#/"],["Протоколы",null]])}
    <form class="ar-search">
      <div class="ar-line">
        <div class="ar-query">
          <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="10" cy="10" r="7"/><path d="m15 15 6 6"/></svg>
          <input name="q" type="search" aria-label="Поиск по протоколам" maxlength="160" placeholder="Поиск по протоколам">
        </div>
        <label class="ar-exact"><input type="checkbox" name="mode" value="phrase">Точное вхождение</label>
        <button class="btn" type="submit">Найти</button>
        <button type="button" class="ar-toggle" aria-controls="ar-filters" aria-expanded="false">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 7h3m5 0h10M3 17h10m5 0h3"/><circle cx="8.5" cy="7" r="2.5"/><circle cx="15.5" cy="17" r="2.5"/></svg>Фильтры<span></span>
        </button>
      </div>
      <div class="ar-hints">${["12-132","РД 32 ЦВ 052-2009","капитальный ремонт","160 тыс. км"].map(x=>`<button type="button">${x}</button>`).join("")}</div>
      <div class="ar-filters" id="ar-filters">
        <label>Область поиска<select name="scope"><option value="">Все страницы</option><option>КВХ</option><option>СЖД</option><option value="units">Решения КВХ по пунктам</option></select></label>
        <label>Год<select name="year"><option value="">Все годы</option>${Array.from({length:24},(_,i)=>`<option>${2026-i}</option>`).join("")}</select></label>
        <fieldset><legend>Номер протокола</legend>
          <div class="ar-range">
            <input aria-label="Номер от" type="number" min="1" max="999" name="protocolNumberFrom" autocomplete="off" placeholder="От №">
            <span>—</span>
            <input aria-label="Номер до" type="number" min="1" max="999" name="protocolNumberTo" autocomplete="off" placeholder="До №">
          </div>
        </fieldset>
        <label>Сортировка<select name="order"><option value="new">Сначала новые</option><option value="old">Сначала ранние</option></select></label>
        <button type="reset"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 4v6h6M3 10a9 9 0 1 1 2 8"/></svg>Сбросить</button>
      </div>
    </form>
    <h2 aria-live="polite"></h2>
    <div class="ar-list"></div><div class="ar-pages"></div>
  </div>`;
  const form = view.querySelector("form"), controls=form.elements;
  const status = view.querySelector("h2"), list=view.querySelector(".ar-list"), pager=view.querySelector(".ar-pages");
  const worker = new Worker("js/protocol-worker.js");
  const toggle = form.querySelector(".ar-toggle");
  toggle.onclick=()=>toggle.setAttribute("aria-expanded",String(toggle.getAttribute("aria-expanded")!=="true"));
  let id=0, query="";
  function search(start=0) {
    const {protocolNumberFrom: from, protocolNumberTo: to, ...f} = Object.fromEntries(new FormData(form));
    const count = [f.scope,f.year,from || to,f.order==="old"].filter(Boolean).length;
    toggle.querySelector("span").textContent=count || "";
    query=f.q.trim();
    list.replaceChildren();
    pager.replaceChildren();
    id++;
    if (+from > +(to||999)) {status.textContent="Проверьте диапазон номеров протоколов";return;}
    status.textContent=query?"Идёт поиск…":"Загрузка архива…";
    worker.postMessage({...f,id,q:query,from:+from,to:+(to||999),old:f.order==="old",start,more:start>0});
  }
  form.onsubmit=e=>{e.preventDefault();search();};
  form.onchange=e=>{if(e.target.name!=="q")form.requestSubmit();};
  form.onreset=()=>setTimeout(()=>search(),0);
  form.querySelectorAll(".ar-hints button").forEach(b=>b.onclick=()=>{controls.q.value=b.textContent;form.requestSubmit();});
  function mark(r,a=0,b=r.text.length) {
    let pos=a,out="";
    for(const [x,y] of r.hits){
      if(x>=b) break;
      if(y<=a) continue;
      out+=esc(r.text.slice(pos,Math.max(a,x)))+"<mark>"+esc(r.text.slice(Math.max(a,x),Math.min(y,b)))+"</mark>";
      pos=Math.min(b,y);
    }
    return out+esc(r.text.slice(pos,b));
  }
  worker.onerror=()=>status.textContent="Ошибка поиска. Перезагрузите страницу.";
  worker.onmessage=({data:d})=>{
    if(d.id!==id)return;
    if(d.error){status.textContent="Не удалось загрузить архив. Повторите поиск.";return;}
    status.textContent=!d.total?"Совпадений нет. Измените запрос или фильтры.":query?`Фрагментов — ${d.total} · Протоколов — ${d.docs}`:`Протоколы · ${d.docs}`;
    list.classList.toggle("ar-grid",!query);
    list.innerHTML=d.rows.map(r=>{
      const url=`protocol.html?file=${encodeURIComponent(r.file)}&page=${r.page}`;
      const title=`<span class="ar-tag ${r.kind==="СЖД"?"sjd":""}">${r.kind}</span> № ${r.n} · ${r.year}`;
      if(!query)return `<div class="ar-item"><a class="ac-document" href="${url}" target="_blank" rel="noopener">${title}<small>${r.count} стр. · PDF ↗</small></a>${saveButton(r.file+"#1")}</div>`;
      const a=Math.max(0,r.hits[0][0]-95),b=Math.min(r.text.length,r.hits[0][1]+175);
      return `<article class="ar-item"><div>${title} ${r.label?" · "+esc(r.label):""} ${r.ocr?" · OCR":""}
        <a href="${url}" target="_blank" rel="noopener">Стр. ${r.page} · PDF ↗</a></div>
        ${saveButton(r.file+"#"+r.page)}
        <details><summary><span>${a?"…":""}${mark(r,a,b)}${b<r.text.length?"…":""}</span></summary>
        <p>${mark(r)}</p>${r.ctx?`<small>${esc(r.ctx)}</small>`:""}
        <button type="button" class="btn ar-preview" data-url="${url}">Показать оригинал</button></details></article>`;
    }).join("");
    list.querySelectorAll(".ar-preview").forEach(button=>button.onclick=()=>{
      const frame=button.nextElementSibling;
      if (frame) { frame.remove(); button.textContent="Показать оригинал"; return; }
      const pdf=document.createElement("iframe");
      pdf.title="Оригинал протокола";
      pdf.src=button.dataset.url;
      button.after(pdf);
      button.textContent="Скрыть оригинал";
      button.scrollIntoView({block:"center",behavior:"instant"});
    });
    if(d.total>15){
      pager.innerHTML=`<button class="btn" ${!d.start?"disabled":""}>Назад</button> ${d.start+1}–${d.start+d.rows.length} из ${d.total} <button class="btn" ${d.start+15>=d.total?"disabled":""}>Далее</button>`;
      pager.querySelectorAll("button").forEach((el,i)=>el.onclick=()=>{search(d.start+(i?15:-15));status.scrollIntoView({block:"center"});});
    }
  };
  search();
}

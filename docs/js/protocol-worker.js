// Правила поиска из предоставленного прототипа КВХ.
const compactText = s => s.replace(/(\d)[\-–—−]\s*\n\s*(?=\d)/g,'$1-').replace(/(\d)-\s+(?=\d)/g,'$1-').replace(/\s+/g,' ').trim();
const normal = s => s.toLowerCase().replace(/ё/g,'е').replace(/[‐‑‒–—−]/g,'-');
const escRE = s => s.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
function stemRu(w){
  w=normal(w);if(!/^[а-я]+$/.test(w)||w.length<4)return w;
  const m=w.match(/^.*?[аеиоуыэюя](.*)$/);if(!m)return w;
  let rv=m[1],prefix=w.slice(0,w.length-rv.length);if(!rv)return w;
  let old=rv;rv=rv.replace(/(ив|ивши|ившись|ыв|ывши|ывшись)$/,'').replace(/([ая])(в|вши|вшись)$/,'$1');
  if(rv===old){
    rv=rv.replace(/с[яь]$/,'');old=rv;
    rv=rv.replace(/(ее|ие|ые|ое|ими|ыми|ей|ий|ый|ой|ем|им|ым|ом|его|ого|ему|ому|их|ых|ую|юю|ая|яя|ою|ею)$/,'');
    if(rv!==old){rv=rv.replace(/(ивш|ывш|ующ)$/,'').replace(/([ая])(ем|нн|вш|ющ|щ)$/,'$1');}
    else{old=rv;rv=rv.replace(/(ила|ыла|ена|ейте|уйте|ите|или|ыли|ей|уй|ил|ыл|им|ым|ен|ило|ыло|ено|ят|ует|уют|ит|ыт|ены|ить|ыть|ишь|ую|ю)$/,'').replace(/([ая])(ла|на|ете|йте|ли|й|л|ем|н|ло|но|ет|ют|ны|ть|ешь|нно)$/,'$1');
      if(rv===old)rv=rv.replace(/(иями|ями|ами|ией|иям|ием|иях|ию|ью|ия|ья|ев|ов|ие|ье|еи|ии|ей|ой|ий|й|ия|ья|я|а|ев|ов|о|у|е|и|ы|ь|ю)$/,'');
    }
  }
  rv=rv.replace(/и$/,'');if(/[^аеиоуыэюя][аеиоуыэюя]+[^аеиоуыэюя]+ость?$/.test(rv))rv=rv.replace(/ость?$/,'');
  if(/ь$/.test(rv))rv=rv.replace(/ь$/,'');else rv=rv.replace(/ейше?$/,'').replace(/нн$/,'н');
  return prefix+rv;
}
function words(s){return Array.from(s.matchAll(/[\p{L}\p{N}]+/gu),m=>({v:m[0],i:m.index,e:m.index+m[0].length}));}
function compileQuery(raw,mode='words'){
 let q=normal(compactText(raw)); if(!q)return null;
 const quoted=(q.startsWith('"')&&q.endsWith('"'))||(q.startsWith('«')&&q.endsWith('»'));
 if(quoted){q=q.slice(1,-1).trim();mode='phrase';}
 if(!q)return null;
 // Model/designation as an exact identifier, not a prefix of a longer model.
 if(/^\d{1,3}\s*-\s*\d+[а-яa-z0-9]*(?:\s*-\s*[а-яa-z0-9]+)*$/u.test(q)){
   let pat=q.split(/\s*-\s*/).map(escRE).join('\\s*-\\s*');
   return {type:'Точное обозначение',re:new RegExp('(?<![\\p{L}\\p{N}-])'+pat+'(?![\\p{L}\\p{N}-])','gu')};
 }
 if(mode==='phrase')return {type:'Точная фраза',re:new RegExp('(?<![\\p{L}\\p{N}])'+q.split(/\s+/).map(escRE).join('\\s+')+'(?![\\p{L}\\p{N}])','gu')};
 let doc=q.match(/^рд\s*(\d+)\s*ц[вb]\s*(\d+)\s*-\s*(\d{2,4})$/u);
 if(doc){return {type:'Обозначение РД (варианты пробелов и дефиса)',re:new RegExp('(?<![\\p{L}\\p{N}])рд\\s*'+doc[1]+'\\s*ц[вb]\\s*'+doc[2]+'\\s*-\\s*'+doc[3]+'(?![\\p{L}\\p{N}-])','gu')};}
 let param=q.match(/^(\d+)\s*тыс\.?\s*(?:км|километр[а-я]*)$/u);
 if(param){let n=param[1];return {type:'Числовой параметр (тыс. км / километров)',re:new RegExp('(?<![\\p{L}\\p{N}])(?<!\\d )'+n+'(?:\\s*тыс(?:\\.|яч[а-я]*)?\\s*|\\s*000\\s*)(?:км|километр[а-я]*)(?![\\p{L}\\p{N}])','gu')};}
 let ws=words(q).map(w=>stemRu(w.v));return {type:'Все слова в одном фрагменте (словоформы)',stems:[...new Set(ws)]};
}
function findMatches(text,compiled){
 if(!compiled)return [];
 const s=normal(text);
 if(compiled.re){compiled.re.lastIndex=0;return Array.from(s.matchAll(compiled.re),m=>[m.index,m.index+m[0].length]);}
 const seen=new Set(),ranges=[];let required=compiled.stems;
 for(const w of words(s)){const st=stemRu(w.v);if(required.includes(st)){seen.add(st);ranges.push([w.i,w.e]);}}
 return seen.size===required.length?ranges:[];
}

const cache = {};
async function read(name) {
  if (!cache[name]) {
    const response = await fetch('../protocols/' + name + '.json');
    if (!response.ok) throw Error(response.status);
    cache[name] = await response.json();
  }
  return cache[name];
}
let last, rows;
onmessage = async ({data:f}) => {
  last = f.id;
  try {
    if (!f.more) {
      const docs = await read(f.q && f.scope!=='units' ? 'pages' : 'index');
      const decisions = f.scope === 'units' && f.q ? await read('decisions') : null;
      if (last !== f.id) return;
      const query = compileQuery(f.q, f.mode);
      const valid = query && query.stems?.length !== 0;
      rows = [];
      const stems = new Map();
      const test = (doc,page,raw,label='',ctx='') => {
        const text = compactText(raw);
        let hits = [];
        if (f.q) {
          if (!valid) return;
          if (query.re) hits = findMatches(text,query);
          else {
            const seen = new Set();
            for (const w of words(normal(text))) {
              if (!stems.has(w.v)) stems.set(w.v,stemRu(w.v));
              const key = stems.get(w.v);
              if (query.stems.includes(key)) { seen.add(key); hits.push([w.i,w.e]); }
            }
            if (seen.size !== query.stems.length) return;
          }
          if (!hits.length) return;
        }
        const {kind,n,file,year,ocr} = doc;
        rows.push({kind,n,file,year,page,label,ctx,text,hits,ocr:ocr?.includes(page),count:doc.count || doc.pages.length});
      };
      for (const doc of docs) {
        const kind = f.scope==='units' ? 'КВХ' : f.scope;
        if ((kind && kind!==doc.kind) || doc.n<f.from || doc.n>f.to || (f.year && doc.year!==+f.year)) continue;
        if (!f.q) test(doc,1,'');
        else if (decisions) {
          for (const [n,page,num,title,text,ctx] of decisions) {
            if (n===doc.n) test(doc,page,(title||'')+' '+text,num?'Пункт '+num:'Решение',ctx);
          }
        } else doc.pages.forEach((s,i)=>test(doc,i+1,s));
      }
      rows.sort((a,b)=>(f.old?1:-1)*(a.year-b.year || a.n-b.n) || a.kind.localeCompare(b.kind) || a.page-b.page);
    }
    const start = f.start || 0;
    postMessage({id:f.id,rows:rows.slice(start,start+15),total:rows.length,docs:new Set(rows.map(r=>r.file)).size,start});
  } catch(e) { postMessage({id:f.id,error:String(e)}); }
};

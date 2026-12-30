// Gemeinsame Helfer für Kinder und To-dos: Formular im Dialog und Fokus beim Neuzeichnen.
// FB.formular({title, fields, value, save, remove}); fields: [name, Beschriftung, Art, Auswahl/Vorgabe, Höchstwert]
{
const{$,esc}=FB,DAYS=[[1,'Mo'],[2,'Di'],[3,'Mi'],[4,'Do'],[5,'Fr'],[6,'Sa'],[0,'So']];
FB.weekdays=DAYS;
FB.int=(v,lo,hi,d)=>v!==''&&v!=null&&Number.isFinite(Number(v))?Math.min(hi,Math.max(lo,Math.round(Number(v)))):d;
FB.keep=fn=>{const a=document.activeElement,d=a?.dataset?.act?{...a.dataset}:null;fn();
 if(d&&!a.isConnected)[...document.querySelectorAll(`[data-act="${d.act}"]`)].find(e=>e.offsetParent&&['id','kid','k'].every(k=>e.dataset[k]===d[k]))?.focus({preventScroll:true})};
let cur=null;
const field=([k,l,t,a,max],v)=>{const i='ff-'+k;
 if(t==='days')return`<fieldset class="ff-days gap"><legend>${l}</legend>${DAYS.map(([d,n])=>`<label><input type="checkbox" name="${k}" value="${d}" ${!v||FB.arr(v).includes(d)?'checked':''}><span>${n}</span></label>`).join('')}</fieldset>`;
 if(t==='pics')return`<fieldset class="ff-pics gap"><legend>${l}</legend>${a.map(([o,n,svg])=>`<label title="${esc(n)}"><input type="radio" name="${k}" value="${esc(o)}" aria-label="${esc(n)}" ${o===(v||a[0][0])?'checked':''}><span>${svg}</span></label>`).join('')}</fieldset>`;
 if(t==='tick')return`<label class="ff-tick gap"><input type="checkbox" name="${k}" ${v?'checked':''}><span>${l}</span></label>`;
 if(t==='select')return`<div class="gap"><label for="${i}">${l}</label><select id="${i}" name="${k}">${a.map(([o,n])=>`<option value="${esc(o)}" ${String(o)===String(v??'')?'selected':''}>${esc(n)}</option>`).join('')}</select></div>`;
 if(t==='number')return`<div class="gap"><label for="${i}">${l}</label><input id="${i}" name="${k}" type="number" inputmode="numeric" min="1" max="${max}" value="${esc(v??a)}"></div>`;
 return`<div class="gap"><label for="${i}">${l}</label><input id="${i}" name="${k}" type="${t||'text'}" value="${esc(v||'')}" ${a?`list="${a}"`:''} maxlength="200"></div>`};
FB.formular=f=>{cur=f;FB.dialog(`<form id="formular"><div class="row sp" style="flex-wrap:nowrap"><h2>${esc(f.title)}</h2><button type="button" class="bare" data-act="close">Schließen</button></div>${f.fields.map(x=>field(x,f.value?.[x[0]])).join('')}<div class="row gap2" style="margin-top:22px"><button class="go">Speichern</button>${f.remove?`<button type="button" data-act="formular_weg">Löschen</button>`:''}</div></form>`)};
FB.form.formular=async el=>{const fd=new FormData(el),b=el.querySelector('.go');b.disabled=true;const ok=await cur.save(Object.fromEntries(fd),fd);if(ok)FB.close();b.disabled=false};
FB.act.formular_weg=async b=>{if(FB.sure(b,cur.sure||'Wirklich löschen?')&&await cur.remove())FB.close()};
}

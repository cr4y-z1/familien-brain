// To-dos der Erwachsenen: eine Zeile tippen, Termin, Person und Wiederholung werden daraus gelesen.
{
const{$,esc,iso,add,day,fmt,int}=FB,REP={tag:['täglich','Tage'],woche:['wöchentlich','Wochen'],monat:['monatlich','Monate'],jahr:['jährlich','Jahre']};
const WD=['sonntag','montag','dienstag','mittwoch','donnerstag','freitag','samstag'],MO=['januar','februar','märz','april','mai','juni','juli','august','september','oktober','november','dezember'],NUM={ein:1,eine:1,einem:1,einer:1,zwei:2,drei:3,vier:4,fünf:5,sechs:6,acht:8,zehn:10};
let who='',mine='';
/* Listen aus Home Assistant, von der Integration in settings/todo_listen beschrieben: {listen:[{id,name,neu}],neu}. todos.liste nennt die Liste, leer heißt: wartet noch auf eine. Eine eigene Liste gibt es nicht. */
const listen=FB.todoListen=()=>{const x=FB.get('settings','todo_listen')||{};return{listen:FB.arr(x.listen),neu:String(x.neu||'')}},isTime=v=>/^([01]\d|2[0-3]):[0-5]\d$/.test(v||''),uhrJetzt=()=>{const d=new Date();return String(d.getHours()).padStart(2,'0')+':'+String(d.getMinutes()).padStart(2,'0')},lName=id=>listen().listen.find(l=>l.id===id)?.name||'',warten=()=>openT().filter(t=>!t.liste);
const isDate=v=>/^\d{4}-\d\d-\d\d$/.test(v||'')&&iso(day(v))===v;
const people=()=>[...new Set(FB.col('todos').map(t=>t.who).filter(Boolean))].sort((a,b)=>a.localeCompare(b,'de'));
const repText=t=>!REP[t.repeat]?'':(t.every||1)>1?'alle '+t.every+' '+REP[t.repeat][1]:REP[t.repeat][0];
const dText=k=>{const t=FB.today();return k===t?'Heute':k===iso(add(new Date(),1))?'Morgen':fmt(day(k),{weekday:'short',day:'numeric',month:'long',...(k.slice(0,4)!==t.slice(0,4)&&k>iso(add(new Date(),180))?{year:'numeric'}:{})})};
/* Fälligkeit mit Uhrzeit; ohne Uhrzeit gilt ein To-do den ganzen Tag */
const wann=t=>dText(t.due)+(t.time?', '+t.time+' Uhr':''),spaet=t=>!t.done&&!!t.due&&(t.due<FB.today()||(t.due===FB.today()&&!!t.time&&t.time<uhrJetzt()));
const step=(k,rep,n,anchor)=>{const[y,m,d]=k.split('-').map(Number);if(rep==='tag'||rep==='woche')return iso(new Date(y,m-1,d+n*(rep==='tag'?1:7)));const mm=m-1+n*(rep==='jahr'?12:1);return iso(new Date(y,mm,Math.min(anchor||d,new Date(y,mm+1,0).getDate())))};
const nextDue=t=>{const now=FB.today(),b=t.due||now,e=t.every||1;for(let i=1;i<4000;i++){const k=step(b,t.repeat,i*e,t.day);if(k>now)return k}return now};
const clean=x=>{const repeat=REP[x.repeat]?x.repeat:'',time=isTime(x.time)?x.time:'',due=isDate(x.due)?x.due:repeat||time?FB.today():'';return{title:String(x.title||'').trim().slice(0,200),who:String(x.who||'').trim().slice(0,40),due,time,day:due?Number(due.slice(8)):0,repeat,every:repeat?int(x.every,1,60,1):1}};
function parse(s){
 const o={due:'',repeat:'',every:1,who:''},now=new Date(),t=FB.today();let r=' '+s+' ';
 const take=(re,f)=>{r=r.replace(re,(...a)=>f(...a)===false?a[0]:' ')},E='(?=[\\s,.!?])',N='(\\d+|'+Object.keys(NUM).join('|')+')',num=x=>NUM[x.toLowerCase()]||Number(x)||1,wd=n=>{const i=WD.indexOf(n.toLowerCase());return iso(add(now,(i-now.getDay()+7)%7))};
 const unit=u=>/^t/i.test(u)?'tag':/^w/i.test(u)?'woche':/^m/i.test(u)?'monat':'jahr';
 take(/\s@([\p{L}-]+)/u,(_,n)=>{o.who=people().find(p=>p.toLowerCase()===n.toLowerCase())||n});
 for(const p of people())if(!o.who&&r.trimStart().toLowerCase().startsWith(p.toLowerCase()+':')){o.who=p;r=' '+r.trimStart().slice(p.length+1)}
 take(new RegExp('\\salle\\s'+N+'\\s(tage|wochen|monate|jahre)'+E,'i'),(_,n,u)=>{o.repeat=unit(u);o.every=int(num(n),1,60,1)});
 take(new RegExp('\\s(?:jeden\\s('+WD.join('|')+')|('+WD.join('|')+')s)'+E,'i'),(_,a,b)=>{if(o.repeat&&!a)return false;o.repeat=o.repeat||'woche';o.due=wd(a||b)});
 take(new RegExp('\\s(täglich|jeden\\stag|wöchentlich|jede\\swoche|monatlich|jeden\\smonat|jährlich|jedes\\sjahr)'+E,'i'),(_,x)=>{o.repeat=/tag|täg/i.test(x)?'tag':/w[oö]ch/i.test(x)?'woche':/monat/i.test(x)?'monat':'jahr'});
 take(/\s(?:bis\s(?:zum\s)?|am\s|ab\s)?(\d{1,2})\.(\d{1,2})\.(\d{4}|\d{2})?(?=[\s,.!?])/i,(_,d,m,y)=>date(d,m,y));
 take(new RegExp('\\s(?:bis\\s(?:zum\\s)?|am\\s|ab\\s)?(\\d{1,2})\\.\\s?('+MO.join('|')+')(?:\\s(\\d{4}))?'+E,'i'),(_,d,m,y)=>date(d,MO.indexOf(m.toLowerCase())+1,y));
 function date(d,m,y){if(o.due)return false;const mk=j=>`${j}-${String(m).padStart(2,'0')}-${String(d).padStart(2,'0')}`;let k=mk(y?(String(y).length===2?'20'+y:y):now.getFullYear());if(!isDate(k))return false;if(!y&&k<t)k=mk(now.getFullYear()+1);if(!isDate(k))return false;o.due=k}
 take(new RegExp('\\s(?:bis\\s|ab\\s)?(heute|übermorgen|morgen)'+E,'i'),(_,x)=>{if(o.due)return false;o.due=iso(add(now,/^h/i.test(x)?0:/^m/i.test(x)?1:2))});
 take(new RegExp('\\sin\\s'+N+'\\s(tag(?:en)?|wochen?|monat(?:en)?)'+E,'i'),(_,n,u)=>{if(o.due)return false;o.due=step(t,unit(u),num(n))});
 take(new RegExp('\\s(?:bis\\s(?:zum\\s)?|am\\s|ab\\s|(?:am\\s)?(?:nächsten|kommenden)\\s)?('+WD.join('|')+')'+E,'i'),(_,n)=>{if(o.due)return false;o.due=wd(n)});
 let title=r.replace(/\s+/g,' ').replace(/\s([,.!?])/g,'$1').replace(/^[\s,.:]+|[\s,:]+$/g,'');o.title=title?title[0].toUpperCase()+title.slice(1):'';return o;
}
const finish=async(id,on=true)=>{const t=FB.get('todos',id);if(!t)return false;if(on&&t.repeat){const due=nextDue(t),undo=await FB.swap('todos/'+id,{...t,due,lastDone:FB.today()});return undo&&{undo,text:'Erledigt. Wieder dran: '+wann({...t,due})+'.'}}const undo=await FB.swap('todos/'+id,{...t,done:on,doneAt:on?Date.now():0});return undo&&{undo,text:on?'Erledigt.':'Wieder offen.'}};
const byDue=(a,b)=>((a.due||'9')+(a.time||'')).localeCompare((b.due||'9')+(b.time||''))||(a.at||0)-(b.at||0),openT=()=>FB.col('todos').filter(t=>!t.done).sort(byDue);
const row=t=>{const late=spaet(t);return`<li><label class="item ${t.done?'done':''}"><input type="checkbox" data-act="todos_haken" data-id="${esc(t.id)}" ${t.done?'checked':''}><span><span class="n">${esc(t.title)}</span><small>${esc([t.due&&!t.done?(t.due<FB.today()?'seit ':'')+wann(t):'',t.who,repText(t),t.done||t.liste?'':'wartet auf eine Liste'].filter(Boolean).join(', '))}${t.notiz?'<br>'+esc(t.notiz):''}</small></span></label><span class="row" style="gap:0">${late?`<button class="bare" data-act="todos_schieben" data-id="${esc(t.id)}">Auf morgen</button>`:''}<button class="bare" data-act="todos_form" data-id="${esc(t.id)}" aria-label="${esc(t.title)} ändern">Ändern</button></span></li>`};
/* Uhrzeiten bringt FB.gesprochen auf HH:MM Uhr; ohne Tag gilt heute, oder morgen, wenn die Zeit schon vorbei ist */
const read=()=>{let r=' '+FB.gesprochen($('td-in').value,{namen:people()})+' ',time='';
 const nimm=re=>{if(!time)r=r.replace(re,(x,z)=>{const u=z==='24:00'?'23:59':z;if(!isTime(u))return x;time=u;return' '})};
 nimm(/\s(?:von\s)?(\d\d:\d\d)(?:\sUhr)?\s?(?:bis|-|–)\s?\d\d:\d\d(?:\sUhr)?(?=[\s,.!?])/i);nimm(/\s(?:(?:um|ab|gegen|bis|von)\s)?(\d\d:\d\d)(?:\sUhr)?(?=[\s,.!?])/i);
 const p=parse(r.trim());p.time=time;if(time&&!p.due&&!p.repeat)p.due=iso(add(new Date(),time<uhrJetzt()?1:0));if(mine&&!p.who)p.who=mine;return p};
const seen=()=>{const p=read(),raw=$('td-in').value.trim();FB.html('td-seen',raw?[p.title||'Was denn?',p.due?wann(p):p.repeat?wann({...p,due:FB.today()}):'',p.who,repText(p)].filter(Boolean).map(x=>`<b>${esc(x)}</b>`).join(''):'<span>Tag, Uhrzeit, Person und Wiederholung einfach mitschreiben.</span>')};
function draw(){
 const t=FB.today(),wk=iso(add(new Date(),7)),ppl=people();if(who&&!ppl.includes(who))who='';
 FB.html('td-names',ppl.map(n=>`<option value="${esc(n)}">`).join(''));
 const L=listen().listen,f=x=>!who||x.who===who,o=openT().filter(f),d=FB.col('todos').filter(x=>x.done&&f(x)).sort((a,b)=>(b.doneAt||0)-(a.doneAt||0));
 FB.html('td-list',[['Überfällig',spaet,'late'],['Heute',x=>x.due===t&&!spaet(x)],['In den nächsten sieben Tagen',x=>x.due>t&&x.due<=wk],['Später',x=>x.due>wk],['Ohne Termin',x=>!x.due]].map(([n,g,c])=>{const l=o.filter(g);return l.length?`<h3 class="${c||''}">${n}</h3><ul>${l.map(row).join('')}</ul>`:''}).join('')||`<p class="soft gap2">${who?'Für '+esc(who)+' ist nichts offen.':'Nichts offen. Schreib oben auf, was euch einfällt.'}</p>`);
 FB.html('td-done',d.length?`<details><summary>${d.length} erledigt</summary><ul>${d.slice(0,30).map(row).join('')}</ul><button class="gap" data-act="todos_leeren">Erledigte löschen</button></details>`:'');
 FB.html('td-who',ppl.length?`<h2>Wer macht was</h2><div class="td-who">${['',...ppl].map(n=>{const c=openT().filter(x=>!n||x.who===n).length;return`<button data-act="todos_wer" data-k="${esc(n)}" aria-pressed="${n===who}"><i>${esc(n?n[0].toUpperCase():'∑')}</i><span>${esc(n||'Alle')}</span><span>${c}</span></button>`}).join('')}</div>`:'');
 const W=listen().neu?[]:warten();
 FB.html('td-warten',W.length||!L.length?`<div class="gap2">${W.length?`<h2>${W.length===1?'1 To-do wartet':W.length+' To-dos warten'} auf eine Liste</h2>`:''}<p class="soft gap">${L.length?'Wähle in Home Assistant beim Familien Brain unter „Konfigurieren“, „To-do-Listen aus Home Assistant“, auf welche Liste neue To-dos kommen.':'In Home Assistant ist noch keine To-do-Liste ausgewählt. Lege dort unter „Geräte & Dienste“ eine „Lokale To-do-Liste“ an, dann erscheint sie hier.'}</p></div>`:'');
 seen();
}
const FELD=[['title','Was ist zu tun?'],['due','','wann'],['who','Wer?','text','td-names'],['repeat','Wiederholen','select',[['','Nein'],['tag','Nach Tagen'],['woche','Nach Wochen'],['monat','Nach Monaten'],['jahr','Nach Jahren']]],['every','Abstand, zum Beispiel 2 für alle zwei Wochen','number',1,60]];
const pruef=v=>{const d=clean(v);if(d.title)return d;FB.toast('Trag noch ein, was zu tun ist.');return null};
const anlegen=async d=>{const id=await FB.new('todos',{...d,liste:listen().neu,done:false,at:Date.now()});if(!id)return false;$('td-in').value='';seen();FB.toast('Eingetragen: '+[d.title,d.due&&wann(d),d.who].filter(Boolean).join(', ')+'.',()=>FB.del('todos/'+id));return true};
Object.assign(FB.act,{
 todos_wer:b=>{who=b.dataset.k;FB.draw()},
 todos_schieben:async b=>{const t=FB.get('todos',b.dataset.id),k=iso(add(new Date(),1)),u=t&&await FB.swap('todos/'+t.id,{...t,due:k});if(u)FB.toast('Auf morgen verschoben.',u)},
 todos_leeren:async b=>{if(!FB.sure(b,'Wirklich löschen?'))return;const l=FB.col('todos').filter(t=>t.done&&(!who||t.who===who)),gone=[];for(const t of l){if(!await FB.del('todos/'+t.id))break;gone.push(t)}if(gone.length)FB.toast(gone.length===1?'1 To-do gelöscht.':gone.length+' To-dos gelöscht.',async()=>{for(const t of gone)if(!await FB.put('todos/'+t.id,t))return false})},
 todos_neu:()=>{const p=clean(read());FB.formular({title:'Neues To-do',value:p,fields:FELD,save:async v=>{const d=pruef(v);return!!d&&anlegen(d)}})},
 todos_form:b=>{const t=FB.get('todos',b.dataset.id);if(t)FB.formular({title:'To-do ändern',value:{...t,every:t.every||1},fields:FELD,
  save:v=>{const d=pruef(v);if(!d)return false;if(d.due===t.due&&t.day)d.day=t.day;return FB.patch('todos/'+t.id,d)},remove:async()=>{const u=await FB.swap('todos/'+t.id,null);if(u)FB.toast('Gelöscht.',u);return!!u}})}
});
FB.change.todos_haken=async el=>{el.disabled=true;const r=await finish(el.dataset.id,el.checked);el.disabled=false;if(r)FB.toast(r.text,r.undo);else el.checked=!el.checked};
FB.gesagt['td-in']=()=>{seen();return FB.form.tdform()};
FB.form.tdform=async()=>{const d=clean(read());if(!d.title)return FB.toast('Schreib noch dazu, was zu tun ist.');return anlegen(d)};
const now=()=>openT().filter(t=>t.due&&t.due<=FB.today());
FB.module({id:'todos',name:'To-dos',person:'Toni Tutdas',short:'Toni',role:'Aufgaben der Erwachsenen',color:'#5b35bd',tint:'#cbb8ff',active:true,cols:['todos'],
 phone:[{hash:'todos',label:'To-dos',icon:'check'}],
 views:[{hash:'todos',title:'To-dos',lead:()=>{const n=openT().length,h=now().length;return n?n+' offen'+(h?', davon '+h+' bis heute.':'. Heute drängt nichts.'):'Alles erledigt.'},
  html:'<datalist id="td-names"></datalist><div class="cols"><div><form id="tdform" class="td-new"><label for="td-in">Was ist zu tun?</label><div class="td-line"><input id="td-in" autocomplete="off" maxlength="240" placeholder="Freitag 17 Uhr Reifen wechseln"><button type="button" class="mik" data-act="sprich" data-feld="td-in" hidden aria-label="Sprechen"><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3a3 3 0 0 0-3 3v5a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3zM5 11a7 7 0 0 0 14 0M12 18v3"/></svg></button><button class="go">Eintragen</button></div><div class="td-seen" id="td-seen"></div><button type="button" class="td-mehr" data-act="todos_neu">Datum und Uhrzeit wählen</button></form><div id="td-warten"></div><div class="td" id="td-list"></div><div class="td gap2" id="td-done"></div></div><div><div id="td-who"></div></div></div>',draw:()=>FB.keep(draw)}],
 init(){$('td-in').addEventListener('input',seen);let m='';setInterval(()=>{const u=uhrJetzt(),t=FB.today();if(u!==m&&!document.hidden&&openT().some(x=>x.due===t&&x.time&&x.time<u&&x.time>=m))FB.draw();m=u},15000)},
 status(){const n=openT().length,h=now().length;return{text:n?n+' offen':'Alles erledigt',count:h}},
 brief(){const n=now().length;return n?[{text:n===1?'Ein To-do ist fällig.':n+' To-dos sind fällig.'}]:[]},
 blocks(){const l=openT();return l.length?[{html:`<h2>Tonis Aufgaben</h2><ul class="td">${l.slice(0,5).map(row).join('')}</ul><button class="gap" data-act="go" data-to="todos">${l.length>5?'Alle '+l.length:'Öffnen'}</button>`}]:[]},
 week:k=>k===FB.today()?[]:openT().filter(t=>t.due===k).map(t=>({text:(t.time?t.time+' ':'')+t.title})),
 ideas:()=>[{text:'Erinnere mich jeden Monat an die Zählerstände'}],
 context:()=>'TO-DOS der Erwachsenen (id, Titel, fällig, Uhrzeit, wer, Wiederholung, Liste): '+JSON.stringify(openT().slice(0,80).map(t=>[t.id,t.title,t.due,t.time||'',t.who,repText(t),lName(t.liste)]))+(listen().listen.length?'\nTO-DO-LISTEN: '+JSON.stringify(listen().listen.map(l=>l.name)):''),
 tools:[
  {name:'todo_anlegen',description:'Legt ein To-do für Erwachsene an. faellig als JJJJ-MM-TT, uhrzeit als HH:MM nur, wenn eine genannt ist. wiederholung mit abstand, zum Beispiel woche und 2 für alle zwei Wochen. liste nur angeben, wenn eine bestimmte Liste genannt ist, mit ihrem Namen.',props:{titel:{type:'string'},faellig:{type:'string'},uhrzeit:{type:'string'},wer:{type:'string'},wiederholung:{type:'string',enum:['','tag','woche','monat','jahr']},abstand:{type:'number'},liste:{type:'string'}},need:['titel'],run:async i=>{if(i.faellig&&(!isDate(i.faellig)||i.faellig<FB.today()))throw new Error('Datum ungültig oder vergangen');if(i.uhrzeit&&!isTime(i.uhrzeit))throw new Error('uhrzeit ungültig');const d=clean({title:i.titel,due:i.faellig,time:i.uhrzeit,who:i.wer,repeat:i.wiederholung,every:i.abstand});if(!d.title)throw new Error('titel fehlt');const w=String(i.liste||'').toLowerCase().trim(),L=listen(),z=w?L.listen.find(l=>l.name.toLowerCase()===w):null;if(w&&!z)throw new Error('Liste unbekannt, es gibt: '+(L.listen.map(l=>l.name).join(', ')||'keine'));const id=await FB.new('todos',{...d,liste:z?z.id:L.neu,done:false,at:Date.now()});return id&&{text:'To-do: '+[d.title,d.due&&wann(d),d.who,repText(d)].filter(Boolean).join(', '),undo:()=>FB.del('todos/'+id)}}},
  {name:'todo_erledigen',description:'Hakt ein offenes To-do ab.',props:{id:{type:'string'}},need:['id'],run:async i=>{const t=FB.get('todos',String(i.id));if(!t||t.done)throw new Error('To-do unbekannt');const r=await finish(t.id);return r&&{text:t.title+' erledigt',undo:r.undo}}}
 ]});
FB.todoParse=parse;
}

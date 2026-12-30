// Brotdosen, gehören zur Küche. Kinder (oder Eltern) planen auf #brotdose, gepackt wird auf #brotdosen.
// lunch/{JJJJ-MM-TT}_{kind}: {kid,date,satt:[],frisch:[],extra:[],ready,packed,by}; lunchitems/{id}: {name,kind,pic,buy:[{name,section,per}],active, kurz}: kurz = hält nicht lange
// lunchwahl/jetzt: {seit, ids:{id:Datum des Einkaufs}} ist im Haus; lunchwahl/neu: {ids:[], done:[Zutaten], at} ist für den nächsten Einkauf ausgesucht.
// Eine Zutat fehlt, solange sie offen auf dem Zettel steht (extras mit from 'Brotdose'). Abgehakt gilt sie wieder als da.
{
const{$,esc,arr,iso,add,day,fmt,int}=FB,S=FB.speise,T=FB.bild.tier;
const FACH=[['satt','Macht satt'],['frisch','Obst und Gemüse'],['extra','Extra']],HUE={fuchs:'#1f6fc4',baer:'#c2541f',frosch:'#2b8443',katze:'#b8336a',hase:'#1c7f7b',pinguin:'#6546c4'};
const rules=()=>{const l=FB.settings.lunch||{};return{max:{satt:int(l.max?.satt,1,3,1),frisch:int(l.max?.frisch,1,3,2),extra:int(l.max?.extra,1,3,1)},days:Array.isArray(l.days)&&l.days.length?l.days:[1,2,3,4,5],until:l.until||''}};
const kids=()=>[...FB.col('kids')].sort((a,b)=>(a.at||0)-(b.at||0)),item=id=>FB.get('lunchitems',id),sorten=f=>FB.col('lunchitems').filter(x=>x.active!==false&&x.kind===f).sort((a,b)=>(a.at||0)-(b.at||0));
/* Wochenauswahl: Kinder bekommen nur angeboten, was am Tag k im Haus ist. Vor dem ersten „Einkauf erledigt“ gilt alles als da */
const KURZ=3,plus=(k,n)=>iso(add(day(k),n)),haus=()=>FB.get('lunchwahl','jetzt'),neu=()=>FB.get('lunchwahl','neu');
const offenZ=n=>FB.col('extras').find(e=>!e.done&&e.name===n&&String(e.from||'').includes('Brotdose')),fehltZ=x=>arr(x.buy).filter(z=>offenZ(z.name));
const da=(x,k)=>{if(!x||x.active===false||fehltZ(x).length)return false;const h=haus();if(!h)return true;const s=h.ids?.[x.id];return!!s&&(!x.kurz||k<=plus(s,KURZ))};
const offer=(f,k)=>sorten(f).filter(x=>da(x,k));
/* bis 9 Uhr zählt heute noch mit, danach der nächste Tag mit Brotdose */
const days=n=>{const r=rules(),o=[],d0=new Date();for(let i=d0.getHours()<9?0:1;o.length<n&&i<400;i++){const d=add(d0,i),k=iso(d);if(r.days.includes(d.getDay())&&k>r.until)o.push(k)}return o};
const soon=k=>k===FB.today()||k===iso(add(new Date(),1)),dn=k=>k===FB.today()?'heute':k===iso(add(new Date(),1))?'morgen':fmt(day(k),{weekday:'long'});
/* Weiter als eine Woche nach dem Einkauf lässt sich nicht planen, dann gibt es eine neue Auswahl */
const planbar=()=>days(5).filter((d,i)=>!i||!haus()||d<=plus(haus().seit,7));
/* Schnelle Tipper: der neue Stand gilt sofort, gespeichert wird der Reihe nach */
const pend={};let chain=Promise.resolve();
const box=(kid,k)=>pend[k+'_'+kid]||FB.get('lunch',k+'_'+kid)||{kid,date:k};
const write=(kid,k,d)=>{const id=k+'_'+kid,v=pend[id]={kid,date:k,satt:[],frisch:[],extra:[],ready:false,packed:false,...d};FB.draw();return chain=chain.then(async()=>{const ok=await FB.put('lunch/'+id,v);if(pend[id]===v){delete pend[id];FB.draw()}return ok})};
const ids=(b,f)=>arr(b[f]).filter(item),count=b=>FACH.reduce((n,[f])=>n+ids(b,f).length,0),names=b=>FACH.flatMap(([f])=>ids(b,f)).map(i=>item(i).name);
const lack=b=>!ids(b,'satt').length?'Es fehlt noch etwas, das satt macht.':!ids(b,'frisch').length?'Es fehlt noch Obst oder Gemüse.':'';
const last=(kid,k)=>FB.col('lunch').filter(x=>x.kid===kid&&x.date<k&&count(x)).sort((a,b)=>b.date.localeCompare(a.date));
/* leere Plätze füllen, nicht dasselbe wie an den letzten beiden Tagen */
const fill=(kid,k,b)=>{const m=rules().max,old=new Set(last(kid,k).slice(0,2).flatMap(x=>FACH.flatMap(([f])=>ids(x,f)))),r={...b};for(const[f]of FACH){const h=ids(b,f).filter(i=>da(item(i),k)),p=offer(f,k).map(x=>x.id).filter(i=>!h.includes(i)).sort(()=>Math.random()-.5).sort((a,c)=>old.has(a)-old.has(c));r[f]=[...h,...p.slice(0,Math.max(0,m[f]-h.length))]}return r};
/* für den Einkaufszettel; was gepackt ist, wird nicht mehr gebraucht */
FB.dosenZutaten=k=>FB.col('lunch').filter(x=>x.date===k&&!x.packed&&FB.get('kids',x.kid)).flatMap(x=>FACH.flatMap(([f])=>ids(x,f)).filter(i=>!haus()?.ids?.[i]&&!arr(neu()?.ids).includes(i)).flatMap(i=>arr(item(i).buy)).map(z=>({name:z.name,section:z.section,unit:'',amount:z.per?1:0,from:'Brotdose '+FB.get('kids',x.kid).name,dose:true})));

const tray=(kid,b,o={})=>{const m=rules().max,k=FB.get('kids',kid),c=HUE[k?.tier]||HUE.fuchs;
 return`<div class="bd-box ${o.mini?'mini':''} ${b.ready||b.packed?'shut':''}" style="--bx:${c}" ${o.mini?`role="img" aria-label="${esc(names(b).join(', ')||'Noch leer')}"`:''}><div class="bd-in">${FACH.map(([f,n])=>{const h=ids(b,f);return`<div class="bd-fach ${f}" ${o.mini?'':`role="group" aria-label="Fach ${n}"`}>${[...Array(Math.max(m[f],h.length))].map((_,i)=>h[i]?(o.mini?`<i>${S.pic(item(h[i]).pic)}</i>`:`<button data-act="brot_tipp" data-id="${esc(h[i])}" class="${o.fresh===h[i]?'new':''}" aria-label="${esc(item(h[i]).name)} herausnehmen">${S.pic(item(h[i]).pic)}</button>`):'<i class="free"></i>').join('')}</div>`}).join('')}</div>${b.ready||b.packed?`<div class="bd-lid ${o.closing?'closing':''}">${T.pic(k?.tier)}${o.mini?'':`<b>${esc(k?.name)}</b>`}</div>`:''}</div>`};

/* Zutaten als fehlend auf den Zettel; liefert Rückgängig oder false */
const melden=async l=>{const u=[],zurueck=async()=>{for(const f of u.reverse())if(await f()===false)return false};
 for(const z of l){if(offenZ(z.name))continue;const e=FB.col('extras').find(e=>!e.done&&e.name===z.name);
  if(e){if(!await FB.patch('extras/'+e.id,{from:[e.from,'Brotdose'].filter(Boolean).join(', ')})){await zurueck();return false}u.push(()=>FB.patch('extras/'+e.id,{from:e.from||''}))}
  else{const n=await FB.addShopping(z.name,{section:z.section,from:'Brotdose'});if(!n){await zurueck();return false}u.push(()=>FB.del('extras/'+n))}}
 return zurueck};
const fehlt=async(id,k,x,l)=>{const old=box(id,k),u=await melden(l);if(!u)return false;
 if(!await write(id,k,{...old,...Object.fromEntries(FACH.map(([f])=>[f,ids(old,f).filter(y=>y!==x.id)]))})){await u();return false}
 FB.toast(l.map(z=>z.name).join(', ').replace(/, ([^,]*)$/,' und $1')+(l.length>1?' stehen':' steht')+' auf dem Einkaufszettel.',async()=>await u()!==false&&write(id,k,old));return true};

/* Wochenauswahl */
const ANZAHL={satt:3,frisch:4,extra:2},gewaehlt=()=>arr(neu()?.ids).filter(i=>item(i)&&item(i).active!==false);
/* Was es zuletzt gab, kommt nach hinten; je Fach höchstens eine Sache, die nicht lange hält */
const vorschlag=()=>FACH.flatMap(([f])=>{const alt=haus()?.ids||{},l=sorten(f).sort(()=>Math.random()-.5).sort((a,b)=>!!alt[a.id]-!!alt[b.id]),n=Math.max(ANZAHL[f],rules().max[f]+1),o=[];for(const x of l)if(o.length<n&&!(x.kurz&&o.some(y=>y.kurz)))o.push(x);return o.map(x=>x.id)});
/* Zeilen für den Einkaufszettel. Stückzahl grob: alle Dosen einer Woche, gleichmäßig auf die Auswahl verteilt */
FB.dosenWahl=()=>{const n=neu(),m=new Map();if(!n)return[];const l=gewaehlt().map(item),r=rules(),t=r.days.length;
 for(const x of l){const p=kids().length*r.max[x.kind]*(x.kurz?Math.min(KURZ,t):t)/l.filter(y=>y.kind===x.kind).length;for(const z of arr(x.buy)){const e=m.get(z.name)||{name:z.name,section:FB.sections.includes(z.section)?z.section:'Sonstiges',n:0};if(z.per)e.n+=p;m.set(z.name,e)}}
 return[...m.values()].map(e=>({id:'dw_'+e.name,wahl:true,dose:true,pantry:false,name:e.name,section:e.section,qty:e.n?'etwa '+Math.ceil(e.n-.01):'',from:'Brotdosen der Woche',done:arr(n.done).includes(e.name)}))};
FB.dosenHaken=(name,an)=>{const n=neu();return n?FB.put('lunchwahl/neu',{...n,done:[...arr(n.done).filter(x=>x!==name),...(an?[name]:[])]}):false};
FB.dosenKnopf=()=>neu()?'<div class="tint gap2"><h3>Fertig eingekauft?</h3><p class="soft gap">Danach wählen die Kinder aus der neuen Auswahl für die Brotdosen.</p><button class="go gap" data-act="brot_einkauf">Einkauf erledigt</button></div>':'';
let bw=null;
const WT={neu:['Was soll es für die Dosen geben?','Gustav schlägt eine kleine Auswahl vor. Tausch aus, was nicht passt. Die Zutaten kommen auf den Einkaufszettel.'],einkauf:['Ist alles da?','Nimm den Haken weg, wo etwas gefehlt hat. Das bleibt dann auf dem Einkaufszettel.'],haus:['Was ist im Haus?','Die Kinder bekommen nur angeboten, was hier angehakt ist.']};
const wahlDialog=art=>{const t=FB.today(),alle=FACH.flatMap(([f])=>sorten(f)).map(x=>x.id),jetzt=alle.filter(i=>da(item(i),t));
 if(art==='einkauf'&&!neu())return FB.toast('Für diesen Einkauf ist nichts ausgesucht.');
 const n=gewaehlt();bw={art,an:new Set(art==='neu'?(neu()?n:vorschlag()):art==='einkauf'?n:haus()?jetzt:[]),zeigen:art==='einkauf'?[...n,...(haus()?jetzt.filter(i=>!n.includes(i)):[])]:alle,neu:art==='einkauf'?n:null};bw.vorher=new Set(bw.an);zeigWahl()};
const zeigWahl=()=>{const zeile=i=>{const x=item(i);return`<label class="re-r">${S.pic(x.pic)}<span>${esc(x.name)}${x.kurz?`<small>Hält nicht lange, nur ${KURZ} Tage im Angebot</small>`:''}</span><input type="checkbox" data-act="brot_haken" data-id="${esc(i)}" ${bw.an.has(i)?'checked':''}></label>`},
 teil=l=>FACH.map(([f,n])=>{const m=l.filter(i=>item(i)?.kind===f);return m.length?`<h3>${n}</h3><div class="re-liste">${m.map(zeile).join('')}</div>`:''}).join(''),alt=bw.neu?bw.zeigen.filter(i=>!bw.neu.includes(i)):[];
 FB.dialog(`<div class="re-oben"><div><button data-act="close">Abbrechen</button><span></span><button class="go" data-act="brot_wahl_ok">${bw.art==='einkauf'?'Einkauf erledigt':'Speichern'}</button></div><p id="re-msg" role="alert"></p></div><h2 class="gap">${WT[bw.art][0]}</h2><p class="soft gap">${WT[bw.art][1]}</p>${bw.art==='neu'?'<button class="gap" data-act="brot_vorschlag">Anders vorschlagen</button>':''}
 ${teil(bw.neu||bw.zeigen)}${alt.length?`<h2 class="gap2">Noch von vorher übrig?</h2><div class="re-liste gap">${alt.map(zeile).join('')}</div>`:''}`,'bearb bw')};
FB.change.brot_haken=e=>{e.checked?bw.an.add(e.dataset.id):bw.an.delete(e.dataset.id)};
const wahlOk=async b=>{const an=[...bw.an].filter(item),t=FB.today(),{art,vorher}=bw,u=[],zurueck=async()=>{for(const f of u.reverse())if(await f()===false)return false};
 if(!an.some(i=>item(i).kind==='satt')||!an.some(i=>item(i).kind==='frisch'))return $('re-msg').textContent='Es braucht mindestens etwas, das satt macht, und ein Obst oder Gemüse.';
 b.disabled=true;const tu=async p=>{const x=await p;if(x)u.push(x);return x},scheitert=async()=>{await zurueck();b.disabled=false};
 if(art==='neu'){const n=neu();if(!await tu(FB.swap('lunchwahl/neu',{ids:an,done:arr(n?.done),at:n?.at||Date.now()})))return scheitert();FB.close();return FB.toast('Steht auf dem Einkaufszettel.',zurueck)}
 const h=haus(),alt=h?.ids||{},n=neu(),da_={};
 for(const i of an)da_[i]=art==='einkauf'?(n?.ids?.includes(i)?t:alt[i]||t):vorher.has(i)?alt[i]||t:t;
 /* Was ohnehin gerade fehlt, bleibt vorgemerkt und kommt nach dem Nachkauf zurück */
 if(art==='haus')for(const i in alt)if(!vorher.has(i)&&!da_[i])da_[i]=alt[i];
 /* Was jetzt da ist, muss nicht mehr auf den Zettel */
 const zutaten=new Set(an.filter(i=>art==='einkauf'||!vorher.has(i)).flatMap(i=>arr(item(i).buy)).map(z=>z.name));
 for(const e of FB.col('extras').filter(e=>!e.done&&zutaten.has(e.name)&&String(e.from||'').includes('Brotdose'))){if(!await FB.patch('extras/'+e.id,{done:true}))return scheitert();u.push(()=>FB.patch('extras/'+e.id,{done:false}))}
 if(art==='einkauf'){const da2=new Set(an.flatMap(i=>arr(item(i).buy)).map(z=>z.name)),weg=bw.neu.filter(i=>!bw.an.has(i));
  for(const i of weg){const z=arr(item(i).buy).filter(z=>!da2.has(z.name)),o=z.filter(z=>!arr(n.done).includes(z.name)),l=o.length?o:z;if(!l.length)continue;if(!await tu(melden(l)))return scheitert();da_[i]=t}}
 if(!await tu(FB.swap('lunchwahl/jetzt',{seit:art==='einkauf'||!h?t:h.seit,ids:da_})))return scheitert();
 if(art==='einkauf'&&!await tu(FB.swap('lunchwahl/neu',null)))return scheitert();
 FB.close();FB.toast(art==='einkauf'?'Die Kinder wählen jetzt aus der neuen Auswahl.':'Gespeichert.',zurueck)};
const drawWahl=()=>{const h=haus(),n=neu(),t=FB.today(),zeilen=g=>`<ul class="lines">${FACH.map(([f,x])=>{const l=g.filter(i=>item(i)?.kind===f).map(i=>item(i).name);return`<li><span class="soft">${x}</span><br>${esc(l.join(', ')||'nichts')}</li>`}).join('')}</ul>`,im=h?Object.keys(h.ids||{}).filter(i=>da(item(i),t)):[],weg=h?Object.keys(h.ids||{}).filter(i=>item(i)&&item(i).active!==false&&!im.includes(i)):[];
 FB.html('bd-wahl',`<h2>Auswahl der Woche</h2>${h?`<p class="soft gap">Daraus wählen die Kinder. Eingekauft am ${esc(fmt(day(h.seit),{weekday:'long',day:'numeric',month:'long'}))}.</p>${zeilen(im)}${weg.length?`<p class="gap">Gerade nicht im Angebot: ${esc(weg.map(i=>item(i).name).join(', '))}.</p>`:''}<button class="gap" data-act="brot_haus">Ändern, was im Haus ist</button>`:`<p class="gap">Sucht vor dem Wocheneinkauf aus, was es für die Dosen gibt. Danach wählen die Kinder jeden Tag nur aus dem, was da ist.${n?'':' Bis dahin sehen sie alles.'}</p>`}
 ${n?`<h3 class="gap2">Für den nächsten Einkauf</h3>${zeilen(gewaehlt())}<div class="row gap"><button class="go" data-act="brot_einkauf">Einkauf erledigt</button><button data-act="brot_neu">Ändern</button></div>`:`<button class="${h?'':'go '}gap" data-act="brot_neu">Nächsten Einkauf vorbereiten</button>`}`)};

/* Planen */
let sel='',at='',fresh='',closing=false;try{sel=localStorage.getItem('fb-kind')||''}catch{}
const kid=()=>FB.get('kids',sel)||kids()[0],when=()=>{const d=planbar();return d.includes(at)?at:d[0]};
function drawPlan(){
 const k=kid(),l=kids(),t=when();
 if(!k){FB.html('bd-plan','<h2>Wem gehört die Brotdose?</h2><p class="soft gap">Tragt zuerst ein Kind ein, dann kann es losgehen.</p><button class="go gap" data-act="go" data-to="kinder">Kind eintragen</button>');return}
 const b=box(k.id,t),m=rules().max,shut=b.ready||b.packed,prev=last(k.id,t)[0];
 FB.html('bd-plan',`${l.length>1?`<div class="kd-pick" role="group" aria-label="Kind wählen">${l.map(x=>`<button data-act="brot_kind" data-id="${esc(x.id)}" aria-pressed="${x.id===k.id}">${T.pic(x.tier)}<span>${esc(x.name)}</span></button>`).join('')}</div>`:''}
 <div class="bd-days" role="group" aria-label="Tag wählen">${planbar().map(d=>{const x=box(k.id,d);return`<button data-act="brot_tag" data-k="${d}" aria-pressed="${d===t}" aria-label="${esc(fmt(day(d),{weekday:'long',day:'numeric',month:'long'}))}${x.ready||x.packed?', fertig':''}"><b>${esc(fmt(day(d),{weekday:'short'}))}</b><span>${x.ready||x.packed?'<i class="bd-ok"></i>':esc(fmt(day(d),{day:'numeric',month:'numeric'}))}</span></button>`}).join('')}</div>
 <div class="bd-work"><div class="bd-stick">${tray(k.id,b,{fresh,closing})}<div class="row bd-do">${b.packed?'<p>Schon eingepackt. Guten Appetit!</p>':shut?'<button data-act="brot_auf">Wieder aufmachen</button>'+(planbar().find(d=>d>t&&!box(k.id,d).ready)?`<button class="go" data-act="brot_tag" data-k="${planbar().find(d=>d>t&&!box(k.id,d).ready)}">Nächster Tag</button>`:''):`<button class="go" data-act="brot_zu">Dose zu!</button><button data-act="brot_wahl">Überrasch mich</button>${prev?'<button data-act="brot_letzte">Wie beim letzten Mal</button>':''}`}</div></div>
 <div class="bd-shelves">${shut?`<h2>${esc(k.name)}, das steckt drin</h2><ul class="bd-list gap">${FACH.flatMap(([f])=>ids(b,f)).map(i=>`<li>${S.pic(item(i).pic)}<b>${esc(item(i).name)}</b></li>`).join('')}</ul>`:FACH.map(([f,n])=>{const h=ids(b,f),full=m[f]>1&&h.length>=m[f];return`<section class="${f}"><h2>${n}<small>${h.length} von ${m[f]}</small></h2><div class="bd-foods ${full?'full':''}">${offer(f,t).map(x=>`<button data-act="brot_tipp" data-id="${esc(x.id)}" aria-pressed="${h.includes(x.id)}">${S.pic(x.pic)}<span>${esc(x.name)}</span></button>`).join('')||'<p class="soft">Davon ist gerade nichts da.</p>'}</div></section>`}).join('')}</div></div>`);
}
const change=d=>{const k=kid(),t=when(),b=box(k.id,t);if(!b.packed)return write(k.id,t,{...b,by:'kind',...d})};
const pickKid=id=>{sel=id;try{localStorage.setItem('fb-kind',id)}catch{}};
Object.assign(FB.act,{
 brot_kind:b=>{pickKid(b.dataset.id);FB.draw()},
 brot_tag:b=>{at=b.dataset.k;FB.draw()},
 brot_plan:b=>{if(b.dataset.id)pickKid(b.dataset.id);if(b.dataset.k)at=b.dataset.k;location.hash='brotdose'},
 brot_tipp:b=>{const x=item(b.dataset.id),c=box(kid().id,when());if(!x||c.ready||c.packed)return;const f=FACH.find(([f])=>ids(c,f).includes(x.id))?.[0]||x.kind,h=ids(c,f),m=rules().max[f];fresh='';
  if(h.includes(x.id))return change({[f]:h.filter(i=>i!==x.id)});
  if(h.length>=m&&m>1)return FB.toast('Das Fach ist voll. Tipp in der Dose auf etwas, dann ist wieder Platz.');
  fresh=x.id;change({[f]:m===1?[x.id]:[...h,x.id]});setTimeout(()=>fresh='',600)},
 brot_wahl:()=>{fresh='';const c=box(kid().id,when()),full=FACH.every(([f])=>ids(c,f).length>=rules().max[f]);change(fill(kid().id,when(),full?{}:c))},
 brot_letzte:()=>{const p=last(kid().id,when())[0],m=rules().max;if(p)change(Object.fromEntries(FACH.map(([f])=>[f,ids(p,f).filter(i=>da(item(i),when())).slice(0,m[f])])))},
 brot_zu:()=>{const c=box(kid().id,when()),w=lack(c),x=FACH.flatMap(([f])=>ids(c,f)).map(item).find(x=>!da(x,when()));if(w)return FB.toast(w);if(x)return FB.toast(x.name+' ist gerade nicht da. Such dir etwas anderes aus.');closing=true;change({ready:true});setTimeout(()=>closing=false,700)},
 brot_auf:()=>change({ready:false}),
 brot_packt:async b=>{const{id,k}=b.dataset,old=box(id,k);if(await write(id,k,{...old,packed:true}))FB.toast('Gepackt.',()=>write(id,k,old))},
 brot_fuell:async b=>{const{id,k}=b.dataset,old=box(id,k);if(await write(id,k,{...fill(id,k,old),ready:true,by:'kueche'}))FB.toast('Gustav hat die Dose geplant.',()=>write(id,k,{...old,ready:false}))},
 /* fehlt beim Packen: raus aus der Dose, auf den Zettel und bis zum Nachkauf aus der Auswahl. Bei mehreren Zutaten zählt nur die, die wirklich fehlt */
 brot_fehlt:b=>{const{id,k,i}=b.dataset,x=item(i);if(!x)return;const z=arr(x.buy);if(z.length<2)return fehlt(id,k,x,z);
  FB.formular({title:'Was fehlt für '+x.name+'?',fields:z.map((y,n)=>['z'+n,esc(y.name),'tick']),save:async v=>{const l=z.filter((_,n)=>v['z'+n]);if(!l.length){FB.toast('Hake an, was fehlt.');return false}return fehlt(id,k,x,l)}})},
 brot_neu:()=>wahlDialog('neu'),brot_einkauf:()=>wahlDialog('einkauf'),brot_haus:()=>wahlDialog('haus'),
 brot_vorschlag:()=>{bw.an=new Set(vorschlag());zeigWahl()},
 brot_wahl_ok:b=>wahlOk(b),
 brot_regeln:()=>{const r=rules();FB.formular({title:'Regeln für die Brotdose',value:{...r.max,days:r.days,until:r.until},fields:[['satt','Wie viel darf ins große Fach?','number',1,3],['frisch','Wie viel Obst und Gemüse?','number',2,3],['extra','Wie viele Extras?','number',1,3],['days','An welchen Tagen?','days'],['until','Ferien bis einschließlich (leer, wenn keine sind)','date']],
  save:(v,fd)=>{const d=fd.getAll('days').map(Number);if(!d.length){FB.toast('Wähle mindestens einen Tag.');return false}return FB.setSettings({lunch:{max:{satt:int(v.satt,1,3,1),frisch:int(v.frisch,1,3,2),extra:int(v.extra,1,3,1)},days:d,until:v.until||''}})}})},
 brot_sorte:b=>{const x=b.dataset.id?item(b.dataset.id):null;FB.formular({title:x?'Ändern':'Neu in der Auswahl',value:x?{...x,buy:arr(x.buy).map(z=>z.name).join(', '),per:arr(x.buy).some(z=>z.per),kurz:!!x.kurz,active:x.active!==false}:{kind:b.dataset.f,active:true},
  fields:[['name','Name'],['kind','In welches Fach?','select',FACH.map(([f,n])=>[f,n])],['buy','Was muss dafür da sein? Mit Komma trennen'],['per','Pro Dose ein Stück einkaufen, zum Beispiel ein Apfel','tick'],['kurz','Hält nicht lange, nur in den ersten drei Tagen nach dem Einkauf anbieten','tick'],['active','Zur Auswahl anbieten','tick'],['pic','Bild','pics',[...S.list].reverse()]],
  save:v=>{const name=v.name.trim().slice(0,60);if(!name){FB.toast('Trag noch einen Namen ein.');return false}const buy=(v.buy.trim()||name).split(',').map(s=>s.trim().slice(0,80)).filter(Boolean).slice(0,8).map(n=>{const o=arr(x?.buy).find(z=>z.name===n);return{name:n,section:o?.section||FB.bereich(n),per:!!v.per}}),d={name,kind:v.kind,pic:v.pic,buy,kurz:!!v.kurz,active:!!v.active};return x?FB.patch('lunchitems/'+x.id,d):FB.new('lunchitems',{...d,at:Date.now()})},
  remove:x&&(async()=>{const u=await FB.swap('lunchitems/'+x.id,null);if(u)FB.toast('Gelöscht.',u);return!!u})})}
});

/* Packen */
function card(k,d){const b=box(k.id,d),n=count(b),btn=(a,t,c='')=>`<button class="${c}" data-act="${a}" data-id="${esc(k.id)}" data-k="${d}">${t}</button>`;
 return`<li class="bd-card">${tray(k.id,b.packed?b:{...b,ready:false},{mini:1})}<div><h3>${esc(k.name)}</h3><p class="soft">${b.packed?'Gepackt':!n?'Noch nichts ausgesucht':b.ready?(b.by==='kind'?'Selbst ausgesucht':'Von Gustav geplant'):'Noch nicht fertig geplant'}</p>${n&&!b.packed?`<ul class="bd-list">${FACH.flatMap(([f])=>ids(b,f)).map(i=>`<li>${S.pic(item(i).pic)}<b>${esc(item(i).name)}${da(item(i),d)?'':'<small>Nicht im Haus</small>'}</b><button class="bare" data-act="brot_fehlt" data-id="${esc(k.id)}" data-k="${d}" data-i="${esc(i)}" aria-label="${esc(item(i).name)} fehlt">Fehlt</button></li>`).join('')}</ul>`:''}
 <div class="row gap">${b.packed?'':n?btn('brot_packt','Gepackt','go')+btn('brot_plan','Ändern','bare'):btn('brot_plan','Aussuchen','go')+btn('brot_fuell','Gustav wählen lassen')}</div></div></li>`}
function drawPack(){
 drawWahl();
 const l=kids(),D=days(5),r=rules();
 FB.html('bd-pack',l.length?`<h2>Packen für ${esc(dn(D[0]))}${soon(D[0])?'':', '+esc(fmt(day(D[0]),{day:'numeric',month:'long'}))}</h2><ul>${l.map(k=>card(k,D[0])).join('')}</ul><h2 class="gap2">Die Tage danach</h2><div class="bd-weeks">${l.map(k=>`<h3>${esc(k.name)}</h3><div class="bd-row">${D.slice(1).map(d=>`<button data-act="brot_plan" data-id="${esc(k.id)}" data-k="${d}" aria-label="${esc(k.name+', '+dn(d))}: ${esc(names(box(k.id,d)).join(', ')||'noch leer')}"><span>${esc(fmt(day(d),{weekday:'short',day:'numeric',month:'numeric'}))}</span>${tray(k.id,box(k.id,d),{mini:1})}</button>`).join('')}</div>`).join('')}</div>`:'<h2>Noch keine Kinder eingetragen</h2><p class="soft gap">Sobald ein Kind eingetragen ist, kann es hier seine Dose packen lassen.</p><button class="go gap" data-act="go" data-to="kinder">Kind eintragen</button>');
 const m0=iso(FB.montag(0)),need=[...FB.dosenWahl(),...[0,1,2].flatMap(o=>FB.zettel(o)).filter(i=>i.dose)],open=need.filter(i=>!i.done).length;
 FB.html('bd-need',need.length?`<h2>Haben wir alles da?</h2><p class="soft gap">${open?'Hake ab, was schon im Haus ist. Der Rest steht auf dem Einkaufszettel.':'Alles im Haus.'}</p><ul>${need.map(i=>`<li><label class="item ${i.done?'done':''}"><input type="checkbox" data-act="check" data-id="${esc(i.id)}" ${i.done?'checked':''}><span><span class="n">${esc(i.name)}</span><small>${esc(i.from)}${i.wahl||i.id.startsWith(m0)?'':', Woche ab '+esc(fmt(day(i.id.slice(0,10)),{day:'numeric',month:'numeric'}))}</small></span><span>${esc(i.qty)}</span></label></li>`).join('')}</ul><div class="gap2"></div>`:'');
 const dl=FB.weekdays.filter(x=>r.days.includes(x[0])).map(x=>x[1]).join(', ');
 FB.html('bd-rules',`<div class="row sp"><h2>Regeln</h2><button data-act="brot_regeln">Ändern</button></div><p class="gap">Höchstens ${r.max.satt} zum Sattwerden, ${r.max.frisch} Mal Obst und Gemüse, ${r.max.extra} Extra. Gepackt wird ${esc(dl)}.${r.until>=FB.today()?' Ferien bis '+esc(fmt(day(r.until),{day:'numeric',month:'long'}))+'.':''}</p>`);
 FB.html('bd-all',FACH.map(([f,n])=>`<div class="row sp gap"><h3>${n}</h3><button class="bare" data-act="brot_sorte" data-f="${f}" aria-label="${n}: etwas hinzufügen">Hinzufügen</button></div><div class="bd-sorts">${FB.col('lunchitems').filter(x=>x.kind===f).sort((a,b)=>(a.at||0)-(b.at||0)).map(x=>`<button class="${x.active===false?'off':''}" data-act="brot_sorte" data-id="${esc(x.id)}">${S.pic(x.pic)}<span>${esc(x.name)}${x.active===false?', nicht angeboten':''}</span></button>`).join('')}</div>`).join(''));
}
/* Kachel im Kinderbereich */
FB.brotdose=id=>{const d=days(1)[0],b=box(id,d);return FB.col('lunchitems').length?`<button class="bd-tile" data-act="brot_plan" data-id="${esc(id)}" data-k="${d}">${tray(id,b,{mini:1})}<span><b>Deine Brotdose für ${esc(dn(d))}</b>${b.packed?'Schon eingepackt':b.ready?'Fertig geplant':count(b)?'Da passt noch etwas rein':'Such dir etwas aus'}</span></button>`:''};

const kidOk=v=>{if(!FB.get('kids',v))throw new Error('Kind unbekannt');return v};
FB.extend('kueche',{cols:['kids','lunch','lunchitems','lunchwahl'],
 views:[{hash:'brotdosen',tab:'Brotdosen',title:'Brotdosen',lead:()=>{const l=kids(),d=days(1)[0],n=l.filter(k=>box(k.id,d).ready||box(k.id,d).packed).length;return!l.length?'Die Kinder suchen aus, ihr packt nur noch ein.':n===l.length?'Für '+dn(d)+' ist alles ausgesucht.':'Für '+dn(d)+' ausgesucht: '+n+' von '+l.length+' Dosen.'},draw:()=>FB.keep(drawPack),
  html:'<div class="cols"><div id="bd-pack"></div><div><div class="tint" id="bd-wahl"></div><div class="gap2" id="bd-need"></div><div class="tint" id="bd-rules"></div><h2 class="gap2">Alles, was es geben kann</h2><div id="bd-all"></div></div></div>'},
 {hash:'brotdose',solo:true,title:()=>kid()?'Brotdose von '+kid().name:'Brotdose',lead:'Tipp auf das, was du essen möchtest.',html:'<div id="bd-plan"></div>',draw:()=>FB.keep(drawPlan)}],
 blocks(){const d=days(1)[0],l=kids();return l.length&&soon(d)?[{html:`<h2>Brotdosen für ${dn(d)}</h2><ul class="bd-home">${l.map(k=>{const b=box(k.id,d);return`<li>${tray(k.id,b.packed?b:{...b,ready:false},{mini:1})}<span><b>${esc(k.name)}</b><small>${esc(b.packed?'Gepackt':names(b).join(', ')||'Noch nichts ausgesucht')}</small></span></li>`}).join('')}</ul><button class="gap" data-act="go" data-to="brotdosen">Zum Packen</button>`}]:[]},
 suggest(){const d=days(1)[0],w=new Date().getDay(),h=haus(),frage=!FB.col('lunchitems').length||!kids().length||d>plus(FB.today(),7)?[]:neu()?[1,2,3].includes(w)?[{text:'Ist der Wocheneinkauf für die Brotdosen erledigt?',act:'brot_einkauf',label:'Erledigt'}]:[]:[0,1,2,6].includes(w)&&(!h||h.seit<plus(FB.today(),-3))?[{text:'Was soll es diese Woche in den Brotdosen geben?',act:'brot_neu',label:'Aussuchen'}]:[];return[...frage,...(soon(d)&&FB.col('lunchitems').length?kids().filter(k=>!box(k.id,d).ready&&!box(k.id,d).packed).slice(0,3).map(k=>({text:k.name+' hat die Brotdose für '+dn(d)+' noch nicht fertig.',act:'brot_plan',data:{id:k.id,k:d},label:'Planen'})):[])]},
 context:()=>{const r=rules();return'BROTDOSEN. Drei Fächer, höchstens satt '+r.max.satt+', frisch '+r.max.frisch+', extra '+r.max.extra+'. Kinder: '+JSON.stringify(kids().map(k=>[k.id,k.name]))+'. '+(haus()?'Im Haus, nur daraus planen':'Auswahl')+' (id, Name): '+JSON.stringify(Object.fromEntries(FACH.map(([f])=>[f,offer(f,days(1)[0]).map(x=>[x.id,x.name])])))+(neu()?'. Für den nächsten Einkauf ausgesucht, noch nicht im Haus: '+gewaehlt().map(i=>item(i).name).join(', '):'')+'. Geplant: '+JSON.stringify(days(5).map(d=>[d,...kids().map(k=>[k.name,names(box(k.id,d)),box(k.id,d).packed?'gepackt':''])]))},
 tools:[{name:'brotdose_planen',description:'Plant die Brotdose eines Kindes für einen Tag und ersetzt den bisherigen Inhalt. Nur ids aus der Auswahl. Zutaten kommen von selbst auf den Einkaufszettel. Kinder dürfen selbst wählen; nur planen, wenn es gewünscht ist.',props:{kindId:{type:'string'},datum:{type:'string',description:'JJJJ-MM-TT'},satt:{type:'array',items:{type:'string'}},frisch:{type:'array',items:{type:'string'}},extra:{type:'array',items:{type:'string'}}},need:['kindId','datum','satt','frisch'],run:async i=>{const id=kidOk(i.kindId),k=String(i.datum),old=box(id,k),d={};if(!/^\d{4}-\d\d-\d\d$/.test(k)||k<FB.today())throw new Error('Datum ungültig oder vergangen');if(old.packed)throw new Error('Diese Dose ist schon gepackt');
  for(const[f]of FACH){d[f]=[...new Set(arr(i[f]).map(String))];if(d[f].some(x=>item(x)?.kind!==f))throw new Error('Unbekannte id im Fach '+f);const w=d[f].find(x=>!da(item(x),k));if(w)throw new Error(item(w).name+' ist dann nicht im Haus');if(d[f].length>rules().max[f])throw new Error('Zu viel im Fach '+f)}if(lack(d))throw new Error(lack(d));
  return await write(id,k,{...d,ready:true,by:'chief'})&&{text:'Brotdose '+FB.get('kids',id).name+', '+fmt(day(k),{weekday:'long'})+': '+names(d).join(', '),undo:()=>count(old)?write(id,k,old):FB.del('lunch/'+k+'_'+id)}}}]
});
}

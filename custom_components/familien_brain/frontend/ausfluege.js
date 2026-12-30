// Ausflüge: Wegweiser mit Vorschlägen, Ideen aus der Umgebung und für zu Hause, einplanen, bewerten, neue Ideen suchen.
// outings/{id}: title, why, pic, where, fahrt (Minuten, geschätzt; 0 = zu Hause oder um die Ecke), drin ja|nein|beides,
//               ab, bis (Alter), dauer (Stunden), kosten (Text), frei (bool), wann (Text), von, ende (JJJJ-MM-TT oder ''),
//               mit [Text], url, offen (Quelle nicht bestätigt), geprueft JJJJ-MM-TT, monate [1..12] oder [], by willi|familie|immer,
//               stand ''|gemerkt|weg, plan JJJJ-MM-TT oder '', log [{date, r gut|ok|nie}], at
// Ideen aus IMMER liegen nur im Code; erst wer sie merkt, plant oder ablehnt, legt outings/u_{schlüssel} an.
// settings/ausfluege {ort, max, alter{kind:{n, at}}, mag}, settings/ausfluege_suche {at, neu}, settings/ausfluege_wetter {stand, tage{JJJJ-MM-TT:{t, r}}}
{
const{$,esc,arr,iso,add,day,fmt,int}=FB,A=FB.act,pic=k=>FB.szene.pic(k);
const I=(k,title,why,pic,drin,ab,bis,dauer,mit,monate=[],kosten='Kostenlos')=>({id:'u_'+k,title,why,pic,drin,ab,bis,dauer,mit,monate,kosten,frei:kosten==='Kostenlos',fahrt:0,where:'',by:'immer',stand:'',plan:'',log:[]});
const IMMER=[
 I('hoehle','Deckenhöhle bauen','Tisch, Stühle, alle Decken im Haus. Drinnen läuft ein Hörspiel, und die Taschenlampe ist das Lagerfeuer.','zuhause','ja',2,10,2,['Decken','Wäscheklammern','Taschenlampe']),
 I('parcours','Der Boden ist Lava','Kissen, Hocker und Klebeband werden zum Parcours. Wer den Boden berührt, fängt von vorn an.','sport','ja',3,12,1,['Kissen','Klebeband']),
 I('schatten','Schattentheater','Ein Laken, eine Lampe und Figuren aus Karton. Erst proben, dann kommt das Publikum.','theater','ja',4,12,2,['Karton','Schere','Holzspieße','Lampe']),
 I('waffeln','Waffeln backen','Die Kinder rühren, ihr übernehmt das heiße Eisen. Am Ende gibt es ein Waffelcafé mit selbst gemalter Karte.','backen','ja',3,14,1.5,['Mehl','Eier','Milch'],[],'Ein paar Euro'),
 I('buecherei','Nachmittag in der Bücherei','Jeder sucht ein Buch für sich und eines für jemand anderen aus. Viele Büchereien haben eine Vorlesestunde, ein Blick in deren Programm lohnt sich.','buch','ja',1,14,2,['Büchereiausweis'],[],'Oft kostenlos'),
 I('schatz','Schatzsuche im Viertel','Fünf Hinweise zwischen Haustür und Spielplatz, am Ende liegt eine kleine Beute.','wald','nein',4,12,2,['Zettel','Stift','kleiner Schatz']),
 I('bingo','Naturbingo','Neun Felder auf ein Blatt malen: Feder, Moos, etwas Rundes, etwas Rotes. Wer zuerst eine Reihe hat, darf das nächste Ziel aussuchen.','wald','nein',4,12,1.5,['Papier','Stifte','Beutel']),
 I('pfuetzen','Pfützenexpedition','Je mehr Regen, desto besser: Welche Pfütze ist die tiefste? Danach warten trockene Socken und Kakao.','wasser','nein',2,9,1,['Gummistiefel','Regenhose','Wechselsocken']),
 I('taschenlampe','Taschenlampenwanderung','Eine bekannte Runde sieht im Dunkeln ganz anders aus. Unterwegs einmal alle Lampen ausmachen und lauschen.','licht','nein',3,14,1,['Taschenlampen','warme Jacken'],[10,11,12,1,2,3]),
 I('schlitten','Ab auf den Schlittenhügel','Wenn Schnee liegt, zählt nur der nächste Hügel. Tee mitnehmen und rechtzeitig umkehren, bevor alle frieren.','schnee','nein',3,14,2,['Schlitten','Handschuhe','Tee'],[12,1,2]),
 I('vogel','Futterglocken für Vögel','Körner mit ungesalzenem Pflanzenfett in Tassen gießen, Stöckchen hinein, fest werden lassen, aufhängen und beobachten.','basteln','ja',4,12,1.5,['Körnermischung','Pflanzenfett','alte Tassen'],[11,12,1,2],'Ein paar Euro'),
 I('kastanien','Kastanien sammeln und basteln','Erst sammeln, dann werden Tiere daraus. Das Bohren übernehmt ihr.','basteln','beides',4,11,2.5,['Beutel','Handbohrer','Zahnstocher'],[9,10,11]),
 I('regatta','Stöckchenregatta','Boote aus Rinde und Blättern bauen und am flachen Bach starten lassen. Am Wasser bleibt immer ein Erwachsener dabei.','wasser','nein',4,12,2,['Schnur','Gummistiefel'],[4,5,6,7,8,9,10]),
 I('picknick','Abendbrot als Picknick','Brote, Gurke, Decke, los. Schmeckt auf der nächsten Wiese besser als am Tisch.','rad','nein',1,14,2,['Decke','Brotdosen','Wasser'],[5,6,7,8,9]),
 I('eis','Mit dem Rad zur Eisdiele','Die Kinder führen den Weg an, und das Ziel motiviert von selbst.','rad','nein',5,14,2,['Helme','Schloss','Wasser'],[4,5,6,7,8,9],'Ein Eis pro Nase'),
 I('wasserspiele','Wasserschlacht','Schwämme, Eimer, Gießkannen. Sonnencreme zuerst, Handtücher bereitlegen.','wasser','nein',2,14,1.5,['Schwämme','Eimer','Handtücher'],[6,7,8])];
const doc=k=>FB.get('settings',k)||{};
const cfg=()=>doc('ausfluege'),MAX=()=>int(cfg().max,5,180,30);
const docs=()=>FB.col('outings');
const all=()=>[...docs(),...IMMER.filter(x=>!FB.get('outings',x.id))];
const get=id=>FB.get('outings',id)||IMMER.find(x=>x.id===id);
const isDate=k=>/^\d{4}-\d\d-\d\d$/.test(k||'')&&iso(day(k))===k;
const norm=s=>String(s||'').toLowerCase().replace(/[^\p{L}\p{N}]+/gu,' ').trim();
/* Das Alter wächst von selbst mit: gespeichert ist das Alter an einem Tag */
const alter=()=>Object.entries(cfg().alter||{}).filter(([k,a])=>Number(a?.n)>0&&(k==='x'||!FB.col('kids').length||FB.get('kids',k))).map(([,a])=>Number(a.n)+(isDate(a.at)?Math.floor((day(FB.today())-day(a.at))/31557600000):0));
const nah=x=>x.by!=='immer';
const vorbei=x=>!!x.ende&&x.ende<FB.today();
const geplant=()=>all().filter(x=>x.plan&&x.plan>=FB.today()).sort((a,b)=>a.plan.localeCompare(b.plan));
const zuletzt=x=>arr(x.log).at(-1)?.date||'';
const passt=(x,k=FB.today())=>{
 const a=alter();if(x.stand==='weg'||vorbei(x)||x.plan&&x.plan>=FB.today())return false;
 if(a.length&&!a.every(n=>n>=(x.ab||0)&&n<=(x.bis||99)))return false;
 if(Number(x.fahrt)>MAX()||arr(x.monate).length&&!x.monate.includes(day(k).getMonth()+1))return false;
 if(x.ende&&x.ende<k||x.von&&x.von>iso(add(day(k),21)))return false;
 const z=zuletzt(x);return!z||z<iso(add(day(k),-45))};
const wuerfel=s=>{let h=2166136261;for(const c of s)h=Math.imul(h^c.charCodeAt(0),16777619);h^=h>>>13;return((Math.imul(h,1597334677)>>>0)%1000)/1000};
const wetter=k=>{const w=doc('ausfluege_wetter'),d=w.tage?.[k];return d&&isDate(w.stand)&&w.stand>=iso(add(new Date(),-3))?d:null};
let ort='',kurz=false,frei=false,runde=0;
const punkte=(x,k)=>{const w=wetter(k),nass=w&&Number(w.r)>=60;return(x.stand==='gemerkt'?1.5:0)+(nah(x)?1.2:0)+(x.von&&x.von<=iso(add(day(k),10))?1:0)+(arr(x.log).at(-1)?.r==='gut'?.4:0)+(nass&&x.drin!=='nein'?1:0)+wuerfel(x.id+k+runde)*3};
const vorschlag=(k=FB.today())=>all().filter(x=>passt(x,k)).sort((a,b)=>punkte(b,k)-punkte(a,k));
const gefiltert=()=>vorschlag().filter(x=>(!ort||x.drin==='beides'||(ort==='drin')===(x.drin==='ja'))&&(!kurz||Number(x.dauer)+Number(x.fahrt)/30<=2)&&(!frei||x.frei));

const tag=(k,o={weekday:'long',day:'numeric',month:'long'})=>k===FB.today()?'heute':k===iso(add(new Date(),1))?'morgen':fmt(day(k),o);
const datum=k=>fmt(day(k),{day:'numeric',month:'long'});
const wo=x=>x.drin==='ja'?'drinnen':x.drin==='nein'?'draußen':'drinnen und draußen';
const std=n=>!n?'':n<1?'unter einer Stunde':n===1?'1 Stunde':FB.num(n)+' Stunden';
const termin=x=>x.von&&x.ende?(x.von===x.ende?datum(x.von):datum(x.von)+' bis '+datum(x.ende)):x.ende?'bis '+datum(x.ende):x.von?'ab '+datum(x.von):'';
const zeile=x=>[x.where,termin(x),wo(x),x.where?'':std(x.dauer)].filter(Boolean).join(', ');

/* Speichern: eine Idee aus IMMER bekommt dabei ihr eigenes Dokument */
const aendern=(id,f)=>{const x=get(id);if(!x)return Promise.resolve(false);const{id:_,...d}=x;return FB.swap('outings/'+id,{at:Date.now(),...d,...f})};
const planen=(id,k)=>aendern(id,{plan:k,stand:get(id)?.stand==='weg'?'':get(id)?.stand||''});

function sauber(x,by){
 const t=(s,n)=>String(s??'').trim().slice(0,n),z=(n,hi)=>Number.isFinite(Number(n))?Math.min(hi,Math.max(0,Number(n))):0;let url='';try{const u=new URL(x.url);if(u.protocol==='https:'||u.protocol==='http:')url=u.href.replace(/^http:/,'https:')}catch{}
 const ab=Math.round(z(x.ab,18)),bis=Math.round(z(x.bis,99));
 return{title:t(x.title,90),why:t(x.why,400),pic:FB.szene.has(x.pic)?x.pic:'wald',where:t(x.where,90),fahrt:Math.round(z(x.fahrt,300)),drin:['ja','nein','beides'].includes(x.drin)?x.drin:'beides',ab,bis:bis>=ab&&bis?bis:99,dauer:z(x.dauer,12),kosten:t(x.kosten,120),frei:!!x.frei,wann:t(x.wann,160),von:isDate(x.von)?x.von:'',ende:isDate(x.ende)?x.ende:'',mit:arr(x.mit).map(m=>t(m,40)).filter(Boolean).slice(0,6),url,offen:!!x.offen,geprueft:by==='willi'?FB.today():'',monate:[],by,stand:'',plan:'',log:[],at:Date.now()}}

/* Suche mit der KI und dem Netz */
let ctl=null,sagt='';
const host=u=>{try{return new URL(u).hostname.replace(/^www\./,'')}catch{return''}};
const frage=()=>{const a=alter(),h=new Date(),bek=docs().filter(nah),gut=bek.filter(x=>arr(x.log).at(-1)?.r==='gut').map(x=>x.title),nie=bek.filter(x=>x.stand==='weg').map(x=>x.title);
 return'Suche im Netz nach Ideen für einen Nachmittag mit Kindern in der Umgebung von '+cfg().ort+'. Heute ist '+iso(h)+'. '+(a.length?'Alter der Kinder: '+a.join(', ')+' Jahre. ':'')+'Höchstens '+MAX()+' Minuten Autofahrt.'+(cfg().mag?' Wünsche: '+cfg().mag+'.':'')+(gut.length?' Das war gut: '+gut.slice(-10).join('; ')+'.':'')+(nie.length?' Das passt nicht: '+nie.slice(-15).join('; ')+'.':'')+'\nFinde bis zu acht verschiedene: Orte, die jetzt geöffnet haben, und Veranstaltungen der nächsten vier Wochen. Mische drinnen und draußen, kostenlos und mit Eintritt. Nur, was eine Webseite belegt, am besten die des Veranstalters. Nichts erfinden; was du nicht findest, bleibt leer. Schon bekannt und nicht noch einmal nennen: '+(bek.slice(-120).map(x=>x.title).join('; ')||'nichts')+'.\nAntworte nur mit einem JSON-Objekt {"items":[{"title":string,"why":string,"pic":string,"where":string,"fahrt":number,"drin":string,"ab":number,"bis":number,"dauer":number,"kosten":string,"frei":boolean,"wann":string,"von":string,"ende":string,"mit":[string],"url":string}]}. title: Name in höchstens sechs Wörtern. why: zwei Sätze in eigenen Worten, was Kinder dort tun. where: Ort oder Stadtteil. fahrt: geschätzte Minuten mit dem Auto. drin: ja, nein oder beides. ab und bis: Alter in Jahren. dauer: Stunden vor Ort. kosten: Eintritt laut Webseite. wann: Öffnungszeiten oder Uhrzeit laut Webseite. von und ende: JJJJ-MM-TT, nur bei Terminen. mit: was man einpacken sollte. url: die Seite, von der die Angaben stammen. pic genau einer von: '+FB.szene.list.map(x=>x[0]).join(' | ')+'.'};
async function suchen(){
 if(ctl)return;if(!cfg().ort)return A.aus_einstellen();
 if(!FB.sample||!FB.limits?.webSearch){sagt='Willi kann im Netz suchen, sobald in den Einstellungen der Integration eine KI eingerichtet ist.';return FB.draw()}
 ctl=new AbortController();sagt='Willi schaut sich um. Das kann ein paar Minuten dauern, du kannst so lange weitermachen.';FB.draw();
 try{
  const r=await FB.sample(frage(),{webSearch:true,cache:false,signal:ctl.signal}),s=r.text,quellen=new Set(arr(r.sources).map(x=>host(x.url)));let l;
  try{l=arr(JSON.parse(s.slice(s.indexOf('{'),s.lastIndexOf('}')+1)).items)}catch{throw{code:'unlesbar'}}
  const da=new Set(docs().map(x=>norm(x.title))),neu=[];
  for(const x of l.slice(0,12)){const d=sauber(x||{},'willi');if(!d.title||!d.url||vorbei(d)||da.has(norm(d.title)))continue;da.add(norm(d.title));d.offen=!quellen.has(host(d.url));const id=await FB.new('outings',d);if(!id)break;neu.push(id)}
  await FB.put('settings/ausfluege_suche',{at:Date.now(),neu:neu.length});
  sagt=neu.length?'':'Diesmal war nichts Neues dabei.';
  if(neu.length)FB.toast(neu.length===1?'Eine neue Idee gefunden.':neu.length+' neue Ideen gefunden.',async()=>{for(const id of neu)if(!await FB.del('outings/'+id))return false});
 }catch(e){sagt=e?.code==='cancelled'?'Suche gestoppt.':e?.code==='unlesbar'?'Die Antwort war nicht lesbar. Versuch es noch einmal.':FB.why(e)}
 ctl=null;FB.draw();
}
A.aus_suchen=suchen;A.aus_stopp=()=>ctl?.abort();

/* Ansicht */
const knopf=(a,on,t,d='')=>`<button data-act="${a}" ${d} aria-pressed="${!!on}">${t}</button>`;
const reihe=(x,t,b)=>`<li>${pic(x.pic)}<span><b>${esc(x.title)}</b><span class="soft">${esc(t)}</span></span>${b}</li>`;
const auf=(x,t='Ansehen')=>`<button data-act="aus_auf" data-id="${esc(x.id)}">${t}</button>`;
const karte=x=>`<button data-act="aus_auf" data-id="${esc(x.id)}">${pic(x.pic)}<b>${esc(x.title)}</b><small>${esc((x.fahrt?'Etwa '+x.fahrt+' Minuten Fahrt, ':'')+zeile(x))}</small></button>`;
const offenBewerten=()=>all().filter(x=>x.plan&&x.plan<FB.today());
function draw(){
 const c=cfg(),su=doc('ausfluege_suche'),a=alter();
 FB.html('aus-wahl',knopf('aus_ort',ort==='raus','Draußen','data-o="raus"')+knopf('aus_ort',ort==='drin','Drinnen','data-o="drin"')+knopf('aus_kurz',kurz,'Höchstens zwei Stunden')+knopf('aus_frei',frei,'Kostenlos'));
 const g=gefiltert(),l=g.slice(0,4).sort((x,y)=>Number(x.fahrt)-Number(y.fahrt));
 FB.html('aus-weg',l.length?`<ul>${l.map(x=>`<li class="${nah(x)?'':'heim'}"><button data-act="aus_auf" data-id="${esc(x.id)}"><span><b>${esc(x.title)}</b><small>${esc(zeile(x))}</small></span>${x.fahrt?`<strong>${esc(x.fahrt)}<span>Min. Fahrt</span></strong>`:'<span></span>'}</button></li>`).join('')}</ul>`:'<p class="aus-nix">Mit dieser Auswahl passt gerade nichts. Nimm einen Filter weg oder lass Willi neu suchen.</p>');
 $('aus-mehr').hidden=g.length<5;
 const h=su.at?'Zuletzt gesucht am '+fmt(new Date(su.at),{day:'numeric',month:'long'})+(su.neu?', '+su.neu+(su.neu===1?' neue Idee.':' neue Ideen.'):', nichts Neues.'):'';
 FB.html('aus-suche',`<h2>${c.ort?'Rund um '+esc(c.ort):'Wo seid ihr zu Hause?'}</h2><p class="soft gap">${c.ort?`Bis ${MAX()} Minuten Fahrt${a.length?', Kinder mit '+a.join(' und ')+' Jahren':''}.${c.mag?' '+esc(c.mag)+'.':''} ${h}`:'Mit Ort und Alter der Kinder findet Willi Ziele und Termine in eurer Nähe.'}</p>
 ${sagt?`<p class="gap" role="status">${esc(sagt)}</p>`:''}<div class="row gap">${c.ort?(ctl?'<button data-act="aus_stopp">Stopp</button>':'<button class="go" data-act="aus_suchen">Neue Ideen suchen</button>')+'<button data-act="aus_einstellen">Ändern</button>':'<button class="go" data-act="aus_einstellen">Ort eintragen</button>'}</div>`);
 const p=geplant(),b=offenBewerten(),m=all().filter(x=>x.stand==='gemerkt'&&!x.plan&&!vorbei(x));
 FB.html('aus-plan',(b.length?`<h2 class="gap2">Wie war es?</h2><ul class="aus-liste">${b.map(x=>reihe(x,datum(x.plan),auf(x,'Bewerten'))).join('')}</ul>`:'')
  +`<h2 class="gap2">Geplant</h2>${p.length?`<ul class="aus-liste">${p.map(x=>reihe(x,fmt(day(x.plan),{weekday:'long',day:'numeric',month:'long'}),auf(x))).join('')}</ul>`:'<p class="soft gap">Noch nichts. Öffne eine Idee und such einen Tag aus.</p>'}`
  +(m.length?`<h2 class="gap2">Gemerkt</h2><ul class="aus-liste">${m.map(x=>reihe(x,zeile(x),auf(x))).join('')}</ul>`:''));
 const w=x=>x.stand!=='weg'&&!vorbei(x),n=docs().filter(x=>nah(x)&&w(x)).sort((x,y)=>(y.at||0)-(x.at||0)),mo=new Date().getMonth()+1,u=all().filter(x=>!nah(x)&&w(x)&&(!arr(x.monate).length||x.monate.includes(mo)));
 FB.html('aus-nah',n.length?`<h2>In eurer Nähe</h2><div class="aus-karten">${n.map(karte).join('')}</div><div class="gap2"></div>`:'');
 FB.html('aus-immer',`<div class="aus-karten">${u.map(karte).join('')}</div>`);
 const e=all().filter(x=>arr(x.log).length).sort((x,y)=>zuletzt(y).localeCompare(zuletzt(x))),R={gut:'Gern wieder',ok:'War in Ordnung',nie:'Nicht noch einmal'};
 FB.html('aus-war',e.length?`<h2 class="gap2">Da wart ihr schon</h2><ul class="aus-liste">${e.slice(0,20).map(x=>reihe(x,datum(zuletzt(x))+', '+(R[arr(x.log).at(-1).r]||''),auf(x))).join('')}</ul>`:'');
}
const neuzeichnen=()=>FB.keep(draw);
A.aus_ort=b=>{ort=ort===b.dataset.o?'':b.dataset.o;runde=0;neuzeichnen()};
A.aus_kurz=()=>{kurz=!kurz;neuzeichnen()};A.aus_frei=()=>{frei=!frei;neuzeichnen()};A.aus_mehr=()=>{runde++;neuzeichnen()};
A.aus_einstellen=()=>{const c=cfg(),k=FB.col('kids'),al=c.alter||{},t=FB.today(),jetzt=id=>al[id]?.n?Number(al[id].n)+(isDate(al[id].at)?Math.floor((day(t)-day(al[id].at))/31557600000):0):null;
 FB.formular({title:'Rund um euer Zuhause',value:{ort:c.ort,max:String(MAX()),mag:c.mag,...Object.fromEntries(k.map(x=>['a_'+x.id,jetzt(x.id)])),frei:al.x?jetzt('x'):null},
  fields:[['ort','Ort oder Postleitzahl, ohne Straße'],['max','Wie weit darf es sein?','select',[['15','15 Minuten'],['30','30 Minuten'],['45','45 Minuten'],['60','eine Stunde'],['90','anderthalb Stunden']]],...(k.length?k.map(x=>['a_'+x.id,'Alter von '+esc(x.name),'number',null,18]):[['frei','Alter des Kindes','number',null,18]]),['mag','Was mögt ihr, was nicht?']],
  save:async o=>{const alt={};for(const x of k){const n=int(o['a_'+x.id],1,18,0);if(n)alt[x.id]=n===jetzt(x.id)?al[x.id]:{n,at:t}}if(!k.length){const n=int(o.frei,1,18,0);if(n)alt.x={n,at:t}}
   const ok=await FB.put('settings/ausfluege',{ort:o.ort.trim().slice(0,80),max:int(o.max,5,180,30),mag:o.mag.trim().replace(/\.$/,''),alter:alt});if(ok)FB.toast('Gespeichert.');return ok}});
 $('formular').querySelector('.gap').insertAdjacentHTML('beforeend','<p class="soft" style="margin-top:6px">Ort, Alter und Vorlieben fließen in die Suche im Netz ein, eure Namen nicht.</p>')};

A.aus_auf=b=>{const x=get(b.dataset.id);if(!x)return;const t=FB.today(),alt=x.plan&&x.plan<t,f=(n,v)=>v?`<dt>${n}</dt><dd>${v}</dd>`:'',id=`data-id="${esc(x.id)}"`;
 const tage=[...Array(14)].map((_,i)=>iso(add(new Date(),i))).filter(k=>(!x.von||k>=x.von)&&(!x.ende||k<=x.ende)).slice(0,7);
 FB.dialog(`<div class="aus-kopf">${pic(x.pic)}<h2>${esc(x.title)}</h2><button data-act="close">Schließen</button></div><p class="gap">${esc(x.why)}</p>
 <dl class="aus-fakt">${f('Wo',x.where?`${esc(x.where)}${x.fahrt?', etwa '+esc(x.fahrt)+' Minuten Fahrt':''}<br><a href="https://www.google.com/maps/search/?api=1&query=${esc(encodeURIComponent(x.title+' '+x.where))}" target="_blank" rel="noopener noreferrer">Auf der Karte zeigen</a>`:'')}${f('Wann',esc([termin(x),x.wann].filter(Boolean).join('. ')))}${f('Dauer',esc(std(x.dauer)))}${f('Kosten',esc(x.kosten))}${f('Alter',x.ab||x.bis<99?esc(x.bis<99?(x.ab||0)+' bis '+x.bis+' Jahre':'ab '+x.ab+' Jahren'):'')}${f('Mitnehmen',esc(arr(x.mit).join(', ')))}${f('Quelle',/^https:\/\//.test(x.url||'')?`<a href="${esc(x.url)}" target="_blank" rel="noopener noreferrer">${esc(host(x.url))}</a>`:'')}</dl>
 ${x.by==='willi'?`<p class="soft gap">${x.geprueft?'Gefunden am '+esc(datum(x.geprueft))+'. ':''}${x.offen?'Die Quelle ließ sich nicht bestätigen. ':''}Schau vor der Fahrt nach, ob geöffnet ist.</p>`:''}
 ${alt?`<h3 class="gap2">Wie war es am ${esc(datum(x.plan))}?</h3><div class="row gap"><button class="go" data-act="aus_war" ${id} data-r="gut">Gern wieder</button><button data-act="aus_war" ${id} data-r="ok">War in Ordnung</button><button data-act="aus_war" ${id} data-r="nie">Nicht noch einmal</button><button class="bare" data-act="aus_ohne" ${id}>Ist ausgefallen</button></div>`
 :`<h3 class="gap2">Wann passt es?</h3><div class="aus-tage">${tage.map(k=>{const w=wetter(k);return`<button data-act="aus_plan" ${id} data-k="${k}" class="${x.plan===k?'is':''}" aria-label="${esc(tag(k))}${x.plan===k?', eingeplant':''}">${esc(k===t?'Heute':fmt(day(k),{weekday:'short'}))}<small>${esc(w?Math.round(w.t)+'°, '+(w.r>=60?'Regen':w.r>=30?'Schauer':'trocken'):fmt(day(k),{day:'numeric',month:'numeric'}))}</small></button>`}).join('')}</div>
 <div class="gap"><label for="aus-tag">Anderer Tag</label><input id="aus-tag" type="date" min="${esc(x.von>t?x.von:t)}" ${x.ende?`max="${esc(x.ende)}"`:''} data-act="aus_tag" ${id} value="${esc(x.plan||'')}"></div>`}
 <div class="row gap2">${x.plan&&!alt?`<button data-act="aus_ohne" ${id}>Nicht mehr planen</button>`:''}<button data-act="aus_merken" ${id}>${x.stand==='gemerkt'?'Nicht mehr merken':'Merken'}</button><button class="bare" data-act="aus_weg" ${id}>Nichts für uns</button></div>`)};
const fertig=async(p,t)=>{const u=await p;if(u){FB.close();FB.toast(t,u)}};
A.aus_plan=b=>{const x=get(b.dataset.id);if(x)fertig(planen(x.id,b.dataset.k),x.title+' ist für '+tag(b.dataset.k)+' geplant.')};
FB.change.aus_tag=e=>{const x=get(e.dataset.id),k=e.value;if(x&&isDate(k)&&k>=FB.today()&&(!x.ende||k<=x.ende)&&(!x.von||k>=x.von))fertig(planen(x.id,k),x.title+' ist für '+tag(k)+' geplant.')};
A.aus_ohne=b=>fertig(aendern(b.dataset.id,{plan:''}),'Aus dem Plan genommen.');
A.aus_merken=b=>{const an=get(b.dataset.id)?.stand!=='gemerkt';fertig(aendern(b.dataset.id,{stand:an?'gemerkt':''}),an?'Gemerkt.':'Nicht mehr gemerkt.')};
A.aus_weg=b=>fertig(aendern(b.dataset.id,{stand:'weg',plan:''}),'Das schlägt Willi nicht mehr vor.');
A.aus_war=b=>{const x=get(b.dataset.id),r=b.dataset.r;if(x)fertig(aendern(x.id,{plan:'',stand:r==='nie'?'weg':'',log:[...arr(x.log),{date:x.plan||FB.today(),r}].slice(-20)}),'Willi merkt es sich.')};
A.aus_neu=()=>FB.formular({title:'Eigene Idee',value:{drin:'beides',fahrt:null},fields:[['title','Was habt ihr vor?'],['why','Worum geht es?'],['where','Ort'],['fahrt','Fahrzeit in Minuten','number',null,300],['drin','Drinnen oder draußen','select',[['beides','beides'],['ja','drinnen'],['nein','draußen']]],['kosten','Kosten'],['url','Webseite'],['pic','Bild','select',FB.szene.list]],
 save:async o=>{const d=sauber({...o,frei:/^(0|kostenlos|gratis|frei)/i.test(o.kosten.trim())},'familie');if(!d.title){FB.toast('Gib der Idee noch einen Namen.');return false}const id=await FB.new('outings',{...d,stand:'gemerkt'});if(id)FB.toast('Gemerkt.',()=>FB.del('outings/'+id));return!!id}});

/* nächster Samstag oder Sonntag, solange für das Wochenende nichts geplant ist */
const wochenende=()=>{const h=new Date(),d=h.getDay(),sa=iso(add(h,d===0?-1:6-d)),so=iso(add(h,d===0?0:7-d));return geplant().some(x=>x.plan===sa||x.plan===so)?'':d===0?(h.getHours()<14?so:''):sa};

FB.module({id:'ausfluege',name:'Ausflüge',person:'Willi Wanderlust',short:'Willi',role:'Ideen für den Nachmittag',color:'#b84a00',tint:'#ffc48a',active:true,cols:['outings'],
 views:[{hash:'ausfluege',title:'Wohin heute?',lead:()=>{const p=geplant()[0];return p?`Als Nächstes: ${p.title}, ${tag(p.plan)}.`:'Vorschläge für einen Nachmittag mit den Kindern.'},
  html:'<div class="aus-wahl" id="aus-wahl"></div><div class="aus-weg" id="aus-weg"></div><button class="gap" id="aus-mehr" data-act="aus_mehr">Andere zeigen</button><div class="cols aus-spalten gap2"><div><div id="aus-nah"></div><div class="row sp"><h2>Geht überall</h2><button data-act="aus_neu">Eigene Idee</button></div><div id="aus-immer"></div></div><div><div class="tint" id="aus-suche"></div><div id="aus-plan"></div><div id="aus-war"></div></div></div>',draw:neuzeichnen}],
 status(){const p=geplant()[0],n=offenBewerten().length;return{text:p?p.title+', '+tag(p.plan,{weekday:'short',day:'numeric',month:'numeric'}):cfg().ort?docs().filter(x=>nah(x)&&x.stand!=='weg'&&!vorbei(x)).length+' Ideen in der Nähe':'Kennt euren Ort noch nicht',count:n}},
 brief(){const p=geplant().filter(x=>x.plan===FB.today());return p.length?[{text:'Ausflug heute: '+p.map(x=>x.title).join(' und ')+'.'}]:[]},
 blocks(){const m=iso(add(new Date(),1)),p=geplant().find(x=>x.plan<=m);return p?[{html:`<h2>Ausflug ${esc(tag(p.plan))}</h2><div class="aus-heute">${pic(p.pic)}<div><h3>${esc(p.title)}</h3><p class="soft">${esc(zeile(p))}${arr(p.mit).length?'<br>Mitnehmen: '+esc(p.mit.join(', ')):''}</p><div class="gap">${auf(p)}</div></div></div>`}]:[]},
 week:k=>geplant().filter(x=>x.plan===k).map(x=>({text:x.title})),
 suggest(){const s=offenBewerten().slice(0,1).map(x=>({text:'Wie war „'+x.title+'“?',act:'aus_auf',data:{id:x.id},label:'Bewerten'})),k=wochenende(),x=k&&vorschlag(k)[0];
  if(x)s.push({text:(k===FB.today()?'Heute':'Am '+fmt(day(k),{weekday:'long'}))+' ist kein Ausflug geplant. Wie wäre „'+x.title+'“?',act:'aus_auf',data:{id:x.id},label:'Ansehen'});return s},
 ideas:()=>[{text:'Was können wir heute Nachmittag mit den Kindern machen?'}],
 context:()=>'AUSFLÜGE. Umkreis '+MAX()+' Minuten'+(cfg().ort?' um '+cfg().ort:', Ort noch nicht eingetragen')+(alter().length?', Alter der Kinder '+alter().join(', '):'')+'. Passende Ideen (id, Titel, Ort, Fahrminuten, drinnen, Stunden, Kosten, Termin): '+JSON.stringify(vorschlag().slice(0,25).map(x=>[x.id,x.title,x.where,x.fahrt,x.drin,x.dauer,x.kosten,termin(x)]))+'. Geplant: '+JSON.stringify(geplant().map(x=>[x.id,x.title,x.plan]))+'. Schlage nur Ideen aus dieser Liste vor und erfinde keine Orte oder Öffnungszeiten. Neue Ideen aus der Umgebung sucht Willi über den Knopf „Neue Ideen suchen“ auf seiner Seite.',
 tools:[
  {name:'ausflug_planen',description:'Plant eine vorhandene Ausflugsidee an einem Tag ein.',props:{id:{type:'string'},datum:{type:'string',description:'JJJJ-MM-TT'}},need:['id','datum'],run:async i=>{const x=get(String(i.id));if(!x)throw new Error('Idee unbekannt');if(!isDate(i.datum)||i.datum<FB.today()||x.ende&&i.datum>x.ende||x.von&&i.datum<x.von)throw new Error('An diesem Tag geht es nicht');const undo=await planen(x.id,i.datum);return undo&&{text:x.title+' für '+tag(i.datum)+' geplant',undo}}},
  {name:'ausflug_merken',description:'Merkt eine neue Ausflugsidee, die die Familie nennt. Nichts dazuerfinden.',props:{titel:{type:'string'},beschreibung:{type:'string'},ort:{type:'string'},drinnen:{type:'string',enum:['ja','nein','beides']},bild:{type:'string',enum:FB.szene.list.map(x=>x[0])},webseite:{type:'string'},datum:{type:'string',description:'JJJJ-MM-TT, wenn schon ein Tag feststeht'}},need:['titel'],run:async i=>{const d=sauber({title:i.titel,why:i.beschreibung,where:i.ort,drin:i.drinnen,pic:i.bild,url:i.webseite},'familie');if(!d.title)throw new Error('titel fehlt');if(i.datum&&(!isDate(i.datum)||i.datum<FB.today()))throw new Error('Datum ungültig oder vergangen');const id=await FB.new('outings',{...d,stand:'gemerkt',plan:i.datum||''});return id&&{text:'Ausflugsidee: '+d.title+(i.datum?', '+tag(i.datum):''),ref:'outings/'+id,undo:()=>FB.del('outings/'+id)}}}
 ]});
}

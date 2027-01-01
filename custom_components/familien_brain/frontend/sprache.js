/* Spracheingabe. Knopf: <button type="button" data-act="sprich" data-feld="id des Eingabefelds">, FB.gesagt[id]=async()=>{} läuft, sobald ausgeredet ist.
   Vier Wege, je nach Gerät: die Spracheingabe des Browsers (Safari nur über https, Chromium und damit Fully auch über http),
   die Spracherkennung von Home Assistant (Aufnahme hier, nur über https), die Spracheingabe der Home-Assistant-App (auch über http),
   zuletzt das Mikrofon der Bildschirmtastatur. */
{
const FB=window.FB,$=FB.$,A=FB.act;
const Browser=window.SpeechRecognition||window.webkitSpeechRecognition,finger=matchMedia('(pointer:coarse)').matches;
let claude=null,taste=false,ha=null,app=null,lauf=null;
const fully=window.fully||(()=>{try{return window.parent.fully}catch{return null}})();
const mikro=window.isSecureContext&&!!navigator.mediaDevices?.getUserMedia&&!!window.AudioWorkletNode;
const merke={get:()=>{try{return Number(localStorage.fb_sprache)||0}catch{return 0}},set:n=>{try{localStorage.fb_sprache=n}catch{}}};
const knoepfe=()=>document.querySelectorAll('[data-act=sprich]');
const zeigen=()=>{const geht=claude||Browser&&!taste||ha||app||finger;knoepfe().forEach(b=>{const an=lauf?.knopf===b;b.hidden=!geht;b.setAttribute('aria-pressed',an);b.setAttribute('aria-label',an?'Aufnahme beenden':'Sprechen')})};
const TASTATUR=(window.isSecureContext?'':'Ohne https ist das Mikrofon hier gesperrt. ')+'Tippe auf der Tastatur auf das Mikrofon und sprich.';
const WARUM={still:'Ich habe nichts gehört. Tippe noch einmal und sprich dann.',nein:fully?'Fully gibt das Mikrofon nicht frei. Schalte dort unter Web Content Settings „Enable Microphone Access“ ein.':'Das Mikrofon ist nicht freigegeben. Erlaube es für diese Seite oder schreib deinen Text.',belegt:'Das Mikrofon ist gerade belegt oder nicht gefunden. Versuch es gleich noch einmal.',weg:'Die Spracheingabe war gerade nicht erreichbar. Tippe noch einmal auf das Mikrofon.'};

function schreib(l){l.feld.value=(l.vorher+(l.vorher&&l.fest+l.teil?' ':'')+(l.fest+l.teil).trim()).slice(0,l.feld.maxLength>0?l.feld.maxLength:4000);l.feld.scrollTop=l.feld.scrollHeight;l.feld.dispatchEvent(new Event('input',{bubbles:true}))}
/* Anhalten. Manche Geräte melden das Ende nie, dann beendet die Seite selbst, damit der Knopf nicht hängen bleibt */
function halt(l){if(l.stopp)return;l.stopp=setTimeout(()=>ende(l,''),l.art==='ha'?20000:l.art==='claude'?4000:1500);try{l.halt()}catch{}}
/* Nach einer Pause ist ausgeredet, damit niemand mit vollen Händen tippen muss */
function warte(l){clearTimeout(l.uhr);l.uhr=setTimeout(()=>lauf===l&&halt(l),l.gehoert?2500:(l.fest+l.teil).trim()?3500:12000)}
function ende(l,warum){
 if(lauf!==l)return;clearTimeout(l.uhr);clearTimeout(l.stopp);l.ab.forEach(f=>f());lauf=null;l.feld.placeholder=l.platz;zeigen();
 const text=(l.fest+l.teil).trim();if(text)schreib(l);
 if(warum==='selbst')return;
 if(!warum&&text)return FB.gesagt[l.feld.id]?.();
 if(warum==='taste')return FB.toast(finger?'Tippe ins Feld und dann auf der Tastatur auf das Mikrofon.':WARUM.weg);
 if(!text||warum)FB.toast(WARUM[warum]||WARUM.still)}

function mitClaude(l){
 const d=claude;l.art='claude';l.halt=()=>{d.stop().catch(()=>{})};
 l.ab=[d.onPartial(e=>{l.teil=e.text;schreib(l);warte(l)}),d.onFinal(e=>{l.fest+=e.text;l.teil='';schreib(l);warte(l)}),
  d.onState(e=>{if(e.state==='listening'){l.feld.placeholder='Ich höre zu …';warte(l)}
   if(e.state==='idle'){const r=e.reason;if(r==='unavailable')claude=null;
    ende(l,['stopped','viewer_stopped','time_limit'].includes(r)?'':r==='hidden'||r==='dismissed'?'selbst':r==='not_granted'?'nein':r==='rate_limited'?'belegt':'weg')}})];
 d.start({language:'de'}).catch(e=>{if(e?.code==='unavailable')claude=null;ende(l,{not_granted:'nein',dismissed:'selbst',stopped:'selbst',rate_limited:'belegt'}[e?.code]||'weg')})}

/* Android liefert denselben Satz mehrfach, jedes Mal etwas länger; der längere ersetzt den kürzeren */
const fuegen=l=>l.map(t=>t.trim()).filter(Boolean).reduce((a,t)=>{const v=a.at(-1);if(v&&t.toLowerCase().startsWith(v.toLowerCase()))a[a.length-1]=t;else if(!v||!v.toLowerCase().startsWith(t.toLowerCase()))a.push(t);return a},[]).join(' ');
function mitBrowser(l){
 const r=new Browser();let fehler='';r.lang='de-DE';r.interimResults=true;r.continuous=true;const start=Date.now();
 l.halt=()=>r.stop();l.ab=[()=>{r.onresult=r.onend=r.onerror=null;try{r.abort()}catch{}}];
 r.onstart=()=>{l.feld.placeholder='Ich höre zu …';warte(l)};
 r.onresult=e=>{l.teil=fuegen([...e.results].map(x=>x[0].transcript));merke.set(0);schreib(l);warte(l)};
 r.onerror=e=>{fehler=e.error};
 /* In manchen Apps lehnt der Browser immer ab, deshalb gilt erst die zweite Ablehnung */
 r.onend=()=>{if(/not-allowed/.test(fehler)){/* Sofort abgelehnt heißt: Es kam gar keine Frage */const n=merke.get()+(fehler==='service-not-allowed'||finger&&Date.now()-start<400?2:1);merke.set(n);if(n>1)taste=true;
   if(taste&&ha&&lauf===l){l.ab.forEach(f=>f());return mitHA(l)}
   if(taste&&app&&lauf===l){ende(l,'selbst');return mitApp(l.feld)}
   /* In Fully lässt es sich freischalten, deshalb dort jedes Mal neu versuchen */
   if(fully){taste=false;merke.set(0);return ende(l,'nein')}return ende(l,finger?'taste':'nein')}
  ende(l,{'audio-capture':'belegt','no-speech':'still',aborted:'selbst',network:'weg','language-not-supported':'weg'}[fehler]||'')};
 try{r.start()}catch{ende(l,'weg')}}

/* Aufnehmen und an die Spracherkennung von Home Assistant schicken. Der Text kommt erst am Ende, deshalb erkennt die Lautstärke die Pause */
async function mitHA(l){
 l.art='ha';l.ab=[];let strom,ton,d,zu=false,grund=.02;const puffer=[];
 l.halt=()=>{if(zu)return;zu=true;strom?.getTracks().forEach(t=>t.stop());l.feld.placeholder='Einen Moment …';d?d.ende():strom||ende(l,'still')};
 l.ab.push(()=>{zu=true;strom?.getTracks().forEach(t=>t.stop());ton?.close().catch(()=>{});d?.ab()});
 const aus=()=>{if(lauf===l)return false;strom?.getTracks().forEach(t=>t.stop());ton?.close().catch(()=>{});d?.ab();return true};
 try{
  /* Noch im Fingertipp anlegen, sonst bleibt der Ton auf dem iPhone stumm */
  ton=new AudioContext();ton.resume().catch(()=>{});
  strom=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true,noiseSuppression:true,autoGainControl:true}});if(aus())return;
  await ton.audioWorklet.addModule('aufnahme.js');if(aus())return;
  const k=new AudioWorkletNode(ton,'aufnahme',{numberOfOutputs:0,channelCount:1,channelCountMode:'explicit'});
  k.port.onmessage=({data:{ton:t,laut}})=>{if(zu||lauf!==l)return;d?d.sende(t):puffer.push(t);
   const spricht=laut>Math.max(.006,grund*3);grund=Math.min(laut,grund*1.01+1e-5);if(spricht){l.gehoert=true;warte(l)}};
  ton.createMediaStreamSource(strom).connect(k);l.feld.placeholder='Ich höre zu …';warte(l);
  const lang=setTimeout(()=>lauf===l&&halt(l),60000);l.ab.push(()=>clearTimeout(lang));
  const x=await ha.start(ton.sampleRate,{text:t=>{l.fest=t;ende(l,'')},fehler:c=>ende(l,c==='stt-no-text-recognized'?'still':'weg')});
  d=x;if(aus())return;puffer.splice(0).forEach(t=>d.sende(t));if(zu)d.ende();
 }catch(e){ende(l,{NotAllowedError:'nein',NotFoundError:'belegt',NotReadableError:'belegt',AbortError:'belegt'}[e?.name]||'weg')}}

/* Die App legt ihr eigenes Fenster über die Seite. Jeder Satz kommt einzeln an, auch wenn jemand dort weiterspricht */
async function mitApp({id}){
 try{await app.start(t=>{/* Die Seite kann das Feld inzwischen neu gezeichnet haben */const feld=$(id);if(!t||!feld)return;const v=feld.value.trim();feld.value=(v+(v?' ':'')+t).slice(0,feld.maxLength>0?feld.maxLength:4000);feld.dispatchEvent(new Event('input',{bubbles:true}));FB.gesagt[feld.id]?.()})}
 catch{FB.toast(WARUM.weg)}}

A.sprich=b=>{
 if(lauf){const l=lauf;if(l.knopf===b)return halt(l);halt(l)}
 const feld=$(b.dataset.feld);if(!feld||feld.disabled||lauf)return;
 if(app&&!claude&&(!window.isSecureContext||!ha&&(!Browser||taste)))return mitApp(feld);
 if(!claude&&!ha&&(!Browser||taste)){feld.focus();return FB.toast(TASTATUR)}
 lauf={knopf:b,feld,platz:feld.placeholder,vorher:feld.value.trim(),fest:'',teil:'',ab:[],uhr:0,halt(){}};feld.placeholder='Einen Moment …';zeigen();
 claude?mitClaude(lauf):Browser&&!taste?mitBrowser(lauf):mitHA(lauf)};

/* Absenden während der Aufnahme beendet sie zuerst, danach geht der Text von selbst weiter. Wer selbst tippt, übernimmt */
const erst=e=>{if(lauf&&e.target.contains(lauf.feld)){e.preventDefault();e.stopPropagation();halt(lauf)}};
addEventListener('submit',erst,true);addEventListener('keydown',e=>{if(e.key==='Enter')erst(e)},true);
addEventListener('input',e=>{if(e.isTrusted&&lauf&&e.target===lauf.feld){const l=lauf;l.fest=l.teil='';const stopp=l.halt;ende(l,'selbst');stopp()}},true);

/* Gesprochenes in die Schreibweise bringen, die Termine und To-dos lesen: „halb vier“ wird 15:30 Uhr, „am dritten Januar“ wird 3. Januar.
   Stunden von eins bis sechs ohne „früh“, „morgens“ oder „nachts“ meinen den Nachmittag. o.zeit false lässt Uhrzeiten in Ruhe, o.namen macht aus „für Anna“ @Anna */
const EIN=['null','ein','zwei','drei','vier','fünf','sechs','sieben','acht','neun','zehn','elf','zwölf','dreizehn','vierzehn','fünfzehn','sechzehn','siebzehn','achtzehn','neunzehn'],ZEHN=['','','zwanzig','dreißig','vierzig','fünfzig'];
const ZAHL={eins:1,eine:1,einem:1,einer:1,einen:1,zwo:2},ORD={};
for(let n=0;n<60;n++){const e=n%10,w=n<20?EIN[n]:(e?EIN[e]+'und':'')+ZEHN[n/10|0];ZAHL[w]=n;if(n&&n<32){const s={1:'erst',3:'dritt',7:'siebt',8:'acht'}[n]||w+(n<20?'t':'st');for(const x of['e','en','er','es'])ORD[s+x]=n}}
const oder=o=>Object.keys(o).sort((a,b)=>b.length-a.length).join('|'),Z='(\\d{1,2}|'+oder(ZAHL)+')',O='('+oder(ORD)+'|\\d{1,2}(?:\\.|te[nrs]?|ste[nrs]?))',zahl=x=>ZAHL[x.toLowerCase()]??parseInt(x,10),ord=x=>ORD[x.toLowerCase()]??parseInt(x,10);
const TAGE='sonntag|montag|dienstag|mittwoch|donnerstag|freitag|samstag',MON='januar|februar|märz|april|mai|juni|juli|august|september|oktober|november|dezember',ENDE='(?=[\\s,.!?])';
FB.gesprochen=(s,o={})=>{
 let r=' '+String(s||'').replace(/\s+/g,' ').trim()+' ';const jetzt=new Date(),zwei=n=>String(n).padStart(2,'0');
 const mach=(re,f)=>{r=r.replace(new RegExp(re,'gi'),f)},datum=d=>' '+d.getDate()+'.'+(d.getMonth()+1)+'.'+d.getFullYear();
 mach('^\\s(?:(?:bitte|ähm?|also|hey|trage?|schreibe?|notiere?|setze?|füge?|erinnere?|mich|uns|mir|daran|neue[rs]?|termin|to-?do|aufgabe|ein:?|hinzu:?|wir haben|ich habe|wir müssen|ich muss|dass),? )+(?=\\S)',x=>/^ (?:(?:ein|neue[rs]?|termin|to-?do|aufgabe),? )+$/i.test(x)&&!/termin|to-?do|aufgabe/i.test(x)?x:' ');
 mach(',?\\s(?:bitte\\s)?(?:in den kalender|in die liste|auf die liste|(?:in |auf )?(?:die )?to-?do-?liste)(?:\\s(?:eintragen|ein|setzen|schreiben))?[.!]?\\s$',' ');mach(',?\\s(?:eintragen|bitte)[.!]?\\s$',' ');mach('\\sdaran,?(?=\\s)','');
 for(const n of o.namen||[]){const q=n.replace(/[^\p{L}\p{N} -]/gu,'');if(q&&!/@/.test(r)){r=r.replace(new RegExp('\\sfür\\s'+q+ENDE,'i'),' @'+q);r=r.replace(new RegExp('^\\s'+q+'\\s(?:soll|muss)\\s','i'),' @'+q+' ')}}
 /* Tage */
 const inWoche=(w,t)=>{const i='sonntag montag dienstag mittwoch donnerstag freitag samstag'.split(' ').indexOf(t.toLowerCase()),m=new Date(jetzt);m.setDate(m.getDate()-(m.getDay()+6)%7+7*(typeof w==='number'?w:/^über/i.test(w)?2:1)+(i+6)%7);return datum(m)};
 mach('\\s(?:vom|von)?\\s?'+O+'\\s?('+MON+')?\\sbis\\s(?:zum\\s)?'+O+'\\s?('+MON+')'+ENDE,(_,d,m,d2,m2)=>{const z=m=>MON.split('|').indexOf(m.toLowerCase())+1;return' vom '+ord(d)+'.'+z(m||m2)+'. bis '+ord(d2)+'.'+z(m2)+'.'});
 mach('\\sin\\s'+Z+'\\swochen?\\s(?:am\\s)?('+TAGE+')'+ENDE,(_,n,t)=>inWoche(zahl(n),t));
 mach('\\s('+TAGE+')(früh|morgen|vormittag|mittag|nachmittag|abend)'+ENDE,(_,a,b)=>' '+a+' '+b);
 mach('\\s'+O+'\\s?('+MON+')'+ENDE,(_,d,m)=>' '+ord(d)+'. '+m);
 mach('\\s(am|vom|bis zum|zum|bis|den|der)\\s'+O+'\\s'+O+ENDE,(x,v,d,m)=>ord(m)>12?x:' '+v+' '+ord(d)+'.'+ord(m)+'.');
 mach('\\s(am|bis zum)\\s'+O+'(?=\\s(?!bis|\\d|'+MON+')|,)',(x,v,d)=>{const n=ord(d);if(!n||n>31||/^\d+$/.test(d))return x;const t=new Date(jetzt.getFullYear(),jetzt.getMonth()+(n<jetzt.getDate()?1:0),n);return t.getDate()===n?datum(t):x});
 mach('\\s(?:am\\s)?((?:über)?nächste)r?\\swoche\\s(?:am\\s)?('+TAGE+')'+ENDE,(_,w,t)=>inWoche(w,t));
 mach('\\s(?:am\\s)?('+TAGE+')\\s(?:in\\s(?:der\\s)?)?((?:über)?nächste)r?n?\\swoche'+ENDE,(_,t,w)=>inWoche(w,t));
 mach('\\sin\\s'+Z+'\\s(tag|woche|monat)(e?n?)'+ENDE,(_,n,u,e)=>' in '+zahl(n)+' '+u+e);mach('\\salle\\s'+Z+'\\s(?=tage|wochen|monate|jahre)',(_,n)=>' alle '+zahl(n)+' ');
 mach('\\sam\\swochenende'+ENDE,' am Samstag');
 if(o.zeit===false)return r.trim().replace(/[.!?]+$/,'');
 /* Uhrzeiten. Erst die Tageszeit merken, dann alles auf HH:MM Uhr bringen */
 let teil='';const merk=(re,t)=>{mach(re,x=>{teil=teil||t;return' '})};
 mach('\\s(heute|morgen|übermorgen|'+TAGE+')\\s(früh|morgen|vormittag|mittag|nachmittag|abend|nacht)'+ENDE,(x,a,b)=>{teil=teil||({'früh':'morgens',morgen:'morgens',vormittag:'vormittags',mittag:'mittags',nachmittag:'nachmittags',abend:'abends',nacht:'nachts'})[b.toLowerCase()];return' '+a});
 for(const t of['morgens','vormittags','mittags','nachmittags','abends','nachts'])merk('\\s(?:'+t+(t==='morgens'?'|in der früh|frühmorgens':t==='abends'?'|am abend':t==='nachmittags'?'|am nachmittag':t==='vormittags'?'|am vormittag':'')+')'+ENDE,t);
 let hatZeit=false;const st=(h,m=0,fest)=>{hatZeit=true;if(!fest&&h<12){if(teil==='abends'&&h>=5||teil==='nachmittags'&&h<=7||teil==='mittags'&&h<=3||!teil&&h>=1&&h<=6)h+=12}return zwei(h)+':'+zwei(m)+' Uhr'};
 const vor=h=>h===1?12:h===0?23:h-1,V='\\s((?:um|ab|gegen|von|bis|so gegen|ungefähr um)\\s)?',v=x=>' '+(x?/^(so|ung)/i.test(x)?'um ':x:'');
 mach(V+'(fünf|zehn|5|10)\\s(vor|nach)\\shalb\\s'+Z+'(?:\\suhr)?'+ENDE,(_,a,m,w,h)=>v(a)+st(vor(zahl(h)),30+(/vor/i.test(w)?-1:1)*zahl(m)));
 mach(V+'halb\\s'+Z+'(?:\\suhr)?'+ENDE,(_,a,h)=>v(a)+st(vor(zahl(h)),30));
 mach(V+'(viertel|fünf|zehn|zwanzig|5|10|20)\\s(vor|nach)\\s'+Z+'(?:\\suhr)?'+ENDE,(_,a,m,w,h)=>{const n=/viertel/i.test(m)?15:zahl(m);return v(a)+(/vor/i.test(w)?st(vor(zahl(h)),60-n):st(zahl(h),n))});
 mach(V+'(drei)?viertel\\s'+Z+'(?:\\suhr)?'+ENDE,(_,a,d,h)=>v(a)+st(vor(zahl(h)),d?45:15));
 const Z60=Z+'(?:\\suhr(?:\\sund)?\\s'+Z+'(?:\\sminuten)?(?!\\s?uhr)|[:.](\\d\\d)(?:\\suhr)?|\\suhr)'+ENDE;
 mach('\\s(von\\s)'+Z+'\\s(?:uhr\\s)?bis\\s'+Z+'(\\suhr)?(?=[\\s,!?])(?!\\s(?:'+TAGE+'|'+MON+'))',(x,a,h,h2)=>{h=zahl(h);h2=zahl(h2);if(h>24||h2>24)return x;const e=h2<=h&&h2+12<24?h2+12:h2;return' von '+st(h)+' bis '+st(e)});
 mach(V+Z60,(x,a,h,m,m2,wo,ganz)=>{/* 23.12. ist ein Tag, keine Uhrzeit */if(m2!==undefined&&!/[:u]/i.test(x.replace(a||'',''))&&ganz[wo+x.length]==='.'&&!/^(um|gegen|so|ung)/i.test(a||''))return x;const n=zahl(h),k=m2!==undefined?Number(m2):m?zahl(m):0;if(n>24||k>59||n===24&&k)return x;return v(a)+st(n,k,/^0\d/.test(h))});
 mach('\\s(um|ab|gegen)\\s'+Z+'(?=[\\s,!?]|\\.\\s)(?!\\s?uhr)',(x,a,h)=>{const n=zahl(h);return n>24?x:' '+a+' '+st(n)});
 mach('\\s(ab|bis|gegen)\\s(\\d\\d:\\d\\d)',(x,a,b)=>/ab|gegen/i.test(a)?' um '+b:x);
 r=r.trim().replace(/[.!?]+$/,'');return teil&&!hatZeit?r+' '+teil:r};

FB.spracheStart=async()=>{
 taste=merke.get()>1;zeigen();window.claude?.appHoeren?.().then(x=>{app=x;zeigen()}).catch(()=>{});if(mikro)window.claude?.hoeren?.().then(h=>{ha=h;zeigen()}).catch(()=>{});const nimm=n=>Promise.resolve(window.claude?.use?.(n)).catch(()=>null);
 nimm('dictation').then(d=>{claude=d||null;zeigen()});
 const p=await nimm('permissions');try{if(p&&await p.state('speech')==='unavailable'){taste=true;zeigen()}}catch{}};
}

// Morgenbericht (Frieda Flitz): stellt aus den Daten der anderen einen Tagesbericht zusammen.
// Der Text wird hier gerechnet, ohne KI. Morgens schickt ihn Home Assistant als Mitteilung (bericht.py rechnet genauso).
// settings/morgenbericht {aus [Abschnitte, die fehlen sollen]}
{
const{$,esc,arr,iso,add,day,fmt}=FB;
const TEILE=[['wetter','Wetter'],['termine','Termine'],['essen','Essen'],['dosen','Brotdosen'],['todos','To-dos'],['kinder','Kinderaufgaben'],['post','Wichtige Post'],['apotheke','Ablaufende Medikamente'],['ausblick','Ausblick auf den nächsten Tag']];
const START=['Frieda Flitz hier, eure rasende Reporterin! Das gibt es heute zu melden:','Eilmeldung aus der Küche, Frieda Flitz ist schon unterwegs. Der Tag im Überblick:','Block gezückt, Schuhe zugebunden! Frieda Flitz mit den Nachrichten des Tages:','Hier berichtet Frieda Flitz, noch etwas außer Atem. Das steht an:','Frisch recherchiert von Frieda Flitz:'];
const SCHLUSS=['Ich flitze weiter. Eure Frieda','Mehr morgen früh an dieser Stelle. Eure Frieda','Und jetzt: Schuhe an und los! Eure Frieda'];
const cfg=()=>FB.get('settings','morgenbericht')||{};
const nr=k=>Math.round(Date.UTC(...k.split('-').map((x,i)=>i===1?x-1:+x))/864e5),plus=(k,n)=>iso(add(day(k),n));
/* Sternchen und Ähnliches würden als Formatierung gelesen */
const s=v=>String(v??'').replace(/[*_~`]/g,'').replace(/\s+/g,' ').trim();
const und=l=>l.length<2?l.join(''):l.slice(0,-1).join(', ')+' und '+l.at(-1);
const liste=(l,max=8)=>[...l.slice(0,max),...(l.length>max?['und '+(l.length-max)+' weitere']:[])].map(x=>'• '+x).join('\n');
const termine=k=>FB.kalender.tage(k,k)[k]||[];
const termin=e=>(e.time?e.time+(e.end?' bis '+e.end:'')+' Uhr: ':e.end?'bis '+e.end+' Uhr: ':'')+s(e.title)+(arr(e.who).length?' ('+und(e.who.map(s))+')':'')+(e.place?', '+s(e.place):'');
const essen=k=>{const p=FB.get('plan',k),r=p&&FB.get('recipes',p.recipeId);return p?{t:s(r?.title||p.text),m:Number(r?.minutes)||0}:null};

const BAU={
 wetter(k){const w=FB.get('settings','ausfluege_wetter')?.tage?.[k];return w&&w.t!=null?'🌤️ *Wetter:* bis '+Math.round(w.t)+' Grad'+(w.r!=null?', Regenrisiko '+Math.round(w.r)+' %':''):''},
 termine(k){const l=termine(k);return l.length?'📅 *Termine*\n'+liste(l.map(termin)):'📅 *Termine:* keine, freie Bahn!'},
 essen(k){const e=essen(k);return e?.t?'🍽️ *Auf dem Tisch:* '+e.t+(e.m?' (dauert etwa '+e.m+' Minuten)':''):'🍽️ *Auf dem Tisch:* noch nichts geplant'},
 dosen(k){const l=FB.col('lunch').filter(x=>x.date===k&&!x.packed&&['satt','frisch','extra'].some(f=>arr(x[f]).length)).map(x=>{const n=['satt','frisch','extra'].flatMap(f=>arr(x[f])).map(i=>s(FB.get('lunchitems',i)?.name)).filter(Boolean);return s(FB.get('kids',x.kid)?.name||'Kind')+': '+n.join(', ')});return l.length?'🥪 *Brotdosen packen*\n'+liste(l):''},
 todos(k){const t=FB.today(),l=FB.col('todos').filter(x=>!x.done&&x.due&&(x.due===k||(k===t&&x.due<k))).sort((a,b)=>(a.due+(a.time||'')).localeCompare(b.due+(b.time||'')));return l.length?'✅ *To-dos*\n'+liste(l.map(x=>s(x.title)+(x.time?', '+x.time+' Uhr':'')+(x.who?' ('+s(x.who)+')':'')+(x.due<k?', überfällig':''))):''},
 kinder(k){const w=day(k).getDay(),l=FB.col('chores').filter(c=>c.once?c.date===k:arr(c.days).includes(w)).sort((a,b)=>(a.at||0)-(b.at||0)).map(c=>s(c.title)+(c.kid?' ('+s(FB.get('kids',c.kid)?.name||'Kind')+')':'')),r=FB.col('redemptions').filter(x=>x.status!=='eingeloest').map(x=>s(x.title)+' für '+s(FB.get('kids',x.kid)?.name||'Kind'));return[l.length?'⭐ *Sterne gibt es für:* '+l.join(', '):'',r.length?'🎁 *Noch einzulösen:* '+r.join(', '):''].filter(Boolean).join('\n')},
 post(){const n=FB.col('mails').filter(x=>!x.ok&&x.prio==='wichtig').length;return n?'📬 *Post:* '+(n===1?'eine wichtige Nachricht wartet':n+' wichtige Nachrichten warten')+' im Familien Brain':''},
 apotheke(k){const l=FB.col('meds').filter(m=>arr(m.packs).some(p=>p.n>0&&p.exp&&p.exp>=k&&p.exp<=plus(k,7))).map(m=>s(m.name));return l.length?'💊 *Läuft bald ab:* '+l.join(', '):''},
 ausblick(k){const m=plus(k,1),e=termine(m)[0];return e?'🔭 *Tags darauf:* '+termin(e):''}
};
const text=k=>{const aus=arr(cfg().aus),n=nr(k);return['📰 *Guten Morgen! '+fmt(day(k),{weekday:'long',day:'numeric',month:'long'})+'*',START[n%START.length],...TEILE.filter(([t])=>!aus.includes(t)).map(([t])=>{try{return BAU[t](k)}catch(e){console.error('Morgenbericht',t,e);return''}}).filter(Boolean),SCHLUSS[n%SCHLUSS.length]].join('\n\n')};

/* Von Hand geändert: der eigene Text bleibt stehen, bis Tag oder Auswahl wechselt */
let morgen=false,eigen=false;
const tag=()=>morgen?plus(FB.today(),1):FB.today();
function draw(){
 const k=tag(),t=$('mb-text');if(!eigen){const x=text(k);if(t.value!==x)t.value=x}
 t.style.height='auto';t.style.height=t.scrollHeight+4+'px';
 for(const[i,v]of[['mb-heute',!morgen],['mb-morgen',morgen]])$(i).setAttribute('aria-pressed',v);
 $('mb-neu').hidden=!eigen;
 const aus=arr(cfg().aus);TEILE.forEach(([i])=>{const c=$('mb-t-'+i);if(document.activeElement!==c)c.checked=!aus.includes(i)});
}
Object.assign(FB.act,{
 mb_tag:b=>{morgen=b.id==='mb-morgen';eigen=false;draw()},
 mb_neu:()=>{eigen=false;draw()},
 mb_kopieren:async()=>{try{await navigator.clipboard.writeText($('mb-text').value);FB.toast('Bericht kopiert.')}catch{$('mb-text').select();FB.toast('Kopieren ging nicht. Der Text ist markiert, kopiere ihn von Hand.')}}
});
FB.change.mb_teil=async()=>{const{id,...c}=cfg(),aus=TEILE.map(x=>x[0]).filter(i=>!$('mb-t-'+i).checked);eigen=false;await FB.put('settings/morgenbericht',{...c,aus});draw()};
FB.module({id:'reporterin',name:'Morgenbericht',person:'Frieda Flitz',short:'Frieda',role:'Rasende Reporterin',color:'#a3195b',tint:'#ffc2d6',active:true,
 cols:['plan','recipes','lunch','lunchitems','todos','chores','kids','redemptions','mails','meds'],
 views:[{hash:'morgenbericht',title:'Morgenbericht',lead:'Was heute anliegt. Morgens kommt er als Mitteilung aufs Handy.',
  html:`<div class="cols"><div><div class="row"><button id="mb-heute" data-act="mb_tag">Heute</button><button id="mb-morgen" data-act="mb_tag">Morgen</button></div>
<label class="mb-l" for="mb-text">Dein Bericht, du kannst ihn noch ändern</label><textarea id="mb-text" class="mb-text" spellcheck="false"></textarea>
<div class="row gap"><button data-act="mb_kopieren">Kopieren</button><button id="mb-neu" data-act="mb_neu" hidden>Änderungen verwerfen</button></div></div>
<div><h2>Das steht drin</h2><div class="mb-teile gap">${TEILE.map(([i,n])=>`<label><input type="checkbox" id="mb-t-${i}" data-act="mb_teil" checked>${n}</label>`).join('')}</div><p class="soft gap">Leere Abschnitte lässt Frieda weg.</p></div></div>`,draw}],
 init(){$('mb-text').addEventListener('input',()=>{eigen=true;$('mb-neu').hidden=false})},
 status:()=>({text:'Meldet sich jeden Morgen'}),
 context:()=>'MORGENBERICHT: Frieda stellt ihn unter „Morgenbericht“ zusammen. Morgens kommt er von selbst als Mitteilung aufs Handy. Du kannst ihn nicht verschicken.'
});
FB.morgenbericht=text;
}

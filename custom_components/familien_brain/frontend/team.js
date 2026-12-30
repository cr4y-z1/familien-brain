// Chief of Staff, Teamübersicht und die Mitarbeiter, die noch nicht eingebaut sind.
// Ein neuer Mitarbeiter bekommt eine eigene Datei; sein Platzhalter hier wird dann gelöscht.
{
const{$,esc}=FB;
const desk=m=>`<div class="cols"><div><h2>Aufgaben an diesem Platz</h2><ul class="lines gap">${m.will.map(x=>`<li>${esc(x)}</li>`).join('')}</ul></div>
<div class="tint"><h2>Schon etwas mitgeben</h2><p class="soft gap">${esc(m.need)}</p><div class="gap"><label for="note-${m.id}">Notiz</label><textarea id="note-${m.id}" placeholder="${esc(m.ph)}"></textarea></div><button class="go gap" data-act="note" data-m="${m.id}">Notieren</button><div id="req-${m.id}" class="gap"></div></div></div>`;
const sleeper=m=>FB.module({...m,active:false,views:[{hash:m.id,title:m.name,lead:m.lead,html:desk(m),draw:()=>{const l=FB.requests(m.id);FB.html('req-'+m.id,l.length?FB.reqList(l):'')}}]});
FB.sleeper=sleeper;

FB.module({id:'chief',name:'Chief of Staff',person:'Karl Kapitän',short:'Karl',role:'Leitet das Team und beantwortet Alltagsfragen',color:'#20245a',tint:'#c9ccff',active:true,
 ideas:()=>[{text:'Was läuft heute Abend im Fernsehen?'}],
 suggest:()=>{const l=FB.wartend();return l.length?[{text:l.length===1?'Ein Auftrag für '+FB.person(FB.mod(l[0].to))+' wartet: '+String(l[0].text||'').slice(0,90):l.length+' Aufträge warten noch auf euer Team.',act:'rufen',label:'Jetzt rufen'}]:[]},
 status:()=>{const n=FB.requests().length;return{text:n?n+(n===1?' offener Auftrag':' offene Aufträge'):'Alles verteilt'}},
 views:[{hash:'team',title:'Dein Team',lead:()=>{const a=FB.mods.filter(m=>m.active).length;return a+' von '+FB.mods.length+' arbeiten schon. Karl Kapitän nimmt alles an und verteilt es.'},
  html:'<div class="cols"><div><ul class="crewlist" id="crewlist"></ul></div><div><h2>Offene Aufträge</h2><div id="allreq"></div></div></div>',
  draw:()=>{FB.html('crewlist',FB.mods.map(m=>{const s=m.active?m.status?.():null;return`<li>${FB.ava(m.id)}<span><h3>${esc(FB.person(m))}</h3><span class="soft">${esc(m.name)}: ${esc(m.role)}.<br>${esc(m.active?s?.text||'Arbeitet':'Schläft noch')}</span></span><button data-act="go" data-to="${m.id==='chief'?'heute':m.views[0].hash}">Öffnen</button></li>`}).join(''));FB.html('allreq',FB.reqList(FB.requests()))}}]});
}

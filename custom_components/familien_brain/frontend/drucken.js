// Einkaufszettel drucken: baut eine kompakte PDF-Seite (A4, drei Spalten) und reicht sie an das Gerät weiter.
// window.print ist im Rahmen der App gesperrt, deshalb der Weg über die Capability downloads.
{
const $=i=>document.getElementById(i);
/* Zeichenbreiten von Helvetica und Helvetica-Bold, Codes 32 bis 255 (WinAnsi), Tausendstel der Schriftgröße */
const BREIT={n:'278 278 355 556 556 889 667 191 333 333 389 584 278 333 278 278 556 556 556 556 556 556 556 556 556 556 278 278 584 584 584 556 1015 667 667 722 722 667 611 778 722 278 500 667 556 833 722 778 667 778 722 667 611 722 667 944 667 667 611 278 278 278 469 556 333 556 556 500 556 556 278 556 556 222 222 500 222 833 556 556 556 556 333 500 278 556 500 722 500 500 500 334 260 334 584 350 556 350 222 556 333 1000 556 556 333 1000 667 333 1000 350 611 350 350 222 222 333 333 350 556 1000 333 1000 500 333 944 350 500 667 278 333 556 556 556 556 260 556 333 737 370 556 584 333 737 333 400 584 333 333 333 556 537 278 333 333 365 556 834 834 834 611 667 667 667 667 667 667 1000 722 667 667 667 667 278 278 278 278 722 722 778 778 778 778 778 584 778 722 722 722 722 667 667 611 556 556 556 556 556 556 889 500 556 556 556 556 278 278 278 278 556 556 556 556 556 556 556 584 611 556 556 556 556 500 556 500',b:'278 333 474 556 556 889 722 238 333 333 389 584 278 333 278 278 556 556 556 556 556 556 556 556 556 556 333 333 584 584 584 611 975 722 722 722 722 667 611 778 722 278 556 722 611 833 722 778 667 778 722 667 611 722 667 944 667 667 611 333 278 333 584 556 333 556 611 556 611 556 333 611 611 278 278 556 278 889 611 611 611 611 389 556 333 611 556 778 556 556 500 389 280 389 584 350 556 350 278 556 500 1000 556 556 333 1000 667 333 1000 350 611 350 350 278 278 500 500 350 556 1000 333 1000 556 333 944 350 500 667 278 333 556 556 556 556 280 556 333 737 370 556 584 333 737 333 400 584 333 333 333 611 556 278 333 333 365 556 834 834 834 611 722 722 722 722 722 722 1000 722 667 667 667 667 278 278 278 278 722 722 778 778 778 778 778 584 778 722 722 722 722 667 667 611 556 556 556 556 556 556 889 556 556 556 556 556 278 278 278 278 611 611 611 611 611 611 611 584 611 611 611 611 611 556 611 556'};
for(const k in BREIT)BREIT[k]=BREIT[k].split(' ').map(Number);
const WIN={'€':128,'‚':130,'„':132,'…':133,'‘':145,'’':146,'“':147,'”':148,'•':149,'–':150,'—':151,'Š':138,'š':154,'Ž':142,'ž':158,'Œ':140,'œ':156};
const codes=s=>{const r=[];for(const c of String(s).normalize('NFC').replace(/\s+/g,' ').trim()){const n=c.codePointAt(0);if(n>=32&&n<127||n>=160&&n<256)r.push(n);else if(WIN[c])r.push(WIN[c]);else for(const d of c.normalize('NFD')){const m=d.codePointAt(0);if(m>=32&&m<127)r.push(m)}}return r};
const breite=(s,f,g)=>codes(s).reduce((a,c)=>a+BREIT[f][c-32],0)*g/1000;
const hex=s=>'<'+codes(s).map(c=>c.toString(16).padStart(2,'0')).join('')+'>';
const umbruch=(s,f,g,w)=>{const z=[];let a='';for(let t of String(s).trim().split(/\s+/)){
 while(breite(t,f,g)>w){let n=t.length-1;while(n>1&&breite(t.slice(0,n)+'-',f,g)>w)n--;if(a){z.push(a);a=''}z.push(t.slice(0,n)+'-');t=t.slice(n)}
 const x=a?a+' '+t:t;if(breite(x,f,g)<=w)a=x;else{z.push(a);a=t}}if(a)z.push(a);return z.length?z:['']};

const B=595,H=842,RAND=36,SP=3,LUECKE=18,CW=(B-2*RAND-(SP-1)*LUECKE)/SP,G=10.5,Z=13,OBEN=H-RAND-30;
/* bereiche: [{titel, artikel:[{name,qty}]}] */
const pdf=(titel,neben,bereiche)=>{
 const zeilen=[];
 for(const s of bereiche){zeilen.push({kopf:s.titel,h:21});for(const i of s.artikel){let q=String(i.qty||'').trim(),qw=q?breite(q,'b',G):0,extra=[];
  if(qw>CW*.42||q&&i.name.split(/\s+/).some(t=>breite(t,'n',G)>CW-21-qw)){extra=umbruch(q,'b',G,CW-15);q='';qw=0}
  const n=umbruch(i.name,'n',G,CW-15-(qw?qw+6:0));zeilen.push({n,q,qw,extra,h:Z*(n.length+extra.length)+3})}}
 /* Verteilt auf Spalten der Höhe max; eine Überschrift steht nie allein am Spaltenende */
 const teile=(l,max)=>{const s=[[]];let y=0;l.forEach((z,i)=>{const f=z.kopf&&l[i+1]?l[i+1].h:0,h=y===0&&z.kopf?15:z.h;if(y&&y+h+f>max){s.push([]);y=0}s.at(-1).push(z);y+=y===0&&z.kopf?15:z.h});return s};
 const voll=OBEN-RAND,alle=teile(zeilen,voll),seiten=[];
 for(let i=0;i<alle.length;i+=SP){let sp=alle.slice(i,i+SP);if(i+SP>=alle.length){const l=sp.flat();for(let h=40;h<=voll;h+=4){const t=teile(l,h);if(t.length<=SP){sp=t;break}}}seiten.push(sp)}
 const f=n=>n.toFixed(2),inhalt=seiten.map((sp,nr)=>{const o=[],txt=(s,x,y,g,b)=>o.push(`BT /${b?'B':'N'} ${g} Tf ${f(x)} ${f(y)} Td ${hex(s)} Tj ET`);
  txt(titel,RAND,H-RAND-13,16,1);const r=neben+(seiten.length>1?`, Seite ${nr+1} von ${seiten.length}`:'');txt(r,B-RAND-breite(r,'n',10),H-RAND-13,10);
  o.push(`0.8 w ${RAND} ${H-RAND-20} m ${B-RAND} ${H-RAND-20} l S`);
  sp.forEach((l,k)=>{const x=RAND+k*(CW+LUECKE);let y=OBEN;l.forEach((z,j)=>{
   if(z.kopf){const h=j?z.h:15;txt(z.kopf,x,y-h+5,9.5,1);o.push(`0.4 w ${f(x)} ${f(y-h+1.5)} m ${f(x+CW)} ${f(y-h+1.5)} l S`);y-=h;return}
   o.push(`0.7 w ${f(x+.5)} ${f(y-11.2)} 8 8 re S`);z.n.forEach((t,i)=>txt(t,x+15,y-10.5-i*Z,G));z.extra.forEach((t,i)=>txt(t,x+15,y-10.5-(z.n.length+i)*Z,G,1));
   if(z.q)txt(z.q,x+CW-z.qw,y-10.5,G,1);y-=z.h})});return o.join('\n')});
 /* Datei zusammensetzen, alles ASCII, daher Länge gleich Bytes */
 const n=inhalt.length,obj=['<</Type/Catalog/Pages 2 0 R>>',`<</Type/Pages/Count ${n}/Kids[${inhalt.map((_,i)=>5+2*i+' 0 R').join(' ')}]>>`,...['Helvetica','Helvetica-Bold'].map(s=>`<</Type/Font/Subtype/Type1/BaseFont/${s}/Encoding/WinAnsiEncoding>>`)];
 inhalt.forEach((s,i)=>obj.push(`<</Type/Page/Parent 2 0 R/MediaBox[0 0 ${B} ${H}]/Resources<</Font<</N 3 0 R/B 4 0 R>>>>/Contents ${6+2*i} 0 R>>`,`<</Length ${s.length}>>\nstream\n${s}\nendstream`));
 let d='%PDF-1.4\n';const ab=obj.map((s,i)=>{const p=d.length;d+=`${i+1} 0 obj\n${s}\nendobj\n`;return p}),x=d.length;
 return d+`xref\n0 ${obj.length+1}\n0000000000 65535 f \n${ab.map(p=>String(p).padStart(10,'0')+' 00000 n \n').join('')}trailer\n<</Size ${obj.length+1}/Root 1 0 R>>\nstartxref\n${x}\n%%EOF\n`};

let laden=null;
const FEHLER={declined:'',rate_limited:'Es ist schon ein Zettel in Arbeit. Versuch es gleich noch einmal.',host_unavailable:'Diese App kann keine Dateien weitergeben. Öffne das Familien Brain dafür am Mac oder auf dem iPhone.'};
FB.act.zettel_druck=async()=>{
 const {bereiche,montag,sonntag}=FB.druckzettel();
 if(!bereiche.length)return FB.toast('Auf diesem Zettel ist nichts offen.');
 const tag=(d,o)=>d.toLocaleDateString('de-DE',o),neben=tag(montag,{day:'numeric',month:'numeric'})+' bis '+tag(sonntag,{day:'numeric',month:'numeric',year:'numeric'});
 const p=n=>String(n).padStart(2,'0'),name=`Einkaufszettel ${montag.getFullYear()}-${p(montag.getMonth()+1)}-${p(montag.getDate())}.pdf`;
 try{await laden.save({filename:name,data:pdf('Einkaufszettel',neben,bereiche)});FB.toast(/iPhone|iPad/.test(navigator.userAgent)||navigator.maxTouchPoints>1&&/Mac/.test(navigator.userAgent)?'Der Zettel ist bereit.':'Zettel gespeichert. Öffne die Datei und drucke sie.')}
 catch(e){console.warn('Zettel drucken',e?.code);const t=FEHLER[e?.code]??'Der Zettel ließ sich hier nicht ausgeben. Versuch es am Mac oder auf dem iPhone.';if(t)FB.toast(t)}};
(async()=>{laden=await window.claude?.use?.('downloads').catch(()=>null)??null;if(document.readyState==='loading')await new Promise(r=>addEventListener('DOMContentLoaded',r));const b=$('s-druck');if(b)b.hidden=!laden})();
}

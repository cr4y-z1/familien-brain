// Verbindet die App mit Home Assistant. Die App kennt nur window.claude.use(name); hier steckt dahinter die angemeldete Verbindung der Home-Assistant-Seite,
// in deren Seitenleiste die App läuft (../panel/panel.js legt window.familienBrainHost an).
//   db         Dokumente lesen, beobachten, schreiben (familien_brain/subscribe, set, update, delete, add)
//   sample     Anfrage an die eingerichtete KI (familien_brain/ki); Werkzeuge laufen hier in der Seite
//   assets     Fotos hochladen; blob(id) liefert ihre Adresse
//   comments   ruft eine Aufgabe in Home Assistant (familien_brain/aufgabe), erkannt am Text
//   downloads  Datei teilen oder speichern
{
let wirt=null;try{wirt=window.parent!==window?window.parent.familienBrainHost:null}catch{}
if(!wirt?.hass&&!window.claude){location.replace('/familien-brain')}
if(wirt?.hass){
const P='familien_brain/',info=wirt.info||{},V=()=>wirt.hass.connection;
const fehler=e=>Object.assign(new Error(String(e?.message||'Verbindung zu Home Assistant unterbrochen')),{code:typeof e?.code==='string'?e.code:'verbindung'});
const warte=t=>new Promise(r=>setTimeout(r,t));
/* Beim Neustart nimmt Home Assistant schon Verbindungen an, bevor diese Integration geladen ist */
const startet=e=>e?.code==='unknown_command'||e?.code==='nicht_bereit';
const ruf=async(typ,x={})=>{for(let n=0;;n++)try{return await V().sendMessagePromise({type:P+typ,...x})}catch(e){if(!startet(e)||n>11)throw fehler(e);await warte(1500)}};

/* Daten: zuerst kommt der ganze Bestand, danach nur Änderungen. Nach einem Verbindungsabbruch meldet sich das Abo neu an */
const schnapp=m=>({docs:[...m.keys()].sort().map(id=>({id,data:()=>m.get(id)})),metadata:{fromCache:false}});
const sammlung=n=>({
 limit(){return this},
 onSnapshot(cb,err){let m=new Map(),ab=null,aus=false,lauf=0;const v=V();
  const an=async()=>{const nr=++lauf;ab=null;for(let k=0;!aus&&nr===lauf;k++)try{
    const f=await v.subscribeMessage(e=>{if(aus||nr!==lauf)return;if(e.alle)m=new Map(Object.entries(e.alle));for(const[id,d]of Object.entries(e.neu||{}))m.set(id,d);for(const id of e.weg||[])m.delete(id);cb(schnapp(m))},{type:P+'subscribe',sammlung:n},{resubscribe:false});
    if(aus||nr!==lauf)f().catch?.(()=>{});else ab=f;return}
   catch(e){if(!startet(e)){if(nr===lauf&&v.connected)err?.(fehler(e));return}await warte(Math.min(1000+k*500,5000))}};
  v.addEventListener('ready',an);an();
  return()=>{aus=true;v.removeEventListener('ready',an);ab?.().catch?.(()=>{})}},
 add:d=>ruf('add',{sammlung:n,daten:d})});
const db={collection:sammlung,doc:p=>{const[c,...r]=String(p).split('/'),id=r.join('/');return{set:d=>ruf('set',{sammlung:c,kennung:id,daten:d}),update:d=>ruf('update',{sammlung:c,kennung:id,daten:d}),delete:()=>ruf('delete',{sammlung:c,kennung:id})}}};

/* Bilder für die KI verkleinern: spart Guthaben, und jedes lesbare Format wird zu JPEG */
async function klein(b,max=2000){
 let i;try{i=await createImageBitmap(b,{imageOrientation:'from-image'})}catch{throw{code:'image_rejected'}}
 const k=Math.min(1,max/Math.max(i.width,i.height));if(k===1&&b.type==='image/jpeg'&&b.size<3e6){i.close();return b}
 const c=document.createElement('canvas');c.width=Math.max(1,Math.round(i.width*k));c.height=Math.max(1,Math.round(i.height*k));const g=c.getContext('2d');g.fillStyle='#fff';g.fillRect(0,0,c.width,c.height);g.drawImage(i,0,0,c.width,c.height);i.close();
 return new Promise((ok,nein)=>c.toBlob(x=>x?ok(x):nein({code:'image_rejected'}),'image/jpeg',.86))}
async function sende(pfad,b){const r=await wirt.hass.fetchWithAuth('/api/familien_brain/'+pfad,{method:'POST',body:b,headers:{'Content-Type':b.type||'application/octet-stream'}});if(!r.ok)throw{code:r.status===413?'zu_gross':r.status===507?'quota_exceeded':'image_rejected'};return r.json()}

const json=t=>{const s=String(t).replace(/^\s*```(?:json)?|```\s*$/g,'').trim();for(const[a,z]of[['{','}'],['[',']']]){const i=s.indexOf(a),j=s.lastIndexOf(z);if(i>=0&&j>i)try{return JSON.parse(s.slice(i,j+1))}catch{}}throw{code:'invalid_json'}};
async function sample(ein,o={}){
 const nachrichten=(typeof ein==='string'?[{role:'user',content:ein}]:ein).map(m=>({role:m.role,content:String(m.content)})),werk=new Map((o.tools||[]).map(t=>[t.name,t])),bilder=[];
 if(o.signal?.aborted)throw{code:'cancelled'};
 for(const b of[...(o.images||[])].slice(0,20))bilder.push((await sende('ki_bild',await klein(b))).id);
 const lauf=crypto.randomUUID?.()||String(Math.random()).slice(2)+Date.now(),v=V();
 return new Promise((ok,nein)=>{
  let ab=null,fertig=false,text='';
  const ende=(f,x)=>{if(fertig)return;fertig=true;v.removeEventListener('disconnected',weg);o.signal?.removeEventListener('abort',stopp);ab?.().catch?.(()=>{});f(x)};
  const weg=()=>ende(nein,{code:'verbindung'}),stopp=()=>ende(nein,{code:'cancelled'});
  v.addEventListener('disconnected',weg);o.signal?.addEventListener('abort',stopp);
  v.subscribeMessage(async e=>{
   if(fertig)return;
   if(e.art==='text'){text=e.neu?e.delta:text+e.delta;o.onText?.({text,delta:e.delta})}
   else if(e.art==='werkzeug'){let r,f=false;try{const t=werk.get(e.name);if(!t)throw new Error('Werkzeug unbekannt');r=await t.execute(e.eingabe||{})}catch(x){f=true;r=String(x?.message||x)}
    if(!fertig)ruf('ki_werkzeug',{lauf,ruf:e.ruf,ergebnis:typeof r==='string'?r:JSON.stringify(r??''),fehler:f}).catch(x=>ende(nein,x))}
   else if(e.art==='fertig')ende(ok,{text:e.text,truncated:!!e.gekuerzt,sources:e.quellen||[]});
   else if(e.art==='fehler')ende(nein,Object.assign(new Error(e.text||e.code),{code:e.code}))
  },{type:P+'ki',lauf,nachrichten,werkzeuge:[...werk.values()].map(t=>({name:t.name,description:t.description,schema:t.inputSchema})),bilder,netz:!!o.webSearch},{resubscribe:false})
  .then(f=>{ab=f;if(fertig)f().catch?.(()=>{})},e=>ende(nein,fehler(e)))})}
sample.json=async(e,o)=>json((await sample(e,o)).text);
sample.limits=async()=>({images:{maxCount:20},tools:{maxCount:64},webSearch:true});

/* Aufträge erkennt die App am Text */
const AUFGABEN=[['Apple-Abgleich','kalender'],['Rezept-Import','rezepte'],['Team-Auftrag','auftraege']];
const aufgabe=(name,warten=true)=>ruf('aufgabe',{name,warten});
const comments={anchorFor:async()=>null,canSendToClaude:async()=>true,sendToClaude:async({text})=>{const a=AUFGABEN.find(x=>text.startsWith(x[0]));if(!a)throw{code:'forbidden'};await aufgabe(a[1],false);return{threadId:a[1]}}};
const assets={upload:async b=>sende('bild',b)};
const downloads={async save({filename,data}){const f=new File([data],filename,{type:/\.pdf$/i.test(filename)?'application/pdf':data?.type||'application/octet-stream'});
 if(matchMedia('(pointer:coarse)').matches&&navigator.canShare?.({files:[f]}))try{return await navigator.share({files:[f]})}catch(e){if(e?.name==='AbortError')throw{code:'declined'}}
 const u=URL.createObjectURL(f),a=document.createElement('a');a.href=u;a.download=filename;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),60000)}};
/* Spracherkennung aus einem Sprachassistenten von Home Assistant, nur der Schritt Sprache zu Text. null, wenn keiner Deutsch versteht.
   Speech-to-Phrase kennt nur feste Sätze und taugt nicht zum Diktieren */
const assistenten=async()=>{const r=await V().sendMessagePromise({type:'assist_pipeline/pipeline/list'}),alle=(r.pipelines||[]).filter(p=>p.stt_engine&&!/phrase/i.test(p.stt_engine)&&/^de/i.test(p.stt_language||p.language||''));
 return{alle,p:alle.find(p=>p.id===r.preferred_pipeline)||alle[0]}};
const hoeren=async()=>{
 const{p}=await assistenten();
 return p?{start:(rate,{text,fehler:schief})=>new Promise((ok,nein)=>{
  const v=V(),s=v.socket;let nr=null,ab=null,fertig=false;
  const schluss=(f,x)=>{if(fertig)return;fertig=true;v.removeEventListener('disconnected',weg);f?.(x)},weg=()=>{schluss(schief,'verbindung');nein({code:'verbindung'})};
  /* Das erste Byte sagt Home Assistant, zu welcher Aufnahme der Ton gehört; ein leeres Paket beendet sie */
  const paket=t=>{if(fertig||nr===null||s.readyState!==1)return;const b=new Uint8Array(1+(t?.byteLength||0));b[0]=nr;if(t)b.set(new Uint8Array(t),1);s.send(b)};
  v.addEventListener('disconnected',weg);
  v.subscribeMessage(e=>{
   if(e.type==='run-start'){nr=e.data.runner_data.stt_binary_handler_id;ok({sende:paket,ende:()=>paket(),ab:()=>{schluss();ab?.().catch?.(()=>{})}})}
   else if(e.type==='stt-end')schluss(text,String(e.data.stt_output?.text||'').trim());
   else if(e.type==='error'){schluss(schief,e.data.code);nein({code:e.data.code})}
  },{type:'assist_pipeline/run',start_stage:'stt',end_stage:'stt',pipeline:p.id,input:{sample_rate:Math.round(rate),no_vad:true},timeout:90},{resubscribe:false}).then(f=>{ab=f;if(fertig)f().catch?.(()=>{})},e=>{schluss();nein(e)})})}:null};
/* Spracheingabe der Home-Assistant-App (iPhone, iPad, Android). Sie darf das Mikrofon auch dann benutzen, wenn die Seite über http läuft.
   Dafür braucht es in Home Assistant einen Assistenten, der das Gesagte hierher gibt (../diktat.py). Anlegen darf ihn nur ein Administrator; er hat keine Stimme, damit niemand die Bestätigung vorliest */
const appHoeren=async()=>{
 const e=wirt.hass.auth?.external,agent=info.diktat;if(!e?.config?.hasAssist||!agent)return null;
 const{alle,p}=await assistenten();let eigen=alle.find(x=>x.conversation_engine===agent);
 if(!eigen&&p&&wirt.hass.user?.is_admin)eigen=await V().sendMessagePromise({type:'assist_pipeline/pipeline/create',name:'Familien Brain Diktat',language:'de',conversation_engine:agent,conversation_language:'de',stt_engine:p.stt_engine,stt_language:p.stt_language||p.language,tts_engine:null,tts_language:null,tts_voice:null,wake_word_entity:null,wake_word_id:null});
 if(!eigen)return null;let ab=null;
 return{start:async text=>{
  ab?.().catch?.(()=>{});ab=null;let nr=-1;const kennung=Math.random().toString(36).slice(2)+Date.now();
  /* Nach einem Verbindungsabbruch meldet sich das Abo neu an und bekommt Verpasstes noch einmal */
  ab=await V().subscribeMessage(x=>{if(x.nr>nr){nr=x.nr;text(x.text)}},{type:P+'diktat',kennung});
  e.fireMessage({type:'assist/show',payload:{pipeline_id:eigen.id,start_listening:true}})}}};
const teile={db,assets,comments,downloads,sample:info.ki?sample:null};
window.claude={info,hoeren,appHoeren,use:async n=>teile[n]??null,aufgabe,termin:x=>ruf('termin',x),menue:()=>wirt.menue(),start:()=>wirt.start(),blob:id=>'/api/familien_brain/bild/'+encodeURIComponent(id)+'?t='+encodeURIComponent(wirt.info?.schluessel||'')};
}
}

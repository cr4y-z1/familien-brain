/* Läuft im Tonstrang des Browsers: macht aus dem Mikrofon Pakete von etwa einer Zehntelsekunde, 16 Bit, dazu die Lautstärke */
registerProcessor('aufnahme',class extends AudioWorkletProcessor{
 constructor(){super();this.t=new Int16Array(Math.ceil(sampleRate/10));this.n=0;this.q=0}
 process([e]){const k=e[0];if(k)for(const x of k){const s=Math.max(-1,Math.min(1,x));this.q+=s*s;this.t[this.n++]=s*32767;
  if(this.n===this.t.length){const ton=this.t.buffer;this.port.postMessage({ton,laut:Math.sqrt(this.q/this.n)},[ton]);this.t=new Int16Array(Math.ceil(sampleRate/10));this.n=0;this.q=0}}
  return true}});

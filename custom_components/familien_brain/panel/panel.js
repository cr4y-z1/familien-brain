// Seite in der Seitenleiste von Home Assistant: lädt die App in einen Rahmen derselben Adresse und reicht ihr die angemeldete Verbindung.
class FamilienBrainPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" }).innerHTML = `<style>:host{display:block;height:calc(100vh - var(--safe-area-inset-top,0px) - var(--safe-area-inset-bottom,0px));height:calc(100dvh - var(--safe-area-inset-top,0px) - var(--safe-area-inset-bottom,0px))}iframe{border:0;width:100%;height:100%;display:block}p{font:16px/1.5 system-ui,sans-serif;padding:24px;color:var(--primary-text-color)}</style><p hidden></p>`;
  }
  set hass(h) { this._hass = h; this._start(); }
  get hass() { return this._hass; }
  set panel(p) { this._panel = p; this._start(); }
  set narrow(n) { this._narrow = n; }
  set route(r) { this._route = r; }
  connectedCallback() { this._start(); }
  disconnectedCallback() {
    this.shadowRoot.querySelector("iframe")?.remove();
    this._gestartet = false;
    this._ready && this._hass?.connection.removeEventListener("ready", this._ready);
    this._ready = null;
  }
  async _start() {
    if (this._gestartet || !this._hass || !this._panel || !this.isConnected) return;
    this._gestartet = true;
    const panel = this, sag = this.shadowRoot.querySelector("p");
    // Beim Neustart nimmt Home Assistant schon Verbindungen an, bevor die Integration geladen ist
    const hole = async () => {
      for (let n = 0; ; n++) {
        try {
          return await panel._hass.connection.sendMessagePromise({ type: "familien_brain/info" });
        } catch (e) {
          // Öffnet man die Seite aus einer Mitteilung, wacht die App oft erst auf und die Verbindung bricht noch einmal ab (Codes sind dann Zahlen)
          if ((typeof e?.code === "string" && !["unknown_command", "nicht_bereit"].includes(e.code)) || n > 40 || !panel.isConnected) throw e;
          await new Promise((r) => setTimeout(r, 1500));
        }
      }
    };
    try {
      const wirt = {
        get hass() { return panel._hass; },
        info: await hole(),
        menue: () => panel.dispatchEvent(new CustomEvent("hass-toggle-menu", { bubbles: true, composed: true })),
        start: () => { history.pushState(null, "", "/"); window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } })); },
      };
      if (!panel.isConnected) { panel._gestartet = false; return; }
      sag.hidden = true;
      window.familienBrainHost = wirt;
      // Nach einem Neustart von Home Assistant gilt ein neuer Schlüssel für die Fotos
      this._ready = () => hole().then((i) => { wirt.info = i; }).catch(() => {});
      this._hass.connection.addEventListener("ready", this._ready);
      const f = document.createElement("iframe");
      f.title = "Familien Brain";
      f.allow = "camera; microphone; clipboard-write; web-share";
      f.src = this._panel.config.app + location.hash;
      this.shadowRoot.append(f);
    } catch (e) {
      this._gestartet = false;
      sag.hidden = false;
      sag.textContent = "Das Familien Brain ist gerade nicht erreichbar. Lade die Seite neu oder sieh in den Einstellungen unter Geräte und Dienste nach.";
      console.error("Familien Brain", e);
    }
  }
}
if (!customElements.get("familien-brain-panel")) customElements.define("familien-brain-panel", FamilienBrainPanel);

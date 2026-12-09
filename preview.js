/* Standalone read-only edition. Only synthetic information can be unlocked. */
(() => {
  "use strict";
  const base = new URL(".", document.currentScript.src);
  const remoteFetch = window.fetch.bind(window);
  const sessionName = "saul-pages-preview-v1";
  const encoder = new TextEncoder();
  const toBytes = value => Uint8Array.from(atob(value), char => char.charCodeAt(0));
  const toBase64 = bytes => btoa(String.fromCharCode(...new Uint8Array(bytes)));
  const json = (data, status = 200) => new Response(JSON.stringify(data), {
    status, headers: { "Content-Type":"application/json; charset=UTF-8", "Cache-Control":"no-store" }
  });
  const missingAccess = () => json({ detail: "Introduce las credenciales de la visita." }, 401);
  const readOnly = () => json({ detail: "Esta vista compartida permite consultar los ejemplos guardados. La edición y las nuevas consultas con IA están disponibles en la aplicación con servidor." }, 405);
  const health = {status:"ok",mode:"shared-demo",database:{connected:true,engine:"Vista de lectura",port:null},
    generation_enabled:false,legal_corpus_ready:true,ai:{configured:false,available:false,verified:false,provider:"",model:"",
      detail:"Vista de lectura con datos ficticios. Las consultas nuevas requieren el servidor."}};
  let current, encrypted;
  const urls = new Map();
  const readEnvelope = () => encrypted ??= remoteFetch(new URL("visita.bin.json", base), {cache:"no-store"}).then(r => { if(!r.ok) throw Error("Snapshot unavailable"); return r.json(); })
    .catch(error => {encrypted = undefined; throw error;});
  async function unlock(key, envelope) {
    const aes = await crypto.subtle.importKey("raw",key,"AES-GCM",false,["decrypt"]);
    const plain = await crypto.subtle.decrypt({name:"AES-GCM",iv:toBytes(envelope.iv)},aes,toBytes(envelope.ciphertext));
    current = JSON.parse(new TextDecoder().decode(plain));
  }
  async function restore() {
    try {
      const saved = JSON.parse(sessionStorage.getItem(sessionName) || "null");
      if (saved && Date.now() < saved.until) await unlock(toBytes(saved.key),await readEnvelope());
    } catch { sessionStorage.removeItem(sessionName); }
  }
  const startup = restore();
  const sessionData = () => ({ user:current.user, csrf:"local-preview" });
  function fileBlob(data) { return new Blob([toBytes(data.data)],{type:data.type}); }
  function docUrl(path) {
    if (!current || !current.blobs[path]) return null;
    if (!urls.has(path)) urls.set(path,URL.createObjectURL(fileBlob(current.blobs[path])));
    return urls.get(path);
  }
  function publicPhoto(path) {
    const name = path.match(/^\/examples\/photos\/(matching|mismatch|expired)$/)?.[1];
    return name && new URL("muestras/" + name + ".jpg", base).href;
  }
  function routeOf(url) {
    if(url.origin !== location.origin) return null;
    const accepted = [base.pathname+"api/", "/api/"].find(prefix=>url.pathname.startsWith(prefix));
    return accepted ? "/" + url.pathname.slice(accepted.length) : null;
  }
  function localHistory(history, params) {
    const category=params.get("category"), caseId=params.get("case_id"), before=params.get("before");
    let rows=history.filter(row => (!category || row.category === category) && (!caseId || row.case_id === caseId));
    if(before) { const at=rows.findIndex(row=>row.id===before); if(at >= 0) rows=rows.slice(at+1); }
    return rows.slice(0, Number(params.get("limit") || 500));
  }
  window.fetch = async (input, options={}) => {
    const url=new URL(input instanceof Request ? input.url : input, location.href);
    const path=routeOf(url);
    if (!path) return remoteFetch(input,options);
    const method=options.method || (input instanceof Request ? input.method : "GET");
    if (path === "/health") return json(health);
    if (path === "/auth/demo-profiles") return json([]);
    const photo=publicPhoto(path);
    if(photo) return remoteFetch(photo, options);
    await startup;
    if(path === "/auth/login" && method==="POST") {
      let envelope;
      try { envelope = await readEnvelope(); } catch { return json({detail:"No se pudo descargar el expediente de visita. Recarga e inténtalo de nuevo."},503); }
      try {
        const {email,password}=JSON.parse(options.body);
        const secret=encoder.encode(email.trim().toLowerCase()+"\u0000"+password);
        const material=await crypto.subtle.importKey("raw",secret,"PBKDF2",false,["deriveBits"]);
        const key=await crypto.subtle.deriveBits({name:"PBKDF2",salt:toBytes(envelope.salt),iterations:envelope.rounds,hash:"SHA-256"},material,256);
        await unlock(key,envelope);
        try { sessionStorage.setItem(sessionName,JSON.stringify({key:toBase64(key),until:Date.now()+43200000})); } catch {}
        return json(sessionData());
      } catch { return json({detail:"Correo o contraseña incorrectos."},401); }
    }
    if(path === "/auth/logout") {
      current=undefined; sessionStorage.removeItem(sessionName);
      for(const url of urls.values()) URL.revokeObjectURL(url);
      urls.clear(); return new Response(null,{status:204});
    }
    if(path === "/auth/register") return readOnly();
    if(!current) return missingAccess();
    if(path === "/auth/me") return json(sessionData());
    if(path === "/workspace/history-examples" && method==="POST") return new Response(null,{status:204});
    if(method !== "GET") return readOnly();
    if(path === "/history") return json(localHistory(current.routes[path],url.searchParams));
    const key = path.endsWith("/preview") ? path + "?page=" + (url.searchParams.get("page") || "1") : path;
    const file = current.blobs[key];
    if (file) {
      const headers = { "Cache-Control": "no-store" };
      if (file.pages) headers["X-Page-Count"] = String(file.pages);
      return new Response(fileBlob(file), { headers });
    }
    if(Object.hasOwn(current.routes,path)) return json(current.routes[path]);
    return json({detail:"El recurso no forma parte de esta visita."},404);
  };
  function updateImages(node) {
    if(node.nodeType !== 1) return;
    const nodes=node.matches("img")?[node]:node.querySelectorAll("img");
    for(const image of nodes) {
      if(!image.hasAttribute("src")) continue;
      const path=routeOf(new URL(image.getAttribute("src"), location.href));
      if(path) {
        const target=publicPhoto(path) || docUrl(path);
        if(target) image.src=target;
      }
    }
  }
  document.addEventListener("DOMContentLoaded",()=>{
    const registration = document.getElementById("registro-externo");
    if (new URL(location.href).searchParams.get("registro") === "1") {
      location.replace(registration.content.querySelector("a").href);
      return;
    }
    function showRegistration(node) {
      if (node.nodeType !== 1) return;
      const form = node.matches(".auth-form form") ? node : node.querySelector(".auth-form form");
      if (form && !form.parentElement.querySelector("[data-registro-externo]"))
        form.after(registration.content.cloneNode(true));
    }
    new MutationObserver(records=>{
      for(const record of records) for(const child of record.addedNodes) {
        updateImages(child);
        showRegistration(child);
      }
    }).observe(document.body,{subtree:true,childList:true});
    updateImages(document.body);
    showRegistration(document.body);
  });
  document.addEventListener("click", event=>{
    const link=event.target.closest?.("a[href]");
    if(!link) return;
    const path=routeOf(new URL(link.href));
    if(!path) return;
    const target=publicPhoto(path)||docUrl(path);
    if(target) link.href=target;
  },true);
})();

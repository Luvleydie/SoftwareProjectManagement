import { useCallback, useEffect, useRef, useState } from "react";
import { Camera, FileCheck2, FileWarning, Upload, LoaderCircle, ExternalLink, RefreshCw, Check, Clock3 } from "lucide-react";
import { api, API_MODE } from "./api";
import type { Case, Checklist, Document as PrivateDocument, HistoryEntry, OfficialSource, Procedure, Profile, ServiceHealth, Workspace } from "./types";
import { blankCase, dateLabel } from "./domain";
import { Empty, Modal, Notice } from "./components";
import CaseForm from "./CaseForm";
import ProcedureRequirements from "./ProcedureRequirements";
import { aiProviderLabel, isKnownAI } from "./aiProvider";
import ExtractionEditor from "./ExtractionEditor";
import CaseTasksPanel from "./CaseTasksPanel";
import DocumentReviewHistory from "./DocumentReviewHistory";
import { PhotoReceipt, ReviewStamp } from "./DocumentReviewBadge";

export const documentKinds: Record<string, string> = { identification: "Identificación", birth_certificate: "Acta de nacimiento", curp: "Constancia CURP", address_proof: "Comprobante de domicilio", receipt: "Recibo o comprobante de compra", contract: "Contrato", other: "Otro documento" };
export function isPhotoDocument(document: PrivateDocument) { return document.mime_type?.startsWith("image/") === true; }
const blankProfile: Profile = { full_name: "", curp: "", birth_date: "", address: "", state: "", phone: "" };

async function preparePhoto(file: File): Promise<string> {
  if (!["image/jpeg", "image/png", "image/webp"].includes(file.type)) throw new Error("Selecciona una foto JPG, PNG o WebP. Para HEIC, exporta primero una copia JPG.");
  if (file.size > 20 * 1024 * 1024) throw new Error("La foto supera 20 MB. Selecciona una imagen más pequeña.");
  const source = URL.createObjectURL(file);
  try {
    const img = new Image();
    img.src = source;
    await img.decode();
    if (img.width * img.height > 40_000_000) throw new Error("La foto tiene demasiados píxeles. Reduce su tamaño.");
    const scale = Math.min(1, 2000 / Math.max(img.width, img.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(img.width * scale); canvas.height = Math.round(img.height * scale);
    const context = canvas.getContext("2d");
    if (!context) throw new Error("El navegador no puede preparar esta foto.");
    context.fillStyle = "#fff"; context.fillRect(0, 0, canvas.width, canvas.height);
    context.drawImage(img, 0, 0, canvas.width, canvas.height);
    const result = canvas.toDataURL("image/jpeg", .85);
    if (result.length > 8_000_000) throw new Error("La foto preparada supera 6 MB. Reduce su tamaño.");
    return result;
  } finally { URL.revokeObjectURL(source); }
}

export function PhotoUpload({ cases, initialCase = "", initialKind = "identification", initialFile, onClose, onSaved, health }: {
  cases: Case[]; initialCase?: string; initialKind?: string; initialFile?: File; onClose: () => void; onSaved: (document: PrivateDocument) => Promise<void>; health: ServiceHealth | null;
}) {
  const [caseId, setCaseId] = useState(initialCase || cases[0]?.id || "");
  const [kind, setKind] = useState(initialKind);
  const [photo, setPhoto] = useState("");
  const [name, setName] = useState("");
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [preparing, setPreparing] = useState(false);
  const [savedPhoto, setSavedPhoto] = useState<PrivateDocument | null>(null);
  const [error, setError] = useState("");
  const provider = health?.ai.provider;
  const providerReady = isKnownAI(provider);
  useEffect(() => { setConsent(false); }, [provider]);
  const selection = useRef(0);
  const selectPhoto = useCallback(async (file?: File) => {
    if (!file) return;
    const current = ++selection.current;
    setPreparing(true); setPhoto(""); setConsent(false); setError("");
    try {
      const image = await preparePhoto(file);
      if (current === selection.current) { setPhoto(image); setName(file.name.slice(0, 240)); }
    } catch (e) { if (current === selection.current) setError((e as Error).message); }
    finally { if (current === selection.current) setPreparing(false); }
  }, []);
  useEffect(() => {
    if (initialFile) void selectPhoto(initialFile);
    return () => { selection.current++; };
  }, [initialFile, selectPhoto]);
  async function showSaved(value: PrivateDocument) {
    try { await onSaved(value); onClose(); }
    catch {
      // The scan already committed. Retrying only reloads the workspace.
      setSavedPhoto(value);
      setError("La foto está guardada. Vuelve a cargar la lista para verla en tu expediente.");
    }
  }
  if (savedPhoto) return <Modal title="Foto guardada" onClose={() => { if (!busy) onClose(); }}>
    <div role="status"><ReviewStamp document={savedPhoto} sequence={1} /></div>
    <p className="form-intro">{error}</p>
    <div className="modal-actions">
      <button className="button secondary" disabled={busy} onClick={onClose}>Cerrar</button>
      <button className="button primary" disabled={busy} onClick={async () => {
        setBusy(true);
        try { await showSaved(savedPhoto); } finally { setBusy(false); }
      }}>{busy ? "Cargando…" : "Volver a cargar la lista"}</button>
    </div>
  </Modal>;
  return <Modal title="Fotografiar y revisar documento" onClose={() => { if (!busy && !preparing) onClose(); }} wide>
    <p className="form-intro">Coloca el documento completo sobre una superficie plana, con buena luz y sin reflejos. La foto se guarda en tu cuenta.</p>
    <form onSubmit={async e => {
      e.preventDefault(); if (!photo || !consent || !caseId || busy || !providerReady) return;
      setBusy(true); setError("");
      try { const saved = await api.scanDocument({ case_id: caseId, kind, name, image_data: photo, consent }); await showSaved(saved); }
      catch (e) { setError((e as Error).message); }
      finally { setBusy(false); }
    }}>
      <fieldset disabled={busy || preparing} className="workflow-fieldset">
        <div className="form-grid">
          <label className="field">Expediente<select required value={caseId} onChange={e => setCaseId(e.target.value)}><option value="">Selecciona un expediente</option>{cases.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
          <label className="field">Tipo de documento<select value={kind} onChange={e => setKind(e.target.value)}>{Object.entries(documentKinds).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
        </div>
        <div className="photo-actions">
          <label className="button secondary file-button"><Camera size={18} /> Tomar foto<input type="file" accept="image/jpeg,image/png,image/webp" capture="environment" aria-label="Tomar foto del documento" onChange={e => void selectPhoto(e.target.files?.[0])} /></label>
          <label className="button secondary file-button"><Upload size={18} /> Elegir imagen<input type="file" accept="image/jpeg,image/png,image/webp" aria-label="Elegir imagen del documento" onChange={e => void selectPhoto(e.target.files?.[0])} /></label>
        </div>
        <p className="small muted">JPG, PNG o WebP. La imagen se adapta a un máximo de 2000 píxeles y se guarda sin ubicación GPS. En computadora, «Tomar foto» puede abrir el selector de archivos.</p>
        {photo && <div className="photo-preview"><img src={photo} alt="Vista previa del documento que se enviará" /><label className="field">Nombre del documento<input required maxLength={255} value={name} onChange={e => setName(e.target.value)} /></label></div>}
        {providerReady ? <label className="consent-field"><input type="checkbox" checked={consent} onChange={e => setConsent(e.target.checked)} /> <span>Autorizo enviar esta imagen a {aiProviderLabel(provider)} en la nube para extraer los datos. Confirmo que puedo utilizar este documento.</span></label> : <p role="status" className="small muted">Comprueba la conexión en Configuración para identificar el proveedor que recibirá la foto.</p>}
      </fieldset>
      {(busy || preparing) && <p role="status" className="generation-progress"><LoaderCircle className="is-spinning" size={18} /> {preparing ? "Preparando imagen…" : "Guardando la foto y leyendo sus datos. Puede tardar un momento…"}</p>}
      {error && <p className="form-error" role="alert">{error}</p>}
      <div className="modal-actions"><button type="button" className="button secondary" disabled={busy || preparing} onClick={onClose}>Cancelar</button><button className="button primary" disabled={!API_MODE || !photo || !consent || !caseId || busy || preparing || !providerReady}>Guardar y analizar foto</button></div>
    </form>
  </Modal>;
}

export function DocumentReviewDialog({ document, onClose, onSaved, health }: { document: PrivateDocument; onClose: () => void; onSaved: (value: PrivateDocument) => Promise<void>; health: ServiceHealth | null }) {
  const [value, setValue] = useState(document);
  const [sequence, setSequence] = useState(0);
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const provider = health?.ai.provider;
  const providerReady = isKnownAI(provider);
  function fieldNeedsReview(key: string) {
    const codes: Record<string, string[]> = {
      full_name: ["PROFILE_FULL_NAME", "CROSS_FULL_NAME", "MISSING_NAME"],
      curp: ["PROFILE_CURP", "CROSS_CURP", "CURP_FORMAT", "MISSING_CURP"],
      birth_date: ["PROFILE_BIRTH_DATE", "CROSS_BIRTH_DATE", "INVALID_BIRTH_DATE", "MISSING_BIRTH_DATE"],
      address: ["ADDRESS_DIFFERENCE", "MISSING_ADDRESS"],
      expiry_date: ["EXPIRED", "MISSING_EXPIRY_DATE"],
    };
    return value.review?.issues.some(issue => issue.severity === "warning" && codes[key]?.includes(issue.code));
  }
  useEffect(() => { setConsent(false); }, [provider]);
  async function action(reanalyze: boolean) {
    if (busy || (reanalyze && (!consent || !providerReady))) return;
    setBusy(true); setError("");
    try { const next = reanalyze ? await api.reanalyzeDocument(value.id) : await api.checkDocument(value.id); await acceptReview(next); }
    catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  }
  async function acceptReview(next: PrivateDocument) {
    setValue(next);
    setSequence(previous => previous + 1);
    await onSaved(next);
  }
  if (!isPhotoDocument(value)) return <Modal title={value.name} onClose={() => { if (!busy) onClose(); }} wide>
    <p className="form-intro">Texto extraído del documento. Comprueba que la extracción esté completa antes de usarlo en una consulta.</p>
    <pre className="document-text">{value.text}</pre>
    <ExtractionEditor document={value} disabled={busy} onBusy={setBusy} onSaved={acceptReview} />
    <DocumentReviewHistory document={value} />
    <div className="modal-actions"><a className="button secondary" href={`/api/documents/${value.id}/file`} download>Descargar original</a><button className="button primary" disabled={busy} onClick={onClose}>Cerrar</button></div>
  </Modal>;
  return <Modal title={value.name} onClose={() => { if (!busy) onClose(); }} wide>
    {value.example && <p className="example-note"><strong>Documento ficticio · {value.example.title}</strong><span>Esperado: {value.example.expected}. Se compara con el titular de ejemplo.</span></p>}
    <div className="review-layout">
      <a className="saved-photo" href={`/api/documents/${value.id}/file`} target="_blank" rel="noreferrer"><img src={`/api/documents/${value.id}/file`} alt={`Foto guardada: ${value.name}`} /><span>Abrir foto guardada <ExternalLink size={14} /></span></a>
      <div>
        <div role="status" aria-atomic="true"><ReviewStamp document={value} sequence={sequence} /></div>
        <p className="small muted">{documentKinds[value.kind || "other"]} · {dateLabel(value.created_at, true)}</p>
        {value.scan_error && <p className="form-error" role="alert">Foto guardada. {value.scan_error}</p>}
        {value.scan ? <><p>{value.scan.summary}</p><dl className="extracted-fields">{([['full_name', 'Nombre'], ['curp', 'CURP'], ['birth_date', 'Nacimiento'], ['address', 'Domicilio'], ['expiry_date', 'Vigencia']] as const).map(([key, label]) => <div key={key} className={fieldNeedsReview(key) ? "field-warning" : ""}><dt>{label}{fieldNeedsReview(key) && <span className="field-warning-label"><FileWarning size={13} aria-hidden="true" /> Revisar</span>}</dt><dd>{value.scan?.[key] || "No leído"}</dd></div>)}</dl></> : <p>La foto está guardada; todavía no tiene una lectura de IA.</p>}
      </div>
    </div>
    <ul className="review-issues">{value.review?.issues.map(issue => <li key={issue.code} className={issue.severity}>{issue.severity === "warning" ? <FileWarning size={18} /> : <FileCheck2 size={18} />}<span>{issue.message}</span></li>)}</ul>
    {value.text && <details className="transcription"><summary>Ver transcripción de la foto</summary><pre className="document-text">{value.text}</pre></details>}
    <ExtractionEditor document={value} disabled={busy} onBusy={setBusy} onSaved={acceptReview} />
    <DocumentReviewHistory document={value} />
    {providerReady ? <label className="consent-field"><input disabled={busy} type="checkbox" checked={consent} onChange={e => setConsent(e.target.checked)} /><span>Autorizo volver a enviar esta foto a {aiProviderLabel(provider)} en la nube para intentar una nueva lectura.</span></label> : <p role="status" className="small muted">Comprueba la conexión en Configuración para identificar el proveedor que recibirá la foto.</p>}
    {error && <p className="form-error" role="alert">{error}</p>}
    {busy && <p role="status">Revisando el documento…</p>}
    <div className="modal-actions"><button className="button secondary" disabled={busy} onClick={() => void action(false)}>{value.example ? "Comparar con titular de ejemplo" : "Comparar con mi perfil"}</button><button className="button primary" disabled={busy || !consent || !providerReady} onClick={() => void action(true)}>Volver a escanear</button></div>
  </Modal>;
}

export function ProceduresView({ data, onSaveCase, onRefresh, notify, onProfile, health }: {
  data: Workspace; onSaveCase: (value: Case) => Promise<void>; onRefresh: () => Promise<void>; notify: (message: string) => void; onProfile: () => void; health: ServiceHealth | null;
}) {
  const [catalog, setCatalog] = useState<Procedure[]>([]);
  const [selected, setSelected] = useState(() => data.cases.find(c => c.procedure_id)?.id || "");
  const [checklist, setChecklist] = useState<Checklist | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState<Case | null>(null);
  const [photoKind, setPhotoKind] = useState<string | null>(null);
  const [recentPhotoId, setRecentPhotoId] = useState("");
  const [opened, setOpened] = useState<PrivateDocument | null>(null);
  useEffect(() => { let active = true; api.procedures().then(items => { if (active) setCatalog(items); }).catch(e => { if (active) setError(e.message); }).finally(() => { if (active) setLoading(false); }); return () => { active = false; }; }, []);
  useEffect(() => { let active = true; setChecklist(null); if (!selected || !API_MODE) return; api.checklist(selected).then(value => { if (active) { setChecklist(value); setError(""); } }).catch(e => { if (active) setError(e.message); }); return () => { active = false; }; }, [selected, data]);
  useEffect(() => { if (selected && !data.cases.some(c => c.id === selected)) setSelected(""); }, [selected, data.cases]);
  const currentCase = data.cases.find(c => c.id === selected);
  return <div className="workflow-page">
    <section className="workflow-intro saul-intro">
      <div>
        <h2>Prepara tu trámite</h2>
        <p>Elige un trámite para ver qué documentos necesitas.</p>
        <button className="button secondary" onClick={onProfile}>Mi perfil</button>
      </div>
      <img src="/series/jimmy-kim.jpg" alt="" />
    </section>
    {!API_MODE && <Notice>Esta demostración no guarda fotos ni tramita solicitudes. Abre la aplicación con cuentas para usar estos flujos.</Notice>}
    {loading && <p role="status">Cargando trámites…</p>}
    {error && <p className="form-error" role="alert">{error}</p>}
    <div className="procedure-grid">{catalog.map(procedure => <article className="procedure-card" key={procedure.id}>
      <FileCheck2 size={24} /><h3>{procedure.title}</h3><p>{procedure.description}</p><span className="small muted">{procedure.authority}</span>
      <details className="requirements-disclosure"><summary>Ver qué necesitas</summary><ProcedureRequirements procedure={procedure} /></details>
      <button className="button primary" disabled={!API_MODE} onClick={() => setCreating({ ...blankCase(), name: procedure.title, matter: procedure.matter, procedure_id: procedure.id, date: new Date().toLocaleDateString("en-CA") })}>Preparar este trámite</button>
    </article>)}</div>
    <section className="checklist-panel">
      <div className="section-heading"><h2>Mis trámites</h2><label className="field">Expediente<select value={selected} onChange={e => { setRecentPhotoId(""); setSelected(e.target.value); }}><option value="">Selecciona un trámite</option>{data.cases.filter(c => c.procedure_id).map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label></div>
      <PhotoReceipt document={data.documents.find(doc => doc.id === recentPhotoId) ?? null} onOpen={setOpened} />
      {!selected && <Empty title="Comienza con uno de los trámites del catálogo" description="Cada trámite tiene un expediente propio y conserva sus documentos, consultas e historial." />}
      {selected && !checklist && !error && <p role="status">Consultando requisitos…</p>}
      {checklist?.procedure && <>
        <p>{checklist.procedure.scope}</p>
        <div className="checklist-summary"><span><strong>{checklist.items.filter(i => i.status === "provided").length}</strong> documentos sin diferencias detectadas</span><span><strong>{checklist.missing_required}</strong> requisitos documentales pendientes</span><span><strong>{checklist.needs_review}</strong> por revisar</span></div>
        <p className="small muted">«Sin diferencias» se refiere únicamente a la lectura y comparación. Los documentos opcionales se identifican por separado.</p>
        <div className="checklist-items">{checklist.items.map(item => <article className="checklist-item" key={item.id}><div className="checklist-item-main"><span className={`review-badge ${item.status === "provided" ? "clear" : item.status === "needs_review" ? "warning" : "pending"}`}>{item.status === "provided" ? "Sin diferencias detectadas" : item.status === "needs_review" ? "Por revisar" : "Sin documento"}</span><h3>{item.label} <small>{item.required ? "Requerido" : "Opcional / según el caso"}</small></h3><p>{item.description}</p><div className="attached-documents">{item.document_ids.map(id => { const doc = data.documents.find(d => d.id === id); return doc ? <button className="text-button" key={id} onClick={() => setOpened(doc)}>{doc.name}</button> : null; })}</div></div><button className="button secondary" onClick={() => setPhotoKind(checklist.procedure!.requirements.find(r => r.id === item.id)?.accepted_kinds[0] || "other")}><Camera size={17} /> Añadir foto</button></article>)}</div>
        {checklist.items.length === 0 && <Notice>Este trámite se prepara con datos. Revisa los pasos oficiales: la aplicación no te exige subir una foto.</Notice>}
        <h3 className="workflow-subheading">Pasos para continuar</h3><ol className="procedure-steps">{checklist.procedure.steps.map(step => <li key={step}>{step}</li>)}</ol>
        <div className="official-links">{checklist.procedure.sources.map(source => <a key={source.url} href={source.url} target="_blank" rel="noreferrer">{source.title} <ExternalLink size={14} /></a>)}</div>
        <p className="small muted">Fuentes revisadas: {dateLabel(checklist.procedure.reviewed_at, true)}.</p>
        <Notice>{checklist.disclaimer}</Notice>
        {currentCase && <label className="field case-progress">Estado que tú asignas al expediente<select value={currentCase.status} onChange={async e => { try { await onSaveCase({ ...currentCase, status: e.target.value as Case['status'] }); } catch (e) { notify((e as Error).message); } }}><option>En preparación</option><option>En revisión</option><option>Completado</option></select><span className="small muted">Es una marca personal; no representa aprobación de la autoridad.</span></label>}
      </>}
    </section>
    {selected && API_MODE && <CaseTasksPanel key={selected} caseId={selected} />}
    {creating && <CaseForm initial={creating} onClose={() => setCreating(null)} onSave={async value => { await onSaveCase(value); setSelected(value.id); }} />}
    {photoKind && <PhotoUpload cases={data.cases} initialCase={selected} initialKind={photoKind} onClose={() => setPhotoKind(null)} onSaved={async value => {
      await onRefresh();
      if (data.cases.some(c => c.id === value.case_id && c.procedure_id)) setSelected(value.case_id);
      setRecentPhotoId(value.id);
    }} health={health} />}
    {opened && <DocumentReviewDialog document={opened} onClose={() => setOpened(null)} onSaved={onRefresh} health={health} />}
  </div>;
}

export function ProfileView({ onRefresh }: { onRefresh: () => Promise<void> }) {
  const [value, setValue] = useState<Profile | null>(API_MODE ? null : blankProfile);
  const [loading, setLoading] = useState(true);
  const [attempt, setAttempt] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);
  useEffect(() => {
    if (!API_MODE) { setLoading(false); return; }
    let active = true;
    setError(""); setLoading(true);
    api.profile().then(data => { if (active) setValue(data); })
      .catch(e => { if (active) setError(e.message); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [attempt]);
  if (loading) return <p role="status">Cargando perfil…</p>;
  if (!value) return <section className="profile-panel">
    <h2>Datos del titular</h2><p role="alert">{error}</p>
    <button type="button" className="button secondary" onClick={() => setAttempt(previous => previous + 1)}>Volver a cargar el perfil</button>
  </section>;
  return <section className="profile-panel"><h2>Datos del titular</h2><p>Usaremos estos datos para comparar tus documentos. Puedes dejar campos vacíos.</p><form onSubmit={async e => { e.preventDefault(); setBusy(true); setError(""); setSaved(false); try { setValue(await api.saveProfile(value)); await onRefresh(); setSaved(true); } catch (e) { setError((e as Error).message); } finally { setBusy(false); } }}>
    <fieldset disabled={busy || !API_MODE} className="workflow-fieldset"><div className="form-grid">
      <label className="field full">Nombre completo del titular<input autoComplete="name" maxLength={200} value={value.full_name} onChange={e => setValue({ ...value, full_name: e.target.value })} /></label>
      <label className="field">CURP<input maxLength={18} value={value.curp} onChange={e => setValue({ ...value, curp: e.target.value.toUpperCase() })} aria-describedby="curp-help" /><span id="curp-help" className="small muted">18 caracteres. Déjala vacía si aún no la conoces.</span></label>
      <label className="field">Fecha de nacimiento<input type="date" autoComplete="bday" max={new Date().toLocaleDateString("en-CA")} value={value.birth_date} onChange={e => setValue({ ...value, birth_date: e.target.value })} /></label>
      <label className="field full">Domicilio<textarea autoComplete="street-address" rows={3} maxLength={600} value={value.address} onChange={e => setValue({ ...value, address: e.target.value })} /></label>
      <label className="field">Estado<input autoComplete="address-level1" maxLength={100} value={value.state} onChange={e => setValue({ ...value, state: e.target.value })} /></label>
      <label className="field">Teléfono (opcional)<input type="tel" autoComplete="tel" maxLength={30} value={value.phone} onChange={e => setValue({ ...value, phone: e.target.value })} /></label>
    </div></fieldset>
    {error && <p className="form-error" role="alert">{error}</p>}{saved && <p className="save-success" role="status"><Check size={18} /> Perfil guardado. Las comparaciones de tus documentos se actualizaron.</p>}
    <div className="modal-actions"><button className="button primary" disabled={busy || !API_MODE}>{busy ? "Guardando…" : "Guardar perfil"}</button></div></form><Notice>Los datos y documentos se guardan en esta instalación, separados por cuenta. Modificar el perfil actualiza las comparaciones, sin enviar tus datos a la IA.</Notice></section>;
}

export function HistoryView({ data }: { data: Workspace }) {
  const [items, setItems] = useState<HistoryEntry[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState("");
  async function load() { setLoading(true); setError(""); try { setItems(await api.history()); } catch (e) { setError((e as Error).message); } finally { setLoading(false); } }
  useEffect(() => { if (API_MODE) void load(); else setLoading(false); }, []);
  const filtered = items.filter(item => !filter || item.case_id === filter);
  return <section className="history-page"><div className="view-toolbar"><label className="field">Filtrar actividad<select value={filter} onChange={e => setFilter(e.target.value)}><option value="">Toda mi actividad</option>{data.cases.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label><button className="button secondary" onClick={() => void load()} disabled={loading || !API_MODE}><RefreshCw size={16} /> Actualizar</button></div><p className="small muted">Últimas 500 acciones de tu cuenta. Las conversaciones completas están en Chat y las versiones de los escritos, en Borradores.</p>{error && <p className="form-error" role="alert">{error}</p>}{loading ? <p role="status">Cargando actividad…</p> : filtered.length ? <ol className="activity-list">{filtered.map(item => <li key={item.id}><Clock3 size={18} /><div><strong>{item.description}</strong><span>{data.cases.find(c => c.id === item.case_id)?.name || "Mi cuenta"}</span></div><time dateTime={item.created_at}>{new Intl.DateTimeFormat("es-MX", { dateStyle: "medium", timeStyle: "short" }).format(new Date(item.created_at))}</time></li>)}</ol> : <Empty title="Tu actividad aparecerá aquí" description="Los cambios en tu perfil y tus expedientes quedan guardados en tu historial." />}</section>;
}

export function MexicoSourcesView() {
  const [sources, setSources] = useState<OfficialSource[]>([]);
  const [error, setError] = useState("");
  useEffect(() => { let active = true; api.legalSources().then(data => { if (active) setSources(data); }).catch(e => { if (active) setError(e.message); }); return () => { active = false; }; }, []);
  return <section className="workflow-page">
    <p className="sources-intro">Estos artículos sustentan las guías de trámites. Abre el enlace oficial para consultar el texto vigente.</p>
    {error && <p className="form-error" role="alert">{error}</p>}
    <div className="source-list">{sources.map(source => <article key={source.id || source.url}>
      <h2>{source.title}</h2><p>{source.summary}</p>
      <a href={source.url} target="_blank" rel="noreferrer">Consultar fuente oficial <ExternalLink size={14} /></a>
      {source.reviewed_at && <span className="small muted">Revisado el {dateLabel(source.reviewed_at, true)}</span>}
    </article>)}</div>
  </section>;
}

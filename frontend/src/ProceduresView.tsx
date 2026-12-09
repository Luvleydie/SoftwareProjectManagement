import { Fragment, useEffect, useRef, useState } from "react";
import { BookOpen, Camera, Check, CircleAlert, ClipboardCheck, ExternalLink, FileBadge, FileText, FileUp, Files, FolderOpen, LoaderCircle, ShoppingBag } from "lucide-react";
import { api, API_MODE } from "./api";
import { aiProviderLabel, isKnownAI } from "./aiProvider";
import { DocumentReviewDialog, PhotoUpload } from "./AccountWorkflows";
import CaseForm from "./CaseForm";
import CaseTasksPanel from "./CaseTasksPanel";
import { Empty, Notice } from "./components";
import { blankCase, dateLabel } from "./domain";
import { PhotoReceipt } from "./DocumentReviewBadge";
import ProcedureRequirements from "./ProcedureRequirements";
import { PreparationSummary } from "./PreparationSummary";
import PracticeIdentityExample from "./PracticeIdentityExample";
import type { Case, Checklist, Procedure, ReadinessReport, ServiceHealth, Workspace } from "./types";
import "./procedures.css";

type Props = {
  data: Workspace;
  initialCaseId?: string;
  onSaveCase: (value: Case) => Promise<void>;
  onRefresh: () => Promise<void>;
  notify: (message: string) => void;
  onProfile: () => void;
  onGuide: (procedure: Procedure) => Promise<void>;
  onStartDraft: (caseId: string) => void;
  practiceProfile?: boolean;
  health: ServiceHealth | null;
};

const icons = { "curp-correccion": FileBadge, "acta-nacimiento": FileText, "queja-profeco": ShoppingBag };
const sampleNames: Record<string, string> = {
  "curp-correccion": "Cotejo de apellido", "acta-nacimiento": "Búsqueda de una copia", "queja-profeco": "Cobro de una cafetera",
};
const storageKey = "better-call-saul:ultimo-tramite";
function initialCase(data: Workspace, requested?: string) {
  let last = "";
  try { last = sessionStorage.getItem(storageKey) || ""; } catch { /* Storage is optional. */ }
  const cases = data.cases.filter(c => c.procedure_id);
  return cases.find(c => c.id === requested)?.id || cases.find(c => c.id === last)?.id || cases[0]?.id || "";
}

export default function ProceduresView({ data, initialCaseId, onSaveCase, onRefresh, notify, onProfile, onGuide, onStartDraft, practiceProfile, health }: Props) {
  const [catalog, setCatalog] = useState<Procedure[]>([]);
  const [selected, setSelected] = useState(() => initialCase(data, initialCaseId));
  const [creating, setCreating] = useState<Case | null>(null);
  const [opening, setOpening] = useState("");
  const [explaining, setExplaining] = useState("");
  const [guideError, setGuideError] = useState({ id: "", message: "" });
  const [loading, setLoading] = useState(true);
  const [attempt, setAttempt] = useState(0);
  const [error, setError] = useState("");
  const panel = useRef<HTMLElement>(null);
  useEffect(() => {
    if (!initialCaseId || loading) return;
    panel.current?.focus({ preventScroll: true });
    panel.current?.scrollIntoView({ block: "start" });
  }, [initialCaseId, loading]);
  const current = data.cases.find(c => c.id === selected && c.procedure_id);
  const currentGuide = catalog.find(p => p.id === current?.procedure_id);
  const cases = data.cases.filter(c => c.procedure_id);
  const guideDisabled = !API_MODE || !!explaining || !health?.generation_enabled || !isKnownAI(health.ai.provider);
  useEffect(() => {
    let active = true;
    setLoading(true); setError("");
    api.procedures().then(items => { if (active) setCatalog(items); })
      .catch(e => { if (active) setError(e.message); }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [attempt]);
  function choose(caseId: string) {
    setSelected(caseId);
    try { sessionStorage.setItem(storageKey, caseId); } catch { /* Browsing still works without persistence. */ }
  }
  function reveal(caseId: string) {
    choose(caseId);
    requestAnimationFrame(() => { panel.current?.focus({ preventScroll: true }); panel.current?.scrollIntoView({ block: "start" }); });
  }
  async function openSample(procedure: Procedure) {
    if (opening) return;
    setOpening(procedure.id); setError("");
    try {
      const kit = await api.openProcedureExample(procedure.id);
      await onRefresh(); reveal(kit.case_id);
    } catch (e) { setError((e as Error).message); } finally { setOpening(""); }
  }
  async function explain(procedure: Procedure) {
    if (explaining) return;
    setExplaining(procedure.id); setGuideError({ id: "", message: "" });
    try { await onGuide(procedure); }
    catch (e) { setGuideError({ id: procedure.id, message: (e as Error).message }); }
    finally { setExplaining(""); }
  }
  return <div className="workflow-page procedure-workbench">
    <section className="workflow-intro saul-intro"><div><h2>Prepara tu trámite</h2>
      <p>Elige una guía, reúne tus documentos y revisa si puedes dar el siguiente paso.</p>
      <button className="button secondary" onClick={onProfile}>Mi perfil</button></div>
      <img src="/series/jimmy-kim.jpg" alt="" /></section>
    {!API_MODE && <Notice>Abre la aplicación con cuentas para guardar documentos y revisar un trámite.</Notice>}
    {loading && <p role="status">Cargando trámites…</p>}
    {error && <p className="form-error" role="alert">{error} {!catalog.length && <button className="text-button" onClick={() => setAttempt(a => a + 1)}>Reintentar</button>}</p>}
    <div className="procedure-grid">{catalog.map(procedure => {
      const Icon = icons[procedure.id as keyof typeof icons] || FileText;
      return <article className="procedure-card" key={procedure.id}>
        <Icon aria-hidden="true" /><h3>{procedure.title}</h3><p>{procedure.description}</p>
        <details className="requirements-disclosure"><summary>Ver qué necesitas</summary><ProcedureRequirements procedure={procedure} />
          <p className="small">Al pulsar, se envía al chat únicamente la consulta sobre esta guía pública.</p>
          <button className="button secondary" disabled={guideDisabled}
            onClick={() => void explain(procedure)}>{explaining === procedure.id ? "Preparando explicación…" : `Explicar requisitos con ${aiProviderLabel(health?.ai.provider)}`}</button>
          {guideError.id === procedure.id && <p className="form-error" role="alert">{guideError.message} Puedes volver a intentarlo.</p>}
        </details>
        <button className="button primary" disabled={!API_MODE || !!opening} onClick={() => setCreating({ ...blankCase(), name: procedure.title, matter: procedure.matter, procedure_id: procedure.id, date: new Date().toLocaleDateString("en-CA") })}>Preparar este trámite</button>
        <button className="text-button try-procedure" disabled={!API_MODE || !!opening} onClick={() => void openSample(procedure)} title={sampleNames[procedure.id]}>
          <BookOpen size={16} /> {opening === procedure.id ? "Abriendo ejemplo…" : "Probar con un ejemplo"}</button>
      </article>;
    })}</div>
    <section className="checklist-panel" ref={panel} tabIndex={-1} aria-label="Expediente del trámite">
      <div className="section-heading"><h2>Mis trámites</h2>{cases.length > 0 && <label className="field">Expediente
        <select aria-label="Expediente del trámite" value={current?.id || ""} onChange={e => choose(e.target.value)}>
          <option value="">Selecciona un trámite</option>{cases.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select></label>}</div>
      {currentGuide && API_MODE && <div className="current-procedure-guide"><div><strong>{currentGuide.title}</strong><small>{currentGuide.authority}</small></div>
        <button className="button secondary" disabled={guideDisabled} onClick={() => void explain(currentGuide)}
          aria-describedby="procedure-guide-privacy"><BookOpen size={16} />{explaining === currentGuide.id ? "Consultando…" : `Explicar requisitos con ${aiProviderLabel(health?.ai.provider)}`}</button>
        <small id="procedure-guide-privacy">El chat recibe la guía pública. Tus archivos se revisan aparte.</small>
        {guideError.id === currentGuide.id && <p className="form-error" role="alert">{guideError.message}</p>}
      </div>}
      {current && API_MODE ? <CasePreparation key={current.id} current={current} data={data} onRefresh={onRefresh} onSaveCase={onSaveCase} notify={notify} health={health} onStartDraft={onStartDraft} practiceProfile={practiceProfile} /> :
        <Empty title="Elige un trámite para empezar" description="Puedes abrir un ejemplo con documentos ficticios o crear un expediente para tus propios archivos." />}
    </section>
    {current && API_MODE && <CaseTasksPanel key={current.id} caseId={current.id} />}
    {creating && <CaseForm initial={creating} onClose={() => setCreating(null)} onSave={async value => { await onSaveCase(value); reveal(value.id); }} />}
  </div>;
}

const itemLabels = { ok: "Correcto", issue: "Con observaciones", missing: "Falta", unverified: "Por comprobar" };
const verdicts = { ready: "Listo para iniciar el trámite", needs_attention: "Hay datos que revisar", incomplete: "Todavía falta información" };
export function ReadinessVerdict({ report }: { report: ReadinessReport }) {
  const Icon = report.status === "ready" ? ClipboardCheck : CircleAlert;
  return <div className={`readiness-verdict verdict-${report.status}`} role="status">
    <Icon aria-hidden="true" size={25} /><div><h3>{report.practice ? "Resultado de práctica · " : ""}{verdicts[report.status]}</h3>
      <p>{report.next_step}</p><span className="small muted">{report.generation?.model || "Comprobación local"} · {dateLabel(report.checked_at, true)}
        {report.confirmations_updated_at && <> · Confirmaciones actualizadas {dateLabel(report.confirmations_updated_at, true)}</>}</span>
    </div></div>;
}

function CasePreparation({ current, data, onRefresh, onSaveCase, notify, health, onStartDraft, practiceProfile }: Omit<Props, "onProfile" | "onGuide"> & { current: Case }) {
  const [checklist, setChecklist] = useState<Checklist | null>(null);
  const [saved, setSaved] = useState<ReadinessReport | null>(null);
  const [confirmed, setConfirmed] = useState<string[]>([]);
  const [consent, setConsent] = useState(false);
  const [loading, setLoading] = useState(true);
  const [reviewing, setReviewing] = useState(false);
  const [uploading, setUploading] = useState("");
  const [fileError, setFileError] = useState({ id: "", message: "" });
  const [loadError, setLoadError] = useState("");
  const [actionError, setActionError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [photo, setPhoto] = useState<{ kind: string; requirementId: string } | null>(null);
  const [moving, setMoving] = useState("");
  const [moveError, setMoveError] = useState("");
  const [recentPhotoId, setRecentPhotoId] = useState("");
  const [openedId, setOpenedId] = useState("");
  const revision = useRef(0);
  const consentTouched = useRef(false);
  const provider = health?.ai.provider;
  const allDocs = data.documents.filter(d => d.case_id === current.id);
  const docs = allDocs.filter(d => !d.omit_from_procedure && !d.draft_source);
  const opened = allDocs.find(d => d.id === openedId);
  const practice = current.procedure_example || current.practice_profile_case || practiceProfile;
  const hasEvidence = docs.some(d => !d.example && (practice || !d.procedure_sample) && Boolean(
    d.text?.trim() || d.scan?.full_name || d.scan?.curp || d.scan?.birth_date || d.scan?.expiry_date));
  const report = saved && confirmed.length === saved.confirmations.length && confirmed.every(id => saved.confirmations.includes(id)) ? saved : null;
  const confirmationUpdate = Boolean(saved && !report);
  const requiresAI = hasEvidence && !confirmationUpdate;
  useEffect(() => {
    const token = ++revision.current;
    setConsent(false); setSaved(null); setLoading(true); setReviewing(false); setLoadError(""); setActionError("");
    Promise.all([api.checklist(current.id), api.readiness(current.id)]).then(([requirements, latest]) => {
      if (token !== revision.current) return;
      setChecklist(requirements); setSaved(latest);
      if (!consentTouched.current && latest) setConfirmed(latest.confirmations);
    }).catch(e => { if (token === revision.current) setLoadError(e.message); })
      .finally(() => { if (token === revision.current) setLoading(false); });
    return () => { revision.current++; };
  }, [current.id, data, attempt]);
  useEffect(() => { setConsent(false); }, [provider]);
  const procedure = checklist?.procedure;
  async function review() {
    if ((requiresAI && !consent) || loading || reviewing || uploading) return;
    const token = revision.current;
    setReviewing(true); setActionError("");
    try { const result = await api.reviewReadiness(current.id, confirmed, requiresAI && consent, confirmationUpdate); if (token === revision.current) setSaved(result); }
    catch (e) { if (token === revision.current) setActionError((e as Error).message); }
    finally { if (token === revision.current) { setReviewing(false); setConsent(false); } }
  }
  async function attach(file: File | undefined, requirement: string) {
    if (!file || uploading || reviewing) return;
    setUploading(requirement); setFileError({ id: "", message: "" });
    let stored = false;
    try { await api.ingestDocument(current.id, file, requirement); stored = true; setSaved(null); setConsent(false); await onRefresh(); }
    catch (e) { setFileError({ id: requirement, message: stored ? "El archivo se guardó. Recarga el expediente para actualizar la lista." : (e as Error).message }); }
    finally { setUploading(""); }
  }
  async function includeFile(id: string, included: boolean) {
    if (loading || reviewing || moving || uploading) return;
    setMoving(id); setMoveError("");
    let stored = false;
    try {
      await api.setProcedureDocumentIncluded(current.id, id, included);
      stored = true; setSaved(null); setConsent(false);
      await onRefresh();
    } catch (e) {
      setMoveError(stored ? "El cambio se guardó. Recarga el expediente para ver los documentos actuales." : (e as Error).message);
    } finally { setMoving(""); }
  }
  if (loadError) return <p className="form-error" role="alert">{loadError} <button className="text-button" onClick={() => setAttempt(a => a + 1)}>Reintentar</button></p>;
  if (!checklist || !procedure) return <p role="status">Cargando requisitos y última revisión…</p>;
  const busy = loading || reviewing || !!uploading || !!moving;
  const providerLabel = aiProviderLabel(provider);
  const otherDocs = allDocs.filter(d => !d.omit_from_procedure && (d.draft_source || (!checklist.items.some(item => item.document_ids.includes(d.id) || d.requirement_id === item.id)
    && !report?.items.some(item => item.document_ids.includes(d.id)))));
  const apart = allDocs.filter(d => d.omit_from_procedure);
  const firstOptional = checklist.items.find(item => !item.required)?.id;
  return <>
    {practice && <div className="procedure-example-note"><BookOpen size={20} aria-hidden="true" /><div><strong>Expediente de práctica</strong><p>{current.context} {practiceProfile ? "La revisión simula este trámite con datos ficticios." : "Usa «Preparar este trámite» para tus documentos personales."}</p></div></div>}
    <PreparationSummary checklist={checklist} report={report} confirmed={confirmed} />
    <PhotoReceipt document={docs.find(d => d.id === recentPhotoId) || null} onOpen={d => setOpenedId(d.id)} />
    {procedure.confirmations?.length ? <fieldset className="procedure-declarations" disabled={busy}><legend>Antes de solicitar la copia</legend>
      <p>Marca lo que ya tienes. Estas respuestas las confirmas tú.</p>
      {procedure.confirmations.map(c => <label key={c.id}><input id={`preparacion-${c.id}`} type="checkbox" checked={confirmed.includes(c.id)} onChange={e => {
        const checked = e.target.checked;
        consentTouched.current = true; setConsent(false); setConfirmed(previous => checked ? [...previous, c.id] : previous.filter(id => id !== c.id));
      }} />{c.label}{report && <small>{confirmed.includes(c.id) ? "Confirmado" : "Falta confirmar"}</small>}</label>)}</fieldset> : null}
    <h3 className="workflow-subheading">Documentos del trámite</h3>
    <div className="checklist-items">{checklist.items.map(item => {
      const reviewed = report?.items.find(r => r.id === item.id);
      const files = docs.filter(d => reviewed?.document_ids.includes(d.id) || (d.requirement_id
        ? d.requirement_id === item.id : item.document_ids.includes(d.id)));
      const scanned = files.length === 1 && item.status === "provided" && files[0].scan?.readable;
      const pendingLabel = scanned ? "Sin diferencias detectadas" : files.length ? "Adjunto · por cotejar" : "Sin documento";
      const label = reviewed ? reviewed.status === "missing" && !item.required ? "Sin adjuntar" : itemLabels[reviewed.status] : pendingLabel;
      const tone = reviewed ? (reviewed.status === "ok" ? "clear" : reviewed.status === "issue" ? "warning" : "pending") : scanned ? "clear" : "pending";
      return <Fragment key={item.id}>{item.id === firstOptional && <div className="procedure-optional-title"><span>Apoyos opcionales</span></div>}
        <article className="checklist-item" id={`preparacion-${item.id}`} tabIndex={-1} aria-label={item.label}><div className="checklist-item-main">
        <span className={`review-badge ${tone}`}>{label}</span><h3>{item.label} <small>{item.required ? "Requerido" : "Opcional"}</small></h3>
        <p>{reviewed?.status === "missing" && !item.required ? item.description : reviewed?.detail || item.description}</p><div className="attached-documents">{files.map(d => <div className="procedure-file-row" key={d.id}>
          <button className="text-button" onClick={() => setOpenedId(d.id)}>{d.name}</button>
          <button className="text-button file-reassign" disabled={busy} aria-label={`Apartar de la revisión ${d.name}`} onClick={() => void includeFile(d.id, false)}>Apartar de la revisión</button>
        </div>)}</div>
        {!!reviewed?.evidence?.length && <details className="procedure-evidence"><summary>Ver evidencia</summary>{reviewed.evidence.map((e, index) =>
          <blockquote key={index}>«{e.quote}»<cite>{docs.find(d => d.id === e.document_id)?.name}</cite></blockquote>)}</details>}
        {procedure.id === "queja-profeco" && item.id === "solicitud" && <div className="draft-next-step"><button className="text-button" disabled={busy} onClick={() => onStartDraft(current.id)}>Redactar relato en Borradores</button>
          <p className="small muted">Puedes usar el relato revisado al llenar el formato oficial.</p>
          {current.procedure_example && <div><a className="text-button" href="/ejemplos/queja-cafetera.pdf" download>Descargar solicitud de práctica completada (PDF)</a>
            <p className="small muted">Súbela a este requisito y vuelve a revisar el expediente de la cafetera.</p></div>}
          <a className="text-button" href={procedure.sources[0].url} target="_blank" rel="noreferrer">Ver formato e indicaciones de PROFECO <ExternalLink size={14} /></a>
        </div>}
        {current.procedure_example && procedure.id === "curp-correccion" && item.id === "identificacion" &&
          <PracticeIdentityExample caseId={current.id} onRefresh={onRefresh} disabled={busy} />}
        {fileError.id === item.id && <p className="form-error" role="alert">{fileError.message}</p>}</div>
        <div className="procedure-file-actions"><button className="button secondary" disabled={busy} onClick={() => setPhoto({ kind: procedure.requirements.find(r => r.id === item.id)?.accepted_kinds[0] || "other", requirementId: item.id })}><Camera size={16} /> Añadir foto</button>
          <label className="button secondary file-button"><FileUp size={15} />{uploading === item.id ? "Leyendo archivo…" : "Subir archivo"}
            <input type="file" aria-label={`Subir archivo para ${item.label}`} disabled={busy} accept=".pdf,.docx,.txt" onChange={e => {
              const file = e.target.files?.[0]; e.target.value = ""; void attach(file, item.id);
            }} /></label></div></article></Fragment>;
    })}</div>
    {!!otherDocs.length && <div className="attached-documents procedure-ungrouped"><strong>Otros archivos del expediente</strong>{otherDocs.map(d =>
      <div className="procedure-file-row" key={d.id}><button className="text-button" onClick={() => setOpenedId(d.id)}><Files size={15} />{d.name}</button>
        {d.draft_source ? <small>Escrito de apoyo</small> : !d.example && (practice || !d.procedure_sample) &&
          <button className="text-button file-reassign" disabled={busy} aria-label={`Apartar de la revisión ${d.name}`} onClick={() => void includeFile(d.id, false)}>Apartar de la revisión</button>}</div>)}</div>}
    {!!apart.length && <section className="procedure-aside" aria-label="Archivos apartados"><h3>Archivos apartados</h3>
      <p>Se guardan en Documentos. Puedes volver a incluirlos en el cotejo.</p>
      {apart.map(d => <div className="procedure-file-row" key={d.id}><button className="text-button" onClick={() => setOpenedId(d.id)}>{d.name}</button>
        <button className="text-button file-reassign" disabled={busy} aria-label={`Volver a incluir ${d.name}`} onClick={() => void includeFile(d.id, true)}>Volver a incluir</button></div>)}</section>}
    {moveError && <p className="form-error" role="alert">{moveError}</p>}
    <section className="procedure-review" id="preparacion-revision" tabIndex={-1} aria-label="Revisión del trámite"><h3><ClipboardCheck size={22} /> Revisión del trámite</h3>
      {report && <ReadinessVerdict report={report} />}
      {!!report?.excluded_samples && <p className="example-note">Se excluyeron {report.excluded_samples} archivos de muestra. Añade tus propios documentos para revisar este trámite.</p>}
      <p>{confirmationUpdate ? "Tus documentos ya están revisados. Actualiza las confirmaciones para ver si estás listo." : hasEvidence ? "Comprueba los archivos juntos para saber qué coincide y qué te falta." : "Puedes comprobar los requisitos pendientes con los datos disponibles. Esta comprobación es local."}</p>
      {requiresAI && <label className="consent-field"><input type="checkbox" disabled={busy || !isKnownAI(provider)} checked={consent} onChange={e => setConsent(e.target.checked)} />
        <span>Autorizo enviar a {providerLabel} los extractos de estos documentos y los datos del titular para revisar el trámite.</span></label>}
      {requiresAI && !isKnownAI(provider) && <p className="small muted">Revisa el proveedor de IA en Configuración.</p>}
      <button className="button primary" disabled={busy || (requiresAI && (!consent || !isKnownAI(provider)))} onClick={() => void review()}>
        {reviewing ? <LoaderCircle className="is-spinning" size={17} /> : <Check size={17} />}{reviewing ? "Revisando el trámite…" : confirmationUpdate ? "Actualizar confirmaciones" : hasEvidence ? "Revisar con IA" : "Comprobar preparación"}</button>
      {actionError && <p className="form-error" role="alert">{actionError}</p>}
      <p className="small muted">La revisión orienta tu preparación. La autoridad decide si acepta el trámite.</p>
    </section>
    <details className="procedure-official"><summary><FolderOpen size={17} /> Pasos y fuentes oficiales</summary>
      <p>{procedure.scope}</p><ol className="procedure-steps">{procedure.steps.map(step => <li key={step}>{step}</li>)}</ol>
      <div className="official-links">{procedure.sources.map(s => <a key={s.url} href={s.url} target="_blank" rel="noreferrer">{s.title}<ExternalLink size={14} /></a>)}</div></details>
    <label className="field case-progress">Estado que tú asignas al expediente<select value={current.status} disabled={busy} onChange={async e => {
      try { await onSaveCase({ ...current, status: e.target.value as Case["status"] }); } catch (err) { notify((err as Error).message); }
    }}><option>En preparación</option><option>En revisión</option><option>Completado</option></select></label>
    {photo && <PhotoUpload cases={[current]} initialCase={current.id} initialKind={photo.kind} requirementId={photo.requirementId} onClose={() => setPhoto(null)} onSaved={async d => {
      await onRefresh(); setRecentPhotoId(d.id);
    }} health={health} />}
    {opened && <DocumentReviewDialog key={opened.id} document={opened} onClose={() => setOpenedId("")} onSaved={onRefresh} health={health} />}
  </>;
}

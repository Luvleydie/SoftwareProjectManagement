import { useEffect, useRef, useState } from "react";
import VectorIndexPanel from "./VectorIndexPanel";
import CaseTasksPanel from "./CaseTasksPanel";
import DraftFields from "./DraftFields";
import { fileFormat, isPracticeFile } from "./DocumentOriginal";
import ExampleDocuments from "./ExampleDocuments";
import PhotoExampleShelf from "./PhotoExampleShelf";
import type { FileTab } from "./DocumentFileDialog";
import DocumentReviewBadge, { PhotoReceipt, reviewResult, type ReviewGroup } from "./DocumentReviewBadge";
import {
  BookOpen,
  CalendarDays,
  Check,
  Download,
  FilePenLine,
  FileText,
  FolderOpen,
  MapPin,
  Plus,
  Trash2,
  Upload,
  X,
  LoaderCircle,
  History,
  RotateCcw,
  Camera,
} from "lucide-react";
import type {
  Case,
  Document as PrivateDocument,
  Draft,
  DraftInput,
  ServiceHealth,
  Workspace,
} from "./types";
import {
  dateLabel,
  DISCLAIMER,
  downloadText,
  id,
  normalizeSearch,
} from "./domain";
import { ContextChips, Empty, Modal, Notice, SearchField } from "./components";
import { api, API_MODE } from "./api";
import ServiceStatus from "./ServiceStatus";
import { DocumentReviewDialog, PhotoUpload } from "./AccountWorkflows";
import { aiProviderLabel, isCloudAI, isKnownAI } from "./aiProvider";

export function CasesView({
  data,
  initialTasksCaseId,
  search,
  setSearch,
  onCreate,
  onEdit,
  onAsk,
  onOpenFiles,
  onOpenExample,
}: {
  data: Workspace;
  initialTasksCaseId?: string;
  search: string;
  setSearch: (s: string) => void;
  onCreate: () => void;
  onEdit: (c: Case) => void;
  onAsk: (c: Case) => void;
  onOpenFiles: (caseId: string) => void;
  onOpenExample: (procedureId: string) => Promise<void>;
}) {
  const [filter, setFilter] = useState("Todos");
  const [example, setExample] = useState("curp-correccion");
  const [opening, setOpening] = useState(false);
  const [error, setError] = useState("");
  const [tasksCase, setTasksCase] = useState<Case | null>(() => data.cases.find(c => c.id === initialTasksCaseId) || null);
  const query = normalizeSearch(search);
  const cases = data.cases.filter(
    (c) =>
      (filter === "Todos" || c.status === filter) &&
      normalizeSearch(`${c.name} ${c.locality} ${c.matter}`).includes(query),
  );
  return (
    <>
      {API_MODE && <form className="case-practice-picker" onSubmit={async event => {
        event.preventDefault();
        if (opening) return;
        setError(""); setOpening(true);
        try { await onOpenExample(example); }
        catch (cause) { setError((cause as Error).message); }
        finally { setOpening(false); }
      }}>
        <div><h2>Expedientes de práctica</h2><p>Abre un caso con documentos ficticios ya adjuntos.</p></div>
        <label className="field">Trámite de ejemplo
          <select value={example} disabled={opening} onChange={e => setExample(e.target.value)}>
            <option value="curp-correccion">Corrección de CURP</option>
            <option value="acta-nacimiento">Copia de acta de nacimiento</option>
            <option value="queja-profeco">Queja ante PROFECO</option>
          </select>
        </label>
        <button className="button secondary" disabled={opening}><FolderOpen size={16} /> {opening ? "Abriendo…" : "Abrir ejemplo"}</button>
        {error && <p role="alert" className="form-error">{error}</p>}
      </form>}
      <div className="view-toolbar">
        <SearchField
          value={search}
          onChange={setSearch}
          placeholder="Buscar expedientes…"
        />
        <select
          aria-label="Filtrar expedientes por estado"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
        >
          {["Todos", "En preparación", "En revisión", "Completado"].map((x) => (
            <option key={x}>{x}</option>
          ))}
        </select>
      </div>
      {cases.length ? (
        <div className="case-cards">
          {cases.map((c, i) => (
            <article className="event-card" key={c.id}>
              <div className="section-heading">
                <span className={`case-icon tone-${i % 3}`}>
                  <FolderOpen size={23} />
                </span>
                <span
                  className={`status ${c.status === "En revisión" ? "amber" : c.status === "Completado" ? "green" : "blue"}`}
                >
                  {c.status}
                </span>
              </div>
              <h2>{c.name}</h2>
              <div className="event-meta">
                <span>
                  <MapPin size={15} />
                  {c.locality}, {c.region}
                </span>
                <span>
                  <CalendarDays size={15} />
                  {dateLabel(c.date, true)}
                </span>
              </div>
              <p className="event-context">
                {c.context ||
                  "Añade el contexto de tu consulta o trámite."}
              </p>
              <div className="event-counts">
                <button type="button" className="text-button case-file-link" onClick={() => onOpenFiles(c.id)}>
                  <FileText size={15} /> Ver documentos ({data.documents.filter(d => d.case_id === c.id).length})
                </button><span>·</span>
                {data.drafts.filter((d) => d.case_id === c.id).length}{" "}
                borradores
              </div>
              <div className="event-actions">
                <button className="button secondary" onClick={() => onEdit(c)}>
                  Editar expediente
                </button>
                <button className="button primary" onClick={() => onAsk(c)}>
                  Consultar
                </button>
                {API_MODE && <button className="text-button" onClick={() => setTasksCase(c)}>Pendientes</button>}
              </div>
            </article>
          ))}
        </div>
      ) : (
        <Empty
          title={
            data.cases.length ? "Ningún expediente coincide" : "Tu primer expediente empieza aquí"
          }
          description={
            data.cases.length
              ? "Prueba con otro nombre, localidad o estado del expediente."
              : "Crea un expediente para mantener juntos su contexto, documentos y consultas."
          }
          action={
            data.cases.length ? <button className="button secondary" onClick={() => { setSearch(""); setFilter("Todos"); }}>Limpiar filtros</button> : <button className="button primary" onClick={onCreate}>
              <Plus size={17} /> Crear expediente
            </button>
          }
        />
      )}
      {tasksCase && <Modal title={tasksCase.name} onClose={() => setTasksCase(null)} wide><CaseTasksPanel key={tasksCase.id} caseId={tasksCase.id} /></Modal>}
    </>
  );
}

const documentFilters: { value: ReviewGroup | "all"; label: string }[] = [
  { value: "all", label: "Todos" },
  { value: "attention", label: "Con observaciones" },
  { value: "unread", label: "Por leer" },
  { value: "clear", label: "Sin diferencias" },
  { value: "text", label: "Archivos de texto" },
];

export function DocumentsView({
  data,
  initialDocumentId,
  onChatExamples,
  onProcedures,
  onCreateCase,
  onImported,
  onSave,
  onDelete,
  notify,
  caseFilter,
  setCaseFilter,
  onRefresh,
  health,
}: {
  data: Workspace;
  initialDocumentId?: string;
  onChatExamples: () => void;
  onProcedures: (caseId?: string) => void;
  onCreateCase: () => void;
  onImported: (d: PrivateDocument) => void;
  onSave: (d: PrivateDocument) => Promise<void>;
  onDelete: (d: PrivateDocument) => void;
  notify: (s: string) => void;
  caseFilter: string;
  setCaseFilter: (s: string) => void;
  onRefresh: () => Promise<void>;
  health: ServiceHealth | null;
}) {
  const [search, setSearch] = useState("");
  const [opened, setOpened] = useState<PrivateDocument | null>(() => data.documents.find(d => d.id === initialDocumentId) || null);
  const [fileTab, setFileTab] = useState<FileTab>("original");
  const [busy, setBusy] = useState(false);
  const [photoUpload, setPhotoUpload] = useState<{ file?: File } | null>(null);
  const [recentPhotoId, setRecentPhotoId] = useState("");
  const [examples, setExamples] = useState(false);
  const [chosenCase, setChosenCase] = useState(caseFilter);
  const uploadCase = caseFilter || data.cases.find(c => c.id === chosenCase)?.id || data.cases[0]?.id || "";
  const [reviewFilter, setReviewFilter] = useState<ReviewGroup | "all">("all");
  const input = useRef<HTMLInputElement>(null);
  const query = normalizeSearch(search);
  const caseNames = new Map(data.cases.map(item => [item.id, item.name]));
  const matches = data.documents
    .filter(d => (!caseFilter || d.case_id === caseFilter) &&
      normalizeSearch(`${d.name} ${caseNames.get(d.case_id) || ""}`).includes(query))
    .map(doc => ({ doc, group: reviewResult(doc).group }));
  const documents = matches.filter(({ group }) => reviewFilter === "all" || group === reviewFilter);
  function chooseUploadCase(caseId: string) {
    setRecentPhotoId("");
    setChosenCase(caseId);
    if (caseFilter) setCaseFilter(caseId);
  }
  function clearFilters() {
    setSearch("");
    setReviewFilter("all");
    setCaseFilter("");
  }
  function showNewText(name: string) {
    if (!normalizeSearch(name).includes(query)) setSearch("");
    if (reviewFilter !== "text") setReviewFilter("all");
  }
  async function upload(file?: File) {
    if (!file || busy) return;
    if (!uploadCase) {
      notify("Selecciona un expediente para el documento.");
      return;
    }
    if (file.type.startsWith("image/") && API_MODE) {
      setPhotoUpload({ file });
      return;
    }
    const extension = file.name.toLowerCase().split(".").pop();
    if (!["txt", "pdf", "docx"].includes(extension || "")) {
      notify("Selecciona TXT, PDF o DOCX. Para imágenes utiliza Fotografiar documento.");
      return;
    }
    if (!API_MODE && extension !== "txt") {
      notify("La importación de PDF y DOCX requiere la aplicación con cuentas.");
      return;
    }
    const limit = extension === "txt" ? 1 : 6;
    if (file.size > limit * 1024 * 1024) {
      notify(`El archivo supera el límite de ${limit} MB.`);
      return;
    }
    setBusy(true);
    try {
      if (extension !== "txt") {
        const imported = await api.ingestDocument(uploadCase, file);
        onImported(imported.workspace_document);
        showNewText(imported.workspace_document.name);
        setOpened(imported.workspace_document);
        setFileTab("original");
        notify("Documento incorporado al expediente.");
        return;
      }
      const text = new TextDecoder("utf-8", { fatal: true }).decode(
        await file.arrayBuffer(),
      );
      if (!text.trim() || /[\x00-\x08\x0E-\x1F]/.test(text))
        throw new Error("Se necesita un archivo de texto UTF-8 legible.");
      await onSave({
        id: id(),
        name: file.name,
        case_id: uploadCase,
        size: file.size,
        text,
        created_at: new Date().toISOString(),
      });
      showNewText(file.name);
      notify("Documento incorporado al expediente.");
    } catch (e) {
      notify(
        e instanceof TypeError
          ? "No se pudo leer el archivo. Guarda una copia TXT con codificación UTF-8."
          : (e as Error).message,
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      {data.cases.length === 0 ? <Empty
        title="Abre tu primer expediente"
        description="Guarda allí las fotos y archivos de tu trámite."
        action={<button className="button primary" onClick={onCreateCase}><Plus size={17} /> Crear expediente</button>}
      /> : <div
        className="upload-panel"
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => {
          e.preventDefault();
          if (busy) return;
          if (e.dataTransfer.files.length > 1) {
            notify("Elige un archivo a la vez para confirmar en qué expediente se guarda.");
            return;
          }
          void upload(e.dataTransfer.files[0]);
        }}
      >
        <span className="upload-icon">
          <Upload size={25} />
        </span>
        <div>
          <h2>Añadir al expediente</h2>
          <p>{API_MODE ? "Arrastra una foto o un archivo aquí, o selecciónalo desde tu equipo." : "Arrastra un archivo TXT o selecciónalo desde tu equipo."}</p>
          <span className="muted small">
            {API_MODE ? "Fotos JPG, PNG y WebP · TXT UTF-8 hasta 1 MB · PDF y DOCX hasta 6 MB" : "TXT UTF-8 hasta 1 MB"}
          </span>
          {API_MODE && <p className="small muted">¿El PDF es un escaneo? Fotografía sus páginas para leerlas con IA.</p>}
        </div>
        <div className="upload-controls">
          <select
            aria-label="Expediente para el documento"
            value={uploadCase}
            disabled={busy}
            onChange={(e) => chooseUploadCase(e.target.value)}
          >
            {data.cases.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
          <button
            className="button primary"
            disabled={busy || !uploadCase}
            onClick={() => input.current?.click()}
          >
            <Plus size={16} />
            {busy ? "Importando…" : "Subir documento"}
          </button>
          {API_MODE && <button className="button secondary" disabled={busy || !uploadCase} onClick={() => setPhotoUpload({})}><Camera size={17} /> Fotografiar documento</button>}
        </div>
        <input
          ref={input}
          type="file"
          accept={API_MODE ? ".txt,.pdf,.docx,text/plain,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,image/jpeg,image/png,image/webp" : ".txt,text/plain"}
          className="visually-hidden"
          aria-label={API_MODE ? "Seleccionar foto, TXT, PDF o DOCX" : "Seleccionar archivo TXT"}
          onChange={e => {
            const file = e.currentTarget.files?.[0];
            e.currentTarget.value = "";
            void upload(file);
          }}
        />
      </div>}
      <PhotoReceipt document={data.documents.find(doc => doc.id === recentPhotoId && doc.case_id === uploadCase) ?? null} onOpen={setOpened} />
      {data.cases.length > 0 && <section className="document-register" aria-labelledby="document-register-title">
        <div className="file-shelf-heading"><h2 id="document-register-title">Archivo de documentos</h2>
          <div className="file-shelf-links"><span>{documents.length} {documents.length === 1 ? "archivo" : "archivos"}</span>
            {API_MODE && data.cases.some(c => c.id === caseFilter && c.procedure_id) &&
              <button type="button" className="text-button" onClick={() => onProcedures(caseFilter)}>Revisar este trámite</button>}
            {API_MODE && <button type="button" className="text-button" onClick={() => document.getElementById("practice-photos-title")?.focus()}>Ver fotos de ejemplo</button>}
          </div></div>
        <div className="view-toolbar">
          <SearchField
            value={search}
            onChange={setSearch}
            placeholder="Buscar documentos…"
          />
          <select
            aria-label="Filtrar documentos por expediente"
            disabled={busy}
            value={caseFilter}
            onChange={(e) => {
              const caseId = e.target.value;
              if (caseId) setChosenCase(caseId);
              setRecentPhotoId("");
              setCaseFilter(caseId);
            }}
          >
            <option value="">Todos los expedientes</option>
            {data.cases.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </div>
        {data.documents.length > 0 && <fieldset className="review-filters">
          <legend className="visually-hidden">Filtrar por resultado de revisión</legend>
          {documentFilters.map(({ value, label }) => <label key={value}>
            <input type="radio" name="document-review-filter" value={value} checked={reviewFilter === value} onChange={() => setReviewFilter(value)} />
            <span>{label} <b>{value === "all" ? matches.length : matches.filter(item => item.group === value).length}</b></span>
          </label>)}
        </fieldset>}
        <span role="status" className="visually-hidden">{documents.length} {documents.length === 1 ? "documento visible" : "documentos visibles"}</span>
        {documents.length ? (
          <div className="document-list">
            {documents.map(({ doc: d }) => (
              <div className="document-row" key={d.id}>
                <span className="file-type-icon" aria-hidden="true">
                  {fileFormat(d) === "Foto" ? <Camera size={20} /> : <FileText size={20} />}<small>{fileFormat(d)}</small>
                </span>
                <button
                  className="document-title"
                  onClick={() => {
                    setOpened(d);
                    setFileTab("original");
                  }}
                >
                  <span className="document-file-name"><strong>{d.name}</strong>{isPracticeFile(d) && <small className="practice-file-mark">Ejemplo</small>}</span>
                  <span>
                    {caseNames.get(d.case_id)} · {Math.max(1, Math.ceil(d.size / 1024))} KB · {dateLabel(d.created_at)}
                  </span>
                </button>
                <DocumentReviewBadge document={d} />
                <button
                  className="button secondary"
                  onClick={() => {
                    setOpened(d);
                    setFileTab("findings");
                  }}
                >
                  Revisar
                </button>
                <button
                  className="icon-button danger"
                  aria-label={`Eliminar ${d.name}`}
                  onClick={() => onDelete(d)}
                >
                  <Trash2 size={17} />
                </button>
              </div>
            ))}
          </div>
        ) : (
          <Empty
            title={data.documents.length ? "Ningún documento coincide" : "Tu expediente está listo para recibir documentos"}
            description={data.documents.length ? "Cambia el nombre, el expediente o el resultado de revisión." : "Añade la primera foto o archivo desde arriba."}
            action={data.documents.length > 0 && <button className="button secondary" onClick={clearFilters}>Limpiar filtros</button>}
          />
        )}
      </section>}
      {API_MODE && <PhotoExampleShelf busy={busy} onPractice={() => setExamples(true)}
        onProcedures={() => onProcedures()} onChatExamples={onChatExamples} />}
      {uploadCase && <VectorIndexPanel caseId={uploadCase} documents={data.documents} disabled={busy} onBusyChange={setBusy} />}
      {data.cases.length > 0 && <Notice>
        Las fotos se comparan con Mi perfil y otros documentos del expediente. Los avisos necesitan revisión: no acreditan autenticidad ni validez legal.
      </Notice>}
      {photoUpload && <PhotoUpload cases={data.cases} initialCase={uploadCase} initialFile={photoUpload.file} onClose={() => setPhotoUpload(null)} onSaved={async value => { await onRefresh(); chooseUploadCase(value.case_id); setRecentPhotoId(value.id); }} health={health} />}
      {examples && <ExampleDocuments health={health} onClose={() => setExamples(false)} onChanged={async () => {
        if (uploadCase) setChosenCase(uploadCase);
        await onRefresh();
      }} />}
      {opened && <DocumentReviewDialog key={opened.id} document={opened} initialTab={fileTab}
        onClose={() => setOpened(null)} onSaved={async value => { setOpened(value); await onRefresh(); }} health={health} />}
    </>
  );
}

const draftPurposes = [
  { kind: "Solicitud de aclaración", procedure: "curp-correccion", purpose: "Explica qué dato cambia entre dos documentos y pide que lo revisen.", facts: "¿Qué dice cada documento y en qué dato difieren?", request: "Solicito que revisen mi segundo apellido con los documentos que aporto.",
    example: "En mi acta, mi segundo apellido aparece como García. En mi constancia dice Garza. Solicito que cotejen los dos documentos y me indiquen cómo corregir la diferencia." },
  { kind: "Solicitud de seguimiento", procedure: "acta-nacimiento", purpose: "Pide el estado de una solicitud que ya tiene folio o comprobante.", facts: "¿Cuándo hiciste la solicitud y qué indica el último comprobante?", request: "Quisiera conocer el estado de mi solicitud y el siguiente paso.",
    example: "El 3 de diciembre pagué la copia de mi acta. Mi comprobante muestra el folio ACT-014 y el portal aún muestra el pago como pendiente. Solicito que revisen el folio y me indiquen cómo descargar la copia." },
  { kind: "Descripción de hechos para queja", procedure: "queja-profeco", purpose: "Ordena lo que ocurrió en una compra y la solución que pides al proveedor.", facts: "¿Qué se ofreció, qué recibiste y qué muestra tu ticket?", request: "Solicito una aclaración del cobro y una respuesta por escrito.",
    example: "Casa Fresno anunció una cafetera en $500. Al pagar, el ticket CF-014 registró $650. Pedí la aclaración en la tienda y sigo esperando respuesta. Solicito la devolución de los $150 de diferencia." },
];

function suggestedDraft(procedure?: string | null) {
  return draftPurposes.find(item => item.procedure === procedure) ?? draftPurposes[0];
}

export function DraftsView({
  data,
  initialDraftId,
  initialCaseId,
  onCreateCase,
  onSave,
  onGenerate,
  onFileVersion,
  onOpenDocument,
  onDelete,
  notify,
  onHistory,
  health,
}: {
  data: Workspace;
  initialDraftId?: string;
  initialCaseId?: string;
  onCreateCase: () => void;
  onSave: (d: Draft) => Promise<Draft>;
  onGenerate: (d: DraftInput) => Promise<Draft>;
  onFileVersion: (d: Draft) => Promise<PrivateDocument>;
  onOpenDocument: (document: PrivateDocument) => void;
  onDelete: (d: Draft) => void;
  notify: (s: string) => void;
  onHistory: (id: string) => Promise<Draft[]>;
  health: ServiceHealth | null;
}) {
  const initialCase = data.cases.find(c => c.id === initialCaseId);
  const [create, setCreate] = useState(!!initialCase);
  const [opened, setOpened] = useState<Draft | null>(() => data.drafts.find(d => d.id === initialDraftId) || null);
  const [caseId, setCaseId] = useState(initialCase?.id || data.cases[0]?.id || "");
  const [kind, setKind] = useState(suggestedDraft(initialCase?.procedure_id).kind);
  const [parties, setParties] = useState("");
  const [terms, setTerms] = useState("");
  const [requestText, setRequestText] = useState("");
  const [filterCase, setFilterCase] = useState("");
  const [search, setSearch] = useState("");
  const [confirmDiscard, setConfirmDiscard] = useState(false);
  const editor = useRef<HTMLTextAreaElement>(null);
  const purpose = draftPurposes.find(item => item.kind === kind) ?? draftPurposes[0];
  const normalizedSearch = normalizeSearch(search.trim());
  const visibleDrafts = data.drafts.filter(d => (!filterCase || filterCase === d.case_id)
    && normalizeSearch(d.title + " " + d.text).includes(normalizedSearch))
    .sort((a, b) => b.updated_at.localeCompare(a.updated_at));
  const savedText = data.drafts.find(d => d.id === opened?.id)?.text;
  const dirty = !!opened && savedText !== undefined && opened.text !== savedText;
  const pendingFields = Array.from((opened?.text ?? "").matchAll(/\[PENDIENTE\s*:([^\]]+)\]/gi));
  const filedCopy = opened && data.documents.find(d => d.draft_source?.id === opened.id && d.draft_source.version === opened.version);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [mode, setMode] = useState<"ai" | "template">("template");
  const [consent, setConsent] = useState(false);
  const provider = health?.ai.provider;
  const cloudDraft = isCloudAI(provider) && mode === "ai";
  const providerReady = isKnownAI(provider);
  useEffect(() => { setConsent(false); }, [provider, caseId, create, mode]);
  const [versions, setVersions] = useState<Draft[] | null>(null);
  const [historyBusy, setHistoryBusy] = useState(false);
  const historyRequest = useRef(0);
  const [preview, setPreview] = useState<Draft | null>(null);
  useEffect(() => {
    if (!dirty) return;
    const warn = (event: BeforeUnloadEvent) => { event.preventDefault(); event.returnValue = ""; };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);
  function chooseCase(id: string) {
    setCaseId(id);
    const selected = data.cases.find(c => c.id === id);
    setKind(suggestedDraft(selected?.procedure_id).kind);
  }
  function startDraft() {
    chooseCase(filterCase || data.cases[0]?.id || "");
    setParties(""); setTerms(""); setRequestText(""); setMode("template"); setConsent(false);
    setError(""); setCreate(true);
  }
  function closeEditor() {
    historyRequest.current++;
    setHistoryBusy(false); setConfirmDiscard(false); setOpened(null);
  }
  function selectNextField() {
    const el = editor.current;
    if (!el || !pendingFields.length) return;
    const next = pendingFields.find(match => match.index >= el.selectionEnd) ?? pendingFields[0];
    el.focus(); el.setSelectionRange(next.index, next.index + next[0].length);
  }
  useEffect(() => {
    if (!data.cases.some((c) => c.id === caseId)) setCaseId(data.cases[0]?.id ?? "");
  }, [data.cases, caseId]);
  async function showHistory() {
    if (!opened) return;
    const request = ++historyRequest.current;
    setHistoryBusy(true); setError("");
    try {
      const result = await onHistory(opened.id);
      if (historyRequest.current === request) setVersions(result);
    } catch (e) { if (historyRequest.current === request) setError((e as Error).message); }
    finally { if (historyRequest.current === request) setHistoryBusy(false); }
  }
  async function generate() {
    if (busy || !caseId || (mode === "ai" && !providerReady) || (cloudDraft && !consent)) return;
    setBusy(true);
    setError("");
    try {
      const draft = await onGenerate({ case_id: caseId, kind, parties, terms, request_text: requestText, mode, consent });
      setCreate(false);
      setOpened(draft);
      setVersions(null); setPreview(null);
      setConfirmDiscard(false);
      notify(draft.generation ? "Borrador generado por IA y guardado." : "Borrador creado. Ya puedes editarlo.");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function save(value: Draft) {
    setBusy(true);
    setError("");
    try {
      const saved = await onSave(value);
      setOpened(saved);
      setConfirmDiscard(false);
      setVersions(null); setPreview(null);
      setCreate(false);
      notify("Versión guardada.");
    } catch (e) {
      setError((e as Error).message);
      notify((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function fileVersion() {
    if (!opened || dirty || busy) return;
    setError(""); setBusy(true);
    try {
      await onFileVersion(opened);
      notify("Copia guardada en los documentos del expediente.");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      {data.drafts.length > 0 && <p className="draft-purpose">Usa un borrador para pedir una aclaración, dar seguimiento a un trámite o preparar una queja. Solo tú decides cuándo compartir el escrito.</p>}
      {data.drafts.length > 0 && <div className="view-toolbar draft-toolbar">
        <SearchField value={search} onChange={setSearch} placeholder="Buscar en mis borradores…" />
        <select aria-label="Filtrar borradores por expediente" value={filterCase} onChange={e => setFilterCase(e.target.value)}>
          <option value="">Todos los expedientes</option>
          {data.cases.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
        <button
          className="button primary"
          disabled={!data.cases.length}
          onClick={startDraft}
        >
          <Plus size={17} /> Nuevo borrador
        </button>
      </div>}
      {visibleDrafts.length ? (
        <div className="case-cards">
          {visibleDrafts.map((d) => (
            <article className="event-card draft-card" key={d.id}>
              <div className="section-heading">
                <span className="case-icon">
                  <FilePenLine size={22} />
                </span>
                <span className="status amber">Preliminar · v{d.version}</span>
              </div>
              <h2>{d.title}</h2>
              <p className="muted small">
                {data.cases.find((c) => c.id === d.case_id)?.name}
              </p>
              <p className="draft-excerpt">{d.text.split(/\r?\n/).find(line => line.trim().length > 45 && !line.startsWith("BORRADOR") && !line.startsWith("[PENDIENTE"))?.slice(0, 180) || d.kind}</p>
              <p className="small muted">Actualizado el {dateLabel(d.updated_at)}</p>
              {d.generation && <p className="small muted">IA · {d.generation.model}</p>}
              <div className="event-actions">
                <button
                  className="button primary"
                  onClick={() => { setError(""); setVersions(null); setPreview(null); setOpened({ ...d }); }}
                >
                  Abrir editor
                </button>
                <button
                  className="icon-button danger"
                  aria-label={`Eliminar ${d.title}`}
                  onClick={() => onDelete(d)}
                >
                  <Trash2 size={17} />
                </button>
              </div>
            </article>
          ))}
        </div>
      ) : data.drafts.length ? (
        <Empty title="No encontramos ese borrador" description="Prueba otro nombre o expediente." action={<button className="button secondary" onClick={() => { setSearch(""); setFilterCase(""); }}>Limpiar filtros</button>} />
      ) : (
        <section className="draft-jacket" aria-labelledby="first-draft-heading">
          <div className="draft-paper">
            <h2 id="first-draft-heading"><span>Tu primer</span> borrador</h2>
            <p>Prepara una aclaración, un seguimiento o una queja. Puedes corregir el texto, recuperar versiones y descargarlo cuando quieras compartirlo.</p>
            {data.cases.length ? <button className="button primary" onClick={startDraft}><FilePenLine size={17} /> Nuevo borrador</button>
              : <button className="button primary" onClick={onCreateCase}><FolderOpen size={17} /> Crear expediente</button>}
          </div>
          <div className="draft-keyart" aria-hidden="true"><img src="/series/kim-wexler-s6.jpg" alt="" /></div>
        </section>
      )}
      {create && (
        <Modal
          title="Preparar un borrador"
          onClose={() => { if (!busy) setCreate(false); }}
          wide
        >
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void generate();
            }}
          >
            <p className="form-intro">
              {API_MODE && mode === "ai"
                ? "La IA prepara un escrito con los hechos y la petición que indiques. Podrás editarlo antes de compartirlo."
                : "La plantilla usa tus datos y marca lo que falte para que lo completes en el editor."}
            </p>
            <fieldset className="generation-fields" disabled={busy}>
            <div className="form-grid">
              {API_MODE && <label className="field full">
                Método de preparación
                <select value={mode} onChange={(e) => setMode(e.target.value as "ai" | "template")}>
                  <option value="template">Plantilla editable · sin IA</option>
                  <option value="ai" disabled={!health?.generation_enabled}>Redactar con IA{!health?.generation_enabled ? " · no disponible" : ""}</option>
                </select>
              </label>}
              <label className="field">
                Expediente
                <select
                  required
                  value={caseId}
                  onChange={(e) => chooseCase(e.target.value)}
                >
                  {data.cases.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </label>
              <label className="field">
                Tipo de escrito
                <select value={kind} onChange={(e) => setKind(e.target.value)}>
                  {draftPurposes.map(item => <option key={item.kind}>{item.kind}</option>)}
                </select>
                <span className="small muted">{purpose.purpose}</span>
              </label>
              <details className="draft-writing-example field full">
                <summary>Ver un ejemplo de este escrito</summary>
                <p><strong>Ejemplo ficticio</strong> · {purpose.example}</p>
              </details>
              <label className="field full">
                Quién escribe y a quién va dirigido
                <input
                  maxLength={1000}
                  value={parties}
                  onChange={(e) => setParties(e.target.value)}
                  placeholder="Persona solicitante, proveedor o autoridad"
                />
              </label>
              <label className="field full">
                Hechos y referencias
                <textarea
                  rows={4}
                  maxLength={10000}
                  value={terms}
                  onChange={(e) => setTerms(e.target.value)}
                  placeholder={purpose.facts}
                />
              </label>
              <label className="field full">Qué quieres pedir
                <textarea rows={2} maxLength={2000} value={requestText} onChange={e => setRequestText(e.target.value)} placeholder={purpose.request} />
              </label>
            </div>
            </fieldset>
            {cloudDraft && <label className="consent-field"><input type="checkbox" checked={consent} disabled={busy} onChange={e => setConsent(e.target.checked)} /><span>Autorizo enviar a {aiProviderLabel(provider)} los datos del expediente y de este formulario para redactar el borrador.</span></label>}
            {busy && API_MODE && mode === "ai" && (
              <p className="generation-progress" role="status">La IA está redactando el borrador. Esto puede tardar unos minutos.</p>
            )}
            {error && <p className="form-error" role="alert">{error}</p>}
            <Notice />
            <div className="modal-actions">
              <button
                type="button"
                className="button secondary"
                disabled={busy}
                onClick={() => setCreate(false)}
              >
                Cancelar
              </button>
              <button className="button primary" disabled={busy || (mode === "ai" && !providerReady) || (cloudDraft && !consent)}>
                {busy && <LoaderCircle size={16} className="is-spinning" />}
                {busy ? "Preparando…" : API_MODE && mode === "ai" ? "Generar borrador con IA" : "Crear borrador"}
              </button>
            </div>
          </form>
        </Modal>
      )}
      {opened && (
        <Modal title={opened.title} onClose={() => {
          if (busy) return;
          if (dirty) setConfirmDiscard(true); else closeEditor();
        }} wide>
          <div className="editor-meta">
            <span className="status amber">BORRADOR PRELIMINAR</span>
            <span>
              Versión {opened.version} ·{" "}
              {opened.text !== opened.original_text
                ? "Contiene ediciones del usuario"
                : opened.generation ? `Generado con ${opened.generation.model}` : "Plantilla inicial"}
            </span>
          </div>
          <div className="version-toolbar">
            <button className="text-button" disabled={busy || historyBusy} onClick={() => versions ? setVersions(null) : void showHistory()}>
              <History size={16} /> {historyBusy ? "Cargando versiones…" : versions ? "Ocultar historial" : "Historial de versiones"}
            </button>
            <span className="small muted">Cada guardado conserva la versión anterior.</span>
          </div>
          {versions && <div className="version-panel">
            <div className="version-list" aria-label="Versiones guardadas">
              {versions.map((v) => <button key={v.version} className={preview?.version === v.version ? "selected" : ""} onClick={() => setPreview(v)}>
                Versión {v.version}<span>{dateLabel(v.updated_at, true)}{v.version === opened.version ? " · Actual" : ""}</span>
              </button>)}
            </div>
            {preview && <div className="version-preview">
              <h3>Contenido de la versión {preview.version}</h3>
              <pre>{preview.text}</pre>
              <button className="button secondary" disabled={busy} onClick={() => { setOpened({ ...opened, text: preview.text }); setPreview(null); setVersions(null); notify("Versión cargada en el editor. Guarda para crear una nueva revisión."); }}>
                <RotateCcw size={15} /> Usar este contenido
              </button>
            </div>}
          </div>}
          <DraftFields text={opened.text} fields={pendingFields} disabled={busy}
            onChange={text => setOpened({ ...opened, text })} onNext={selectNextField} />
          <label className="field">
            <span>Contenido editable</span>
            <textarea
              ref={editor}
              className="draft-editor"
              value={opened.text}
              maxLength={100000}
              disabled={busy}
              onChange={(e) => setOpened({ ...opened, text: e.target.value })}
            />
          </label>
          {error && <p className="form-error" role="alert">{error}</p>}
          {dirty && <p className="small" role="status">Tienes cambios sin guardar. Guarda la versión para añadirla a Documentos.</p>}
          {confirmDiscard && <div className="draft-discard" role="alert">
            <strong>¿Cerrar sin guardar tus cambios?</strong>
            <button className="button secondary" onClick={() => setConfirmDiscard(false)}>Seguir editando</button>
            <button className="text-button" onClick={closeEditor}>Descartar cambios</button>
          </div>}
          <div className="draft-file-copy">
            <div><strong>Guardar una copia de apoyo</strong>
              <p className="small muted">{filedCopy ? "Esta versión ya está en los documentos de tu expediente."
                : "Conserva esta versión en Documentos para consultarla o adjuntarla a un chat."}</p>
              {data.cases.find(item => item.id === opened.case_id)?.procedure_id === "queja-profeco" &&
                <p className="small muted">El relato te ayuda a llenar el formato de PROFECO. Adjunta el formato completo en Trámites.</p>}
            </div>
            {filedCopy ? <button type="button" className="text-button" disabled={busy || dirty} onClick={() => onOpenDocument(filedCopy)}>Ver copia en Documentos</button>
              : <button type="button" className="button secondary" disabled={busy || dirty} onClick={() => void fileVersion()}>Añadir a mis documentos</button>}
          </div>
          <div className="modal-actions">
            <button
              className="button secondary"
              onClick={() =>
                downloadText(
                  `${opened.title}.txt`,
                  `${opened.text}${opened.generation ? `\n\nModelo: ${opened.generation.model} (${opened.generation.provider}).` : ""}${opened.text.includes(DISCLAIMER) ? "" : "\n\n" + DISCLAIMER}`,
                )
              }
            >
              <Download size={16} /> Exportar TXT
            </button>
            <button
              className="button primary"
              disabled={busy || historyBusy || !dirty || !opened.text.trim()}
              onClick={() =>
                void save({
                  ...opened,
                  version: opened.version + 1,
                  updated_at: new Date().toISOString(),
                })
              }
            >
              <Check size={16} /> Guardar versión
            </button>
          </div>
        </Modal>
      )}
    </>
  );
}

export { MexicoSourcesView as SourcesView } from "./AccountWorkflows";

export function SettingsView({
  demo,
  onReset,
  onLogout,
  health,
  healthError,
  healthLoading,
  onRefreshHealth,
  onExport,
}: {
  demo: boolean;
  onReset: () => void;
  onLogout: () => void;
  health: ServiceHealth | null;
  healthError: string;
  healthLoading: boolean;
  onRefreshHealth: () => Promise<void>;
  onExport: () => Promise<void>;
}) {
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState("");
  return (
    <div className="settings-content">
      <section className="settings-section">
        <h2>Tu espacio y tus datos</h2>
        <p>
          {demo
            ? "Estás en una demostración. Los datos y archivos que añadas permanecen en la memoria de esta pestaña y se descartan al recargar; puedes exportarlos antes. No se envían a un modelo de IA."
            : `Tus datos se guardan en esta instalación y se vinculan a tu cuenta. Puedes buscar fragmentos y preparar plantillas sin IA. ${isCloudAI(health?.ai.provider) ? `Las consultas, los borradores con IA y las fotos que autorices se envían a ${aiProviderLabel(health?.ai.provider)} en la nube.` : "Comprueba la conexión para identificar el proveedor de IA antes de enviar documentos."}`}
        </p>
        <div className="settings-row">
          <div>
            <h3>Exportar mi información</h3>
            <p>
              Descarga perfil, expedientes, textos, consultas e historial en JSON. Las fotos se abren individualmente desde Documentos.
            </p>
          </div>
          <button
            className="button secondary"
            disabled={exporting}
            onClick={async () => {
              setExporting(true); setExportError("");
              try { await onExport(); } catch (e) { setExportError((e as Error).message); }
              finally { setExporting(false); }
            }}
          >
            <Download size={16} /> {exporting ? "Exportando…" : "Exportar datos"}
          </button>
        </div>
        {exportError && <p className="form-error" role="alert">{exportError}</p>}
        {demo ? (
          <div className="settings-row">
            <div>
              <h3>Limpiar demostración</h3>
              <p>
                Elimina todos los datos de esta pestaña y comienza un espacio
                vacío.
              </p>
            </div>
            <button className="button secondary danger" onClick={onReset}>
              <Trash2 size={16} /> Limpiar espacio
            </button>
          </div>
        ) : (
          <div className="settings-row">
            <div>
              <h3>Sesión actual</h3>
              <p>Cierra el acceso desde este navegador.</p>
            </div>
            <button className="button secondary" onClick={onLogout}>
              Cerrar sesión
            </button>
          </div>
        )}
      </section>
      {!demo && <ServiceStatus health={health} error={healthError} loading={healthLoading} onRefresh={onRefreshHealth} />}
      <section className="settings-section manual-download">
        <div><h2>Manual de usuario</h2><p>Pasos y capturas para usar tu expediente.</p></div>
        <div className="manual-links"><a className="button primary" href="/manual/Manual-de-usuario-Better-Call-Saul.pdf" target="_blank" rel="noreferrer"><BookOpen size={17} /> Abrir manual</a><a className="button secondary" href="/manual/Manual-de-usuario-Better-Call-Saul.docx" download><Download size={17} /> Word</a></div>
      </section>
      <details className="settings-section">
        <summary>Funciones y límites</summary>
        <div className="capability-list">
          <span>
            <Check size={17} /> Expedientes, fotos, TXT, PDF, DOCX y borradores con historial
          </span>
          <span>
            <Check size={17} /> Consulta de fragmentos y contexto visible
          </span>
          <span>
            {demo || !health?.ai.available ? <X size={17} /> : <Check size={17} />}
            {demo ? "Demostración sin generación de IA" : `IA con ${aiProviderLabel(health?.ai.provider)}: ${health?.ai.available ? health.ai.model : "pendiente de conexión"}`}
          </span>
          <span>
            <Check size={17} /> Catálogo inicial de México con enlaces oficiales
          </span>
          <span>
            <Check size={17} /> Lectura de fotos y comparación de datos; extracción local de texto PDF y DOCX
          </span>
          <span>
            <X size={17} /> MFA, recuperación de cuenta y administración:
            pendientes
          </span>
        </div>
        <p className="muted small">
          La base de desarrollo no está habilitada para operación con
          información confidencial en producción. El diseño completo sigue en
          los documentos del proyecto.
        </p>
      </details>
      <details className="settings-section">
        <summary>Créditos de las imágenes</summary>
        <p>Fotografías de la serie por <a href="https://www.rasmussenproductions.com/better-call-saul" target="_blank" rel="noreferrer">Matthias Clamer</a> y <a href="https://www.rasmussenproductions.com/better-call-saul-s5" target="_blank" rel="noreferrer">James Minchin</a> para AMC.</p>
        <p><a href="https://www.sonypictures.com/tv/bettercallsaul" target="_blank" rel="noreferrer">Imagen de la sexta temporada de Sony Pictures</a> · <a href="https://en.wikipedia.org/wiki/File:Better_Call_Saul_logo.svg" target="_blank" rel="noreferrer">Ficha del logotipo</a></p>
      </details>
      <Notice />
    </div>
  );
}

export { ContextChips };

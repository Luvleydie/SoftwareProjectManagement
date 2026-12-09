import { useEffect, useMemo, useRef, useState } from "react";
import type { ChatExample, ChatExamplesCatalog, Consultation, ConsultationMode, Document as PrivateDocument, ServiceHealth, Workspace } from "./types";
import { downloadText, id } from "./domain";
import { API_MODE, api } from "./api";
import { aiProviderLabel, isCloudAI, isKnownAI } from "./aiProvider";
import RequestProgress from "./RequestProgress";
import RiskFindings, { consultationText } from "./RiskFindings";
import ChatExamples from "./ChatExamples";
import { Paperclip } from "lucide-react";

type Props = {
  data: Workspace;
  selectedCase: string;
  initialQuestion: string;
  initialThreadId?: string;
  practiceProfile?: boolean;
  onSubmit: (question: string, caseId: string, docs: string[], mode: ConsultationMode, conversationId?: string, consent?: boolean, exampleId?: string) => Promise<Consultation>;
  onUpload: (file: File, caseId: string) => Promise<PrivateDocument>;
  onCreateCase: () => void;
  notify: (message: string) => void;
  health: ServiceHealth | null;
  startWithFiles?: boolean;
};

function chatThreads(turns: Consultation[]) {
  const grouped = new Map<string, Consultation[]>();
  const recentFirst = [...turns].sort((a, b) => b.created_at.localeCompare(a.created_at));
  for (const turn of recentFirst) {
    const key = turn.conversation_id || turn.id;
    const thread = grouped.get(key);
    if (thread) thread.push(turn);
    else grouped.set(key, [turn]);
  }
  return grouped;
}

export default function ConsultationView({ data, selectedCase, initialQuestion, initialThreadId, practiceProfile, onSubmit, onUpload, health, notify, startWithFiles }: Props) {
  const threads = useMemo(() => chatThreads(data.consultations), [data.consultations]);
  const [question, setQuestion] = useState(initialQuestion);
  const [conversation, setConversation] = useState(() => {
    if (initialThreadId && threads.has(initialThreadId)) return initialThreadId;
    if (!selectedCase && !startWithFiles) {
      for (const [key, turns] of threads) {
        if (turns.some(turn => turn.generation || (practiceProfile && turn.is_demo_script))) return key;
      }
    }
    return id();
  });
  const recent = threads.get(conversation)?.[0];
  const [caseId, setCaseId] = useState(() => selectedCase || recent?.case_id || "");
  const [documents, setDocuments] = useState<string[]>(() => recent?.input_document_ids || []);
  const [mode, setMode] = useState<"ai" | "risk">(() => recent?.risk_findings ? "risk" : "ai");
  const [exampleId, setExampleId] = useState(() => recent?.example_id);
  const [libraryOpen, setLibraryOpen] = useState(() => !!startWithFiles || !recent);
  const [section, setSection] = useState<keyof ChatExamplesCatalog>(startWithFiles ? "files" : "questions");
  const [catalog, setCatalog] = useState<ChatExamplesCatalog | null>(null);
  const [catalogError, setCatalogError] = useState("");
  const [loadAttempt, setLoadAttempt] = useState(0);
  const sending = useRef(false);
  useEffect(() => {
    if (!API_MODE) return;
    let active = true;
    setCatalogError("");
    api.chatExamples().then(value => { if (active) setCatalog(value); })
      .catch(() => { if (active) setCatalogError("No se pudieron cargar los ejemplos."); });
    return () => { active = false; };
  }, [loadAttempt]);
  const examples: ChatExample[] = catalog ? [...catalog.questions, ...catalog.files, ...catalog.procedures] : [];
  const selectedExample = examples.find(item => item.id === exampleId);
  const [busy, setBusy] = useState(false);
  const [uploading, setUploading] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const locked = busy || uploading;
  const [pending, setPending] = useState("");
  const [error, setError] = useState("");
  const [consent, setConsent] = useState(false);
  const provider = health?.ai.provider;
  const cloud = isCloudAI(provider);
  const providerReady = isKnownAI(provider);
  const canSend = API_MODE && providerReady && !!health?.generation_enabled;
  useEffect(() => { setConsent(false); }, [provider, caseId, documents]);
  const transcript = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const messages = [...(threads.get(conversation) || [])].reverse();
  useEffect(() => {
    if (caseId && !data.cases.some(c => c.id === caseId)) {
      setConversation(id()); setCaseId(""); setDocuments([]); setQuestion(""); setError(""); setConsent(false); setLibraryOpen(true);
    }
  }, [caseId, data.cases]);
  useEffect(() => {
    if (transcript.current) transcript.current.scrollTop = transcript.current.scrollHeight;
  }, [conversation, messages.length, busy]);
  async function send(text: string, target: { thread: string; caseId: string; documents: string[]; mode: "ai" | "risk"; consent: boolean; exampleId?: string }) {
    if (!text || locked || sending.current || !canSend || (cloud && !target.consent)) return;
    sending.current = true;
    setBusy(true); setPending(text); setError(""); setQuestion(text);
    try {
      await onSubmit(text, target.caseId, target.documents, target.mode, target.thread, target.consent, target.exampleId);
      setQuestion("");
    } catch (e) {
      setError((e as Error).message); setQuestion(text);
    } finally {
      sending.current = false; setBusy(false); setPending("");
      requestAnimationFrame(() => input.current?.focus({ preventScroll: true }));
    }
  }
  function submit() {
    const selected = documents.filter(docId => data.documents.some(d => d.id === docId && d.case_id === caseId));
    void send(question.trim(), { thread: conversation, caseId, documents: selected, mode, consent, exampleId });
  }
  function sendExample(example: ChatExample, thread: string = id()) {
    if (locked || sending.current || !canSend) return;
    setConversation(thread); setCaseId(""); setDocuments([]); setExampleId(example.id);
    setMode(example.mode); setConsent(false); setLibraryOpen(false);
    // This button authorizes only the displayed public example in a fresh thread.
    void send(example.prompt, { thread, caseId: "", documents: [], mode: example.mode, consent: true, exampleId: example.id });
  }
  async function attach(file?: File) {
    if (!file || !caseId || locked) return;
    setUploading(true);
    setError("");
    try {
      const saved = await onUpload(file, caseId);
      setDocuments(previous => [...previous, saved.id]);
      setConsent(false);
      notify("Documento adjuntado y seleccionado.");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setUploading(false);
      if (fileInput.current) fileInput.current.value = "";
    }
  }
  return <div className="chat-layout">
    <aside className="chat-history" aria-label="Conversaciones">
      <button className="button secondary" disabled={locked} onClick={() => { setConversation(id()); setCaseId(""); setDocuments([]); setExampleId(undefined); setLibraryOpen(true); setQuestion(""); setConsent(false); setError(""); input.current?.focus(); }}>Nuevo chat</button>
      <h2>Conversaciones</h2>
      {!threads.size && <p>Aquí se guardarán tus chats.</p>}
      {Array.from(threads, ([threadId, turns]) => {
        const turn = turns[0];
        const first = turns[turns.length - 1];
        const title = first.is_demo_script ? first.question : turn.question;
        const risk = turns.some(message => message.risk_findings);
        const example = turns.every(message => message.is_demo_script);
        return <button key={threadId} type="button" disabled={locked} className={conversation === threadId ? "selected" : ""}
          aria-current={conversation === threadId ? "true" : undefined} title={title} onClick={() => {
            setConversation(threadId); setCaseId(turn.case_id || ""); setDocuments(turn.input_document_ids || []);
            setExampleId(turn.example_id); setLibraryOpen(false); setMode(turn.risk_findings ? "risk" : "ai");
            setQuestion(""); setConsent(false); setError("");
          }}><span className="thread-title">{title}</span>
          {(risk || example) && <small className="thread-kind">{[risk && "Riesgos", example && "Ejemplo"].filter(Boolean).join(" · ")}</small>}
        </button>;
      })}
    </aside>
    <section className="chat-main" aria-label="Chat con Better Call Saul">
      <div className="chat-status" role="status">{!API_MODE ? "El chat requiere la aplicación con cuentas e IA." : providerReady && health?.generation_enabled ? `${aiProviderLabel(provider)} · ${health.ai.model}` : "IA no disponible. Comprueba la conexión en Configuración; se admite Gemini u OpenAI."}
        {API_MODE && !health?.generation_enabled && health?.ai.detail && <p>{health.ai.detail}</p>}
      </div>
      <fieldset className="chat-mode" disabled={locked}>
        <legend className="visually-hidden">Modalidad del chat</legend>
        <label><input type="radio" name="chat-mode" checked={mode === "ai"} onChange={() => setMode("ai")} /><span>Consulta con Saul</span></label>
        <label><input type="radio" name="chat-mode" checked={mode === "risk"} onChange={() => setMode("risk")} /><span>Revisar riesgos</span></label>
      </fieldset>
      {API_MODE && <ChatExamples catalog={catalog} open={libraryOpen} section={section} mode={mode}
        provider={providerReady ? aiProviderLabel(provider) : "el proveedor configurado"} disabled={locked || !canSend} error={catalogError}
        onToggle={() => setLibraryOpen(value => !value)} onSection={setSection}
        onRetry={() => setLoadAttempt(value => value + 1)} onSend={sendExample} />}
      <div className={`chat-messages${messages.length || busy ? "" : " empty-chat"}`} ref={transcript} role="log" aria-label="Mensajes del chat" aria-live="polite">
        {messages.map(message => <div key={message.id} className="chat-turn">
          <article className="chat-message user"><strong>{message.is_demo_script ? "Consulta de ejemplo" : "Tú"}</strong><p>{message.question}</p></article>
          <article className="chat-message assistant"><strong>{message.is_demo_script ? "Respuesta de ejemplo" : message.generation?.chat_style === "saul" ? "Saul Goodman · personaje de IA" : message.generation ? "Better Call Saul" : "Búsqueda documental anterior · sin IA"}</strong><p>{message.answer}</p>
            {message.risk_findings && <RiskFindings findings={message.risk_findings} citations={message.citations} />}
            <details><summary>Fuentes y detalles</summary>
              {message.generation && <p>Modelo: {message.generation.model}{typeof message.generation.duration_ms === "number" && ` · Generación: ${(message.generation.duration_ms / 1000).toFixed(1)} s`}</p>}
              {message.generation?.retrieval?.detail && <p>{message.generation.retrieval.detail}</p>}
              {typeof message.generation?.total_duration_ms === "number" && <p>Consulta completa: {(message.generation.total_duration_ms / 1000).toFixed(1)} s</p>}
              {message.citations.map((citation, i) => <blockquote key={i}><p>{citation.passage}</p><cite>{citation.url && citation.origin !== "private" ? <a href={citation.url} target="_blank" rel="noreferrer">{citation.title}</a> : citation.title} · {citation.locator} · {citation.origin === "official" ? "Fuente oficial" : citation.origin === "example" ? "Archivo de práctica" : "Documento privado"}</cite></blockquote>)}
              {message.limitations?.map((limit, i) => <p key={i}>{limit}</p>)}
              <button className="button secondary" onClick={() => downloadText("better-call-saul-chat.txt", consultationText(message))}>Exportar respuesta</button>
            </details>
          </article>
        </div>)}
        {busy && <div className="chat-turn"><article className="chat-message user"><strong>Tú</strong><p>{pending}</p></article><RequestProgress provider={aiProviderLabel(provider)} /></div>}
      </div>
      <form className="chat-composer" onSubmit={e => { e.preventDefault(); void submit(); }}>
        {exampleId ? <p className="chat-example-context"><Paperclip size={15} aria-hidden="true" />{selectedExample?.file
          ? <>Archivo de práctica <a href={selectedExample.file.url} download>{selectedExample.file.name}</a></>
          : <>Consulta de práctica{selectedExample && ` · ${selectedExample.title}`}</>}</p>
        : <details className="chat-context"><summary>Contexto y documentos (opcional)</summary>
          <label className="field">Expediente de trabajo<select value={caseId} disabled={locked || messages.length > 0} onChange={e => { setCaseId(e.target.value); setDocuments([]); }}><option value="">Sin expediente</option>{data.cases.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
          {messages.length > 0 && <p className="small">Para cambiar de expediente, inicia un nuevo chat.</p>}
          {data.documents.filter(d => d.case_id === caseId).map(d => <label className="chat-document" key={d.id}><input type="checkbox" disabled={locked} checked={documents.includes(d.id)} onChange={e => setDocuments(e.target.checked ? [...documents, d.id] : documents.filter(value => value !== d.id))} /> {d.name}</label>)}
          {caseId && API_MODE && <>
            <button type="button" className="button secondary" disabled={locked} onClick={() => fileInput.current?.click()}><Paperclip size={16} />{uploading ? "Leyendo archivo…" : "Adjuntar documento"}</button>
            <input type="file" ref={fileInput} hidden aria-label="Adjuntar archivo al chat" accept=".pdf,.docx,.txt" onChange={e => void attach(e.target.files?.[0])} />
          </>}
        </details>}
        <label htmlFor="chat-question">Mensaje</label>
        <textarea ref={input} id="chat-question" value={question} maxLength={4000} disabled={locked} onChange={e => setQuestion(e.target.value)} placeholder={mode === "risk" ? "Describe el cobro, la cláusula o el trámite que quieres revisar…" : "Escribe tu consulta…"} rows={3} onKeyDown={e => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); void submit(); } }} />
        {cloud && <label className="consent-field"><input type="checkbox" checked={consent} disabled={locked} onChange={e => setConsent(e.target.checked)} /><span>Autorizo enviar a {aiProviderLabel(provider)} mis mensajes, el contexto del expediente, los fragmentos seleccionados y el historial reciente de esta conversación.</span></label>}
        <div className="chat-send"><span>Enter para enviar · Mayús + Enter para nueva línea</span><button className="button primary" disabled={locked || !question.trim() || !API_MODE || !providerReady || !health?.generation_enabled || (cloud && !consent)}>{busy ? "Respondiendo…" : "Enviar"}</button></div>
        {error && <div className="form-error" role="alert">{error} Tu mensaje está listo para reintentar.
          {selectedExample && !messages.length && question === selectedExample.prompt && <button type="button" className="text-button"
            disabled={locked || !canSend} onClick={() => sendExample(selectedExample, conversation)}>Reintentar ejemplo</button>}</div>}
        <p className="chat-disclaimer">La IA consulta fuentes mexicanas seleccionadas y puede equivocarse. Verifica las referencias con un profesional.</p>
      </form>
    </section>
  </div>;
}

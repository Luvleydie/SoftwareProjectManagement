import { useEffect, useRef, useState } from "react";
import type { Consultation, ConsultationMode, Document as PrivateDocument, ServiceHealth, Workspace } from "./types";
import { downloadText, id } from "./domain";
import { API_MODE } from "./api";
import { aiProviderLabel, isCloudAI, isKnownAI } from "./aiProvider";
import RequestProgress from "./RequestProgress";
import RiskFindings, { consultationText } from "./RiskFindings";
import { Paperclip } from "lucide-react";

type Props = {
  data: Workspace;
  selectedCase: string;
  setSelectedCase: (value: string) => void;
  question: string;
  setQuestion: (value: string) => void;
  onSubmit: (question: string, caseId: string, docs: string[], mode: ConsultationMode, conversationId?: string, consent?: boolean) => Promise<Consultation>;
  onUpload: (file: File, caseId: string) => Promise<PrivateDocument>;
  onCreateCase: () => void;
  notify: (message: string) => void;
  health: ServiceHealth | null;
};

export default function ConsultationView({ data, selectedCase, setSelectedCase, question, setQuestion, onSubmit, onUpload, health, notify }: Props) {
  const [conversation, setConversation] = useState(() => selectedCase ? id() : data.consultations.find(c => c.generation)?.conversation_id || id());
  const [caseId, setCaseId] = useState(() => selectedCase || data.consultations.find(c => c.conversation_id === conversation)?.case_id || "");
  const [documents, setDocuments] = useState<string[]>(() => data.consultations.find(c => c.conversation_id === conversation)?.input_document_ids || []);
  const [mode, setMode] = useState<"ai" | "risk">(() => data.consultations.find(c => c.conversation_id === conversation)?.risk_findings ? "risk" : "ai");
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
  useEffect(() => { setConsent(false); }, [provider, caseId, documents]);
  const transcript = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const messages = data.consultations.filter(c => (c.conversation_id || c.id) === conversation).sort((a, b) => a.created_at.localeCompare(b.created_at));
  const threads = Array.from(new Map([...data.consultations].reverse().map(c => [c.conversation_id || c.id, c])).entries()).reverse();
  useEffect(() => { setSelectedCase(""); }, [setSelectedCase]);
  useEffect(() => {
    if (transcript.current) transcript.current.scrollTop = transcript.current.scrollHeight;
  }, [conversation, messages.length, busy]);
  async function submit() {
    const text = question.trim();
    if (!text || locked || !API_MODE || !providerReady || !health?.generation_enabled || (cloud && !consent)) return;
    setBusy(true); setPending(text); setError(""); setQuestion("");
    try {
      await onSubmit(text, caseId, documents.filter(docId => data.documents.some(d => d.id === docId && d.case_id === caseId)), mode, conversation, consent);
    } catch (e) {
      setError((e as Error).message); setQuestion(text);
    } finally {
      setBusy(false); setPending(""); input.current?.focus();
    }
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
      <button className="button secondary" disabled={locked} onClick={() => { setConversation(id()); setCaseId(""); setDocuments([]); setQuestion(""); setConsent(false); setError(""); input.current?.focus(); }}>Nuevo chat</button>
      <h2>Conversaciones</h2>
      {!threads.length && <p>Aquí se guardarán tus chats.</p>}
      {threads.map(([threadId, turn]) => <button key={threadId} disabled={locked} className={conversation === threadId ? "selected" : ""} aria-current={conversation === threadId ? "true" : undefined} onClick={() => { setConversation(threadId); setCaseId(turn.case_id); setDocuments(turn.input_document_ids || []); setMode(turn.risk_findings ? "risk" : "ai"); setQuestion(""); setConsent(false); setError(""); }}>{turn.question}</button>)}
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
      <div className={`chat-messages${messages.length || busy ? "" : " empty-chat"}`} ref={transcript} role="log" aria-label="Mensajes del chat" aria-live="polite">
        {!messages.length && !busy && (
          <div className="chat-welcome">
            <div>
              <h2>{mode === "risk" ? "¿Qué te hace dudar?" : "¿Qué necesitas resolver?"}</h2>
              <div className="chat-suggestions">
                {(mode === "risk"
                  ? ["Me cobraron más que el precio de la etiqueta. ¿Qué riesgo hay?", "¿Pueden cobrar una segunda copia certificada de mi acta?"]
                  : ["¿Cómo corrijo mi CURP?", "Quiero preparar una queja de consumo"]).map(prompt => (
                  <button className="button secondary" key={prompt} onClick={() => { setQuestion(prompt); input.current?.focus(); }}>
                    {prompt}
                  </button>
                ))}
              </div>
            </div>
            <img src="/series/saul-goodman.jpg" alt="" />
          </div>
        )}
        {messages.map(message => <div key={message.id} className="chat-turn">
          <article className="chat-message user"><strong>Tú</strong><p>{message.question}</p></article>
          <article className="chat-message assistant"><strong>{message.generation?.chat_style === "saul" ? "Saul Goodman · personaje de IA" : message.generation ? "Better Call Saul" : "Búsqueda documental anterior · sin IA"}</strong><p>{message.answer}</p>
            {message.risk_findings && <RiskFindings findings={message.risk_findings} citations={message.citations} />}
            <details><summary>Fuentes y detalles</summary>
              {message.generation && <p>Modelo: {message.generation.model}{typeof message.generation.duration_ms === "number" && ` · Generación: ${(message.generation.duration_ms / 1000).toFixed(1)} s`}</p>}
              {message.generation?.retrieval?.detail && <p>{message.generation.retrieval.detail}</p>}
              {typeof message.generation?.total_duration_ms === "number" && <p>Consulta completa: {(message.generation.total_duration_ms / 1000).toFixed(1)} s</p>}
              {message.citations.map((citation, i) => <blockquote key={i}><p>{citation.passage}</p><cite>{citation.origin === "official" && citation.url ? <a href={citation.url} target="_blank" rel="noreferrer">{citation.title}</a> : citation.title} · {citation.locator} · {citation.origin === "official" ? "Fuente oficial" : "Documento privado"}</cite></blockquote>)}
              {message.limitations?.map((limit, i) => <p key={i}>{limit}</p>)}
              <button className="button secondary" onClick={() => downloadText("better-call-saul-chat.txt", consultationText(message))}>Exportar respuesta</button>
            </details>
          </article>
        </div>)}
        {busy && <div className="chat-turn"><article className="chat-message user"><strong>Tú</strong><p>{pending}</p></article><RequestProgress provider={aiProviderLabel(provider)} /></div>}
      </div>
      <form className="chat-composer" onSubmit={e => { e.preventDefault(); void submit(); }}>
        <details className="chat-context"><summary>Contexto y documentos (opcional)</summary>
          <label className="field">Expediente de trabajo<select value={caseId} disabled={locked || messages.length > 0} onChange={e => { setCaseId(e.target.value); setDocuments([]); }}><option value="">Sin expediente</option>{data.cases.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
          {messages.length > 0 && <p className="small">Para cambiar de expediente, inicia un nuevo chat.</p>}
          {data.documents.filter(d => d.case_id === caseId).map(d => <label className="chat-document" key={d.id}><input type="checkbox" disabled={locked} checked={documents.includes(d.id)} onChange={e => setDocuments(e.target.checked ? [...documents, d.id] : documents.filter(value => value !== d.id))} /> {d.name}</label>)}
          {caseId && API_MODE && <>
            <button type="button" className="button secondary" disabled={locked} onClick={() => fileInput.current?.click()}><Paperclip size={16} />{uploading ? "Leyendo archivo…" : "Adjuntar documento"}</button>
            <input type="file" ref={fileInput} hidden aria-label="Adjuntar archivo al chat" accept=".pdf,.docx,.txt" onChange={e => void attach(e.target.files?.[0])} />
          </>}
        </details>
        <label htmlFor="chat-question">Mensaje</label>
        <textarea ref={input} id="chat-question" value={question} maxLength={4000} disabled={locked} onChange={e => setQuestion(e.target.value)} placeholder={mode === "risk" ? "Describe el cobro, la cláusula o el trámite que quieres revisar…" : "Escribe tu consulta…"} rows={3} onKeyDown={e => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); void submit(); } }} />
        {cloud && <label className="consent-field"><input type="checkbox" checked={consent} disabled={locked} onChange={e => setConsent(e.target.checked)} /><span>Autorizo enviar a {aiProviderLabel(provider)} mis mensajes, el contexto del expediente, los fragmentos seleccionados y el historial reciente de esta conversación.</span></label>}
        <div className="chat-send"><span>Enter para enviar · Mayús + Enter para nueva línea</span><button className="button primary" disabled={locked || !question.trim() || !API_MODE || !providerReady || !health?.generation_enabled || (cloud && !consent)}>{busy ? "Respondiendo…" : "Enviar"}</button></div>
        {error && <p className="form-error" role="alert">{error} Tu mensaje está listo para reintentar.</p>}
        <p className="chat-disclaimer">La IA consulta fuentes mexicanas seleccionadas y puede equivocarse. Verifica las referencias con un profesional.</p>
      </form>
    </section>
  </div>;
}

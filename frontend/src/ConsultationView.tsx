import { useEffect, useRef, useState } from "react";
import type { Consultation, Document as PrivateDocument, ServiceHealth, Workspace } from "./types";
import { downloadText, id } from "./domain";
import { API_MODE } from "./api";
import { aiProviderInfo, aiStatusLabel } from "./ServiceStatus";
import { Scale, Paperclip, Send, Plus } from "lucide-react";

type Props = {
  data: Workspace;
  selectedCase: string;
  setSelectedCase: (value: string) => void;
  question: string;
  setQuestion: (value: string) => void;
  onSubmit: (question: string, caseId: string, docs: string[], mode: "ai" | "document", conversationId?: string) => Promise<Consultation>;
  onCreateCase: () => void;
  onUpload: (file: File, caseId: string) => Promise<PrivateDocument>;
  notify: (message: string) => void;
  health: ServiceHealth | null;
};

export default function ConsultationView({ data, selectedCase, setSelectedCase, question, setQuestion, onSubmit, onCreateCase, onUpload, notify, health }: Props) {
  const [conversation, setConversation] = useState(() => selectedCase ? id() : data.consultations.find(c => c.generation)?.conversation_id || id());
  const [caseId, setCaseId] = useState(() => selectedCase || data.consultations.find(c => c.conversation_id === conversation)?.case_id || "");
  const [documents, setDocuments] = useState<string[]>(() => data.consultations.find(c => c.conversation_id === conversation)?.input_document_ids || []);
  const [busy, setBusy] = useState(false);
  const [pending, setPending] = useState("");
  const [error, setError] = useState("");
  const [uploading, setUploading] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const locked = busy || uploading;
  const provider = aiProviderInfo(health?.ai.provider);
  const end = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const messages = data.consultations.filter(c => (c.conversation_id || c.id) === conversation).sort((a, b) => a.created_at.localeCompare(b.created_at));
  const threads = Array.from(new Map([...data.consultations].reverse().map(c => [c.conversation_id || c.id, c])).entries()).reverse();
  useEffect(() => { setSelectedCase(""); }, [setSelectedCase]);
  useEffect(() => { end.current?.scrollIntoView({ block: "nearest" }); }, [messages.length, busy]);
  async function submit() {
    const text = question.trim();
    if (!text || locked || !API_MODE || !health?.generation_enabled) return;
    setBusy(true); setPending(text); setError(""); setQuestion("");
    try {
      await onSubmit(text, caseId, documents.filter(docId => data.documents.some(d => d.id === docId && d.case_id === caseId)), "ai", conversation);
    } catch (e) {
      setError((e as Error).message); setQuestion(text);
    } finally {
      setBusy(false); setPending(""); input.current?.focus();
    }
  }
  async function attach(file?: File) {
    if (!file || locked) return;
    setUploading(true); setError("");
    try {
      const saved = await onUpload(file, caseId);
      setDocuments(previous => [...previous, saved.id]);
      notify("Documento adjuntado y seleccionado para la consulta.");
    } catch (e) { setError((e as Error).message); }
    finally { setUploading(false); if (fileInput.current) fileInput.current.value = ""; }
  }
  return <div className="chat-layout">
    <aside className="chat-history" aria-label="Conversaciones">
      <button className="button secondary" disabled={locked} onClick={() => { setConversation(id()); setCaseId(""); setDocuments([]); setQuestion(""); setError(""); input.current?.focus(); }}><Plus size={17} /> Nuevo chat</button>
      <h2>Conversaciones</h2>
      {!threads.length && <p>Aquí se guardarán tus chats.</p>}
      {threads.map(([threadId, first]) => <button key={threadId} disabled={locked} className={conversation === threadId ? "selected" : ""} aria-current={conversation === threadId ? "true" : undefined} onClick={() => { setConversation(threadId); setCaseId(first.case_id); setDocuments(first.input_document_ids || []); setQuestion(""); setError(""); }}>{first.question}</button>)}
    </aside>
    <section className="chat-main" aria-label="Chat con juridIA">
      <div className="chat-status" role="status">{!API_MODE ? "Demostración · Sin generación de IA." : `${aiStatusLabel(health)}${health && !health.generation_enabled ? " · Revisa Configuración." : ""}`}</div>
      <div className="chat-messages" role="log" aria-label="Mensajes del chat" aria-live="polite">
        {!messages.length && !busy && <div className="chat-welcome"><span className="slanted-label">MEJOR PREGUNTA.</span><Scale className="welcome-symbol" size={125} strokeWidth={1.3} aria-hidden="true" /><h2>Tu asistente <span>legal</span></h2><p>Cuéntame tu caso o adjunta un documento.</p><div className="chat-suggestions">{["Resume los documentos seleccionados e identifica las partes y sus compromisos.", "Revisa las cláusulas de pago y cancelación de mis documentos.", "¿Qué información necesitas para ayudarme con una consulta legal?"].map((text, i) => <button type="button" className="button secondary" key={text} onClick={() => { setQuestion(text); input.current?.focus(); }}>{["Resumir documentos", "Revisar cláusulas", "Consulta legal"][i]}</button>)}</div></div>}
        {messages.map(message => <div key={message.id} className="chat-turn">
          <article className="chat-message user"><strong>Tú</strong><p>{message.question}</p></article>
          <article className="chat-message assistant"><strong>{message.generation ? "juridIA" : "Búsqueda documental anterior · sin IA"}</strong><p>{message.answer}</p>
            <details><summary>Fuentes y detalles</summary>
              {message.generation && <p>Modelo: {message.generation.model}</p>}
              {message.citations.map((citation, i) => <blockquote key={i}><p>{citation.passage}</p><cite>{citation.title} · {citation.locator}</cite></blockquote>)}
              {message.limitations?.map((limit, i) => <p key={i}>{limit}</p>)}
              <button className="button secondary" onClick={() => downloadText("juridia-chat.txt", `${message.question}\n\n${message.answer}\n\n${message.citations.map(c => `${c.title}: ${c.passage}`).join("\n")}\n\n${message.disclaimer}`)}>Exportar respuesta</button>
            </details>
          </article>
        </div>)}
        {busy && <div className="chat-turn"><article className="chat-message user"><strong>Tú</strong><p>{pending}</p></article><p role="status">juridIA está revisando tu consulta y los fragmentos seleccionados…</p></div>}
        <div ref={end} />
      </div>
      <form className="chat-composer" onSubmit={e => { e.preventDefault(); void submit(); }}>
        <details className="chat-context"><summary>Contexto y documentos (opcional)</summary>
          <label className="field">Expediente de trabajo<select value={caseId} disabled={locked || messages.length > 0} onChange={e => { setCaseId(e.target.value); setDocuments([]); }}><option value="">Sin expediente</option>{data.cases.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
          {messages.length > 0 && <p className="small">Para cambiar de expediente, inicia un nuevo chat.</p>}
          {!caseId && !messages.length && <p>Para adjuntar documentos, selecciona un expediente o <button type="button" className="text-button" disabled={locked} onClick={onCreateCase}>crea un expediente</button>.</p>}
          {data.documents.filter(d => d.case_id === caseId).map(d => <label className="chat-document" key={d.id}><input type="checkbox" disabled={locked || (!documents.includes(d.id) && documents.length >= 20)} checked={documents.includes(d.id)} onChange={e => setDocuments(e.target.checked ? [...documents, d.id] : documents.filter(value => value !== d.id))} /> {d.name}</label>)}
        </details>
        <div className="chat-attachments"><button type="button" className="button secondary" disabled={locked || !caseId || documents.length >= 20} onClick={() => fileInput.current?.click()}><Paperclip size={16} />{uploading ? "Leyendo documento…" : "Adjuntar documento"}</button><span>PDF / DOCX: 10 MB · TXT: 1 MB{documents.length > 0 ? ` · ${documents.length} seleccionados` : ""}</span></div>
        <input ref={fileInput} type="file" className="visually-hidden" aria-label="Adjuntar archivo al chat" accept=".pdf,.docx,.txt" onChange={e => void attach(e.target.files?.[0])} />
        {data.documents.filter(d => documents.includes(d.id)).flatMap(d => (d.extraction_warnings || []).map(warning => <p className="chat-disclaimer" key={`${d.id}-${warning}`}>{d.name}: {warning}</p>))}
        <label htmlFor="chat-question">Mensaje</label>
        <textarea ref={input} id="chat-question" value={question} maxLength={4000} disabled={locked} onChange={e => setQuestion(e.target.value)} placeholder="Vamos al grano. ¿Qué necesitas revisar?" rows={3} onKeyDown={e => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); void submit(); } }} />
        <div className="chat-send"><span>Enter: enviar · Mayús + Enter: nueva línea</span><button className="button primary" disabled={locked || !question.trim() || !API_MODE || !health?.generation_enabled}>{busy ? "Respondiendo…" : "Enviar"}<Send size={16} /></button></div>
        {error && <p className="form-error" role="alert">{error}</p>}
        {API_MODE && provider.cloud && <p className="chat-disclaimer">Pregunta, contexto, historial y fragmentos seleccionados se envían a {provider.cloud}.</p>}
        <p className="chat-disclaimer">Sin fuentes oficiales conectadas. Verifica las respuestas.</p>
      </form>
    </section>
  </div>;
}

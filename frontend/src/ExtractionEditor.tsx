import { useState } from "react";
import { PencilLine } from "lucide-react";
import { api } from "./api";
import type { Document, ExtractionFields } from "./types";
import { dateLabel } from "./domain";

const fieldLabels: [keyof ExtractionFields, string][] = [["full_name", "Nombre leído"], ["curp", "CURP leída"], ["birth_date", "Nacimiento leído"], ["address", "Domicilio leído"], ["expiry_date", "Vigencia leída"]];

export default function ExtractionEditor({ document, disabled, onSaved, onBusy }: {
  document: Document; disabled: boolean; onSaved: (value: Document) => Promise<void>; onBusy: (busy: boolean) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(document.text);
  const [reason, setReason] = useState("");
  const [fields, setFields] = useState<ExtractionFields>({ full_name: "", curp: "", birth_date: "", address: "", expiry_date: "" });
  const [busy, setBusy] = useState(false);
  const [revision, setRevision] = useState(document.extraction_revision || 0);
  const [error, setError] = useState("");
  return <section className="extraction-editor">
    {document.correction && <p className="small correction-note">Lectura corregida · {dateLabel(document.correction.corrected_at)}<br />Último motivo: {document.correction.reason}</p>}
    {!editing ? <button className="button secondary" disabled={disabled} onClick={() => {
      setText(document.text); setReason(""); setError("");
      setRevision(document.extraction_revision || 0);
      setFields(Object.fromEntries(fieldLabels.map(([key]) => [key, document.scan?.[key] || ""])) as ExtractionFields);
      setEditing(true);
    }}><PencilLine size={16} /> Corregir lectura</button> : <form onSubmit={async event => {
      event.preventDefault(); if (busy || disabled) return;
      setBusy(true); onBusy(true); setError("");
      try {
        const saved = await api.correctExtraction(document.id, { text, reason, expected_revision: revision, ...(document.scan ? { fields } : {}) });
        await onSaved(saved); setEditing(false);
      } catch (e) { setError((e as Error).message); }
      finally { setBusy(false); onBusy(false); }
    }}>
      <h3>Corregir lectura</h3>
      <p className="small muted">Copia lo que aparece en el original. Se conserva el archivo; las consultas e índices que usaban esta lectura se descartan para evitar citas desactualizadas.</p>
      <fieldset className="workflow-fieldset" disabled={busy || disabled}>
        {document.scan && <div className="form-grid">{fieldLabels.map(([key, label]) => <label className="field" key={key}>{label}<input type={key.endsWith("date") ? "date" : "text"} maxLength={key === "curp" ? 18 : key === "address" ? 600 : 200} value={fields[key]} onChange={e => setFields({ ...fields, [key]: e.target.value })} /></label>)}</div>}
        <label className="field">Texto leído<textarea aria-label="Texto leído" required rows={8} maxLength={100000} value={text} onChange={e => setText(e.target.value)} /></label>
        <label className="field">Motivo de la corrección<input required minLength={5} maxLength={500} value={reason} onChange={e => setReason(e.target.value)} placeholder="Ejemplo: el apellido se leyó mal" /></label>
        <div className="modal-actions"><button type="button" className="button secondary" onClick={() => setEditing(false)}>Cancelar corrección</button><button className="button primary">{busy ? "Guardando…" : "Guardar corrección"}</button></div>
      </fieldset>
      {error && <p role="alert" className="form-error">{error}</p>}
    </form>}
    {document.original_extraction && <details className="transcription"><summary>Lectura anterior a la primera corrección</summary><pre className="document-text">{document.original_extraction.text || "Sin texto extraído."}</pre></details>}
  </section>;
}

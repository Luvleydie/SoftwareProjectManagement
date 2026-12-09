import { useState } from "react";
import { PencilLine } from "lucide-react";
import { api } from "./api";
import type { Document, ExtractionFields } from "./types";
import { dateLabel } from "./domain";

const fieldLabels: [keyof ExtractionFields, string][] = [["full_name", "Nombre leído"], ["curp", "CURP leída"], ["birth_date", "Nacimiento leído"], ["address", "Domicilio leído"], ["expiry_date", "Vigencia leída"]];

export function replaceReadingFragment(source: string, fragment: string, replacement: string) {
  if (!fragment.trim() || !replacement.trim()) throw new Error("Indica el fragmento que quieres corregir y el texto correcto.");
  const start = source.indexOf(fragment);
  if (start === -1) throw new Error("Ese fragmento no aparece en la lectura. Comprueba las mayúsculas y los espacios.");
  if (source.indexOf(fragment, start + 1) !== -1) throw new Error("El fragmento aparece varias veces. Incluye unas palabras más para identificarlo.");
  return source.slice(0, start) + replacement + source.slice(start + fragment.length);
}

export default function ExtractionEditor({ document, disabled, onSaved, onBusy }: {
  document: Document; disabled: boolean; onSaved: (value: Document) => Promise<void>; onBusy: (busy: boolean) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [fragment, setFragment] = useState("");
  const [replacement, setReplacement] = useState("");
  const [reason, setReason] = useState("");
  const [fields, setFields] = useState<ExtractionFields>({ full_name: "", curp: "", birth_date: "", address: "", expiry_date: "" });
  const [busy, setBusy] = useState(false);
  const [revision, setRevision] = useState(document.extraction_revision || 0);
  const [error, setError] = useState("");
  return <section className="extraction-editor">
    {document.correction && <p className="small correction-note">Lectura corregida · {dateLabel(document.correction.corrected_at)}<br />Último motivo: {document.correction.reason}</p>}
    {!editing ? <button className="button secondary" disabled={disabled} onClick={() => {
      setFragment(""); setReplacement(""); setReason(""); setError("");
      setRevision(document.extraction_revision || 0);
      setFields(Object.fromEntries(fieldLabels.map(([key]) => [key, document.scan?.[key] || ""])) as ExtractionFields);
      setEditing(true);
    }}><PencilLine size={16} /> Corregir lectura</button> : <form onSubmit={async event => {
      event.preventDefault(); if (busy || disabled) return;
      setBusy(true); onBusy(true); setError("");
      try {
        const text = fragment || replacement || !document.scan
          ? replaceReadingFragment(document.text, fragment, replacement)
          : document.text;
        const changedFields = document.scan && fieldLabels.some(([key]) => fields[key] !== (document.scan?.[key] || ""));
        if (text === document.text && !changedFields) throw new Error("Cambia al menos un dato antes de guardar.");
        const saved = await api.correctExtraction(document.id, { text, reason, expected_revision: revision, ...(document.scan ? { fields } : {}) });
        await onSaved(saved); setEditing(false);
      } catch (e) { setError((e as Error).message); }
      finally { setBusy(false); onBusy(false); }
    }}>
      <h3>Corregir lectura</h3>
      <p className="small muted">Comprueba el dato en el original. Al guardar, se descartan las consultas y los índices que citaban la lectura anterior.</p>
      <fieldset className="workflow-fieldset" disabled={busy || disabled}>
        {document.scan && <div className="form-grid">{fieldLabels.map(([key, label]) => <label className="field" key={key}>{label}<input type={key.endsWith("date") ? "date" : "text"} maxLength={key === "curp" ? 18 : key === "address" ? 600 : 200} value={fields[key]} onChange={e => setFields({ ...fields, [key]: e.target.value })} /></label>)}</div>}
        <div className="form-grid">
          <label className="field">Fragmento por corregir<input required={!document.scan || !!replacement} maxLength={500} value={fragment} onChange={e => setFragment(e.target.value)} /></label>
          <label className="field">Texto correcto<input required={!document.scan || !!fragment} maxLength={500} value={replacement} onChange={e => setReplacement(e.target.value)} /></label>
        </div>
        <label className="field">Motivo de la corrección<input required minLength={5} maxLength={500} value={reason} onChange={e => setReason(e.target.value)} placeholder="Ejemplo: el apellido se leyó mal" /></label>
        <div className="modal-actions"><button type="button" className="button secondary" onClick={() => setEditing(false)}>Cancelar corrección</button><button className="button primary">{busy ? "Guardando…" : "Guardar corrección"}</button></div>
      </fieldset>
      {error && <p role="alert" className="form-error">{error}</p>}
    </form>}
  </section>;
}

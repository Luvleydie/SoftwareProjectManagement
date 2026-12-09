import { useId, useRef, useState } from "react";

export default function DraftFields({ text, fields, disabled, onChange, onNext }: {
  text: string;
  fields: RegExpExecArray[];
  disabled: boolean;
  onChange: (text: string) => void;
  onNext: () => void;
}) {
  const [fieldIndex, setFieldIndex] = useState(0);
  const form = useRef<HTMLFormElement>(null);
  const choiceId = useId();
  const selected = Math.min(fieldIndex, fields.length - 1);
  const field = fields[selected];
  if (!field) return <p className="small muted" role="status">El escrito ya no tiene datos marcados como pendientes.</p>;
  const label = (match: RegExpExecArray) => match[1].trim();
  const confirmReview = label(field).toLowerCase() === "revisa los nombres, las fechas y los folios antes de usar este escrito";
  function insert(answer: string) {
    onChange(text.slice(0, field.index) + answer + text.slice(field.index + field[0].length));
  }
  return <div className="draft-fields">
    <div className="draft-pending">
      <strong>{fields.length} {fields.length === 1 ? "dato por completar" : "datos por completar"}</strong>
      <button type="button" className="text-button" disabled={disabled} onClick={onNext}>Ir al siguiente dato</button>
    </div>
    <details>
      <summary>Completar aquí</summary>
      <form ref={form} className="draft-fill-form" onSubmit={event => {
        event.preventDefault();
        if (disabled) return;
        const answer = String(new FormData(event.currentTarget).get("answer") || "").trim();
        if (confirmReview || answer) {
          insert(confirmReview ? "" : answer);
          form.current?.reset();
        }
      }}>
        <div className="field">
          <label htmlFor={choiceId}>Dato pendiente</label>
          <select id={choiceId} value={selected} disabled={disabled} onChange={e => { setFieldIndex(Number(e.target.value)); form.current?.reset(); }}>
            {fields.map((match, index) => <option key={match.index} value={index}>{label(match)}</option>)}
          </select>
        </div>
        {!confirmReview && <label className="field">Escribe el dato para insertarlo
          <input key={field[0]} name="answer" required maxLength={Math.max(0, 100000 - text.length + field[0].length)} disabled={disabled} />
        </label>}
        <button className="button secondary" disabled={disabled}>
          {confirmReview ? "Ya comprobé nombres, fechas y folios" : "Insertar en el escrito"}
        </button>
      </form>
    </details>
  </div>;
}

import { useId, useState } from "react";
import { api } from "./api";

type Props = { caseId: string; disabled: boolean; onRefresh: () => Promise<void> };

export default function PracticeIdentityExample({ caseId, onRefresh, disabled }: Props) {
  const [selection, setSelection] = useState("mismatch");
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const selectId = useId();

  async function apply() {
    if (saving || disabled) return;
    setSaving(true); setMessage(""); setError("");
    try {
      await api.choosePracticeIdentity(caseId, selection);
      await onRefresh();
      setMessage("Ejemplo seleccionado. Revisa el trámite para conocer el resultado.");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  }

  return <details className="practice-identities">
    <summary>Probar otra identificación</summary>
    <p className="small muted">Cambia el archivo del ejercicio y compara el resultado. Los otros ejemplos se conservan en Documentos.</p>
    <div className="field"><label htmlFor={selectId}>Identificación de ejemplo</label>
      <select id={selectId} value={selection} disabled={saving || disabled} onChange={e => { setSelection(e.target.value); setMessage(""); }}>
        <option value="matching">Datos coincidentes</option><option value="mismatch">Apellido distinto</option><option value="expired">Vigencia vencida</option>
      </select>
    </div>
    <button type="button" className="button secondary" disabled={saving || disabled} onClick={() => void apply()}>
      {saving ? "Cargando ejemplo…" : "Usar esta identificación"}
    </button>
    {message && <p role="status" className="small">{message}</p>}
    {error && <p role="alert" className="form-error">{error}</p>}
  </details>;
}

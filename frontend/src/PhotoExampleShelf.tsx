import { useState } from "react";
import { Download } from "lucide-react";
import { Modal } from "./components";
import { OriginalImage } from "./DocumentOriginal";

const samples = [
  { scenario: "matching", title: "Datos coincidentes", filename: "ejemplo-datos-coincidentes.jpg", detail: "Usa esta ficha como referencia para comparar el nombre y la CURP de las otras dos fotos." },
  { scenario: "mismatch", title: "Nombre y CURP diferentes", filename: "ejemplo-datos-diferentes.jpg", detail: "Compara el nombre y la CURP con la primera ficha. La fecha de nacimiento coincide en ambas." },
  { scenario: "expired", title: "Vigencia vencida", filename: "ejemplo-vigencia-vencida.jpg", detail: "El nombre y la CURP coinciden con la primera ficha. Revisa la fecha de vigencia que aparece al pie." },
] as const;

const photoUrl = (scenario: string) => `/api/examples/photos/${scenario}`;

export default function PhotoExampleShelf({ busy, onPractice, onProcedures, onChatExamples }: {
  busy: boolean; onPractice: () => void; onProcedures: () => void; onChatExamples: () => void;
}) {
  const [selected, setSelected] = useState<typeof samples[number] | null>(null);
  return <section className="sample-shelf" aria-labelledby="practice-photos-title">
    <div className="file-shelf-heading"><h2 id="practice-photos-title" tabIndex={-1}>Documentos de práctica</h2></div>
    <p>Abre una foto ficticia para compararla o descargarla. Puedes probar la lectura con IA después.</p>
    <div className="sample-photos">{samples.map(sample =>
      <button type="button" key={sample.scenario} onClick={() => setSelected(sample)}>
        <img src={photoUrl(sample.scenario)} alt="" decoding="async" loading="lazy" />
        <strong>{sample.title}</strong>
      </button>
    )}</div>
    <div className="file-example-tools">
      <button className="button secondary" disabled={busy} onClick={onPractice}>Probar con ejemplos</button>
      <button className="text-button" disabled={busy} onClick={onProcedures}>Ver ejemplos por trámite</button>
      <button className="text-button" disabled={busy} onClick={onChatExamples}>Archivos de ejemplo para el chat</button>
    </div>
    {selected && <Modal title="Ver foto de ejemplo" onClose={() => setSelected(null)} wide>
      <label className="field">Foto de práctica<select value={selected.scenario}
        onChange={e => setSelected(samples.find(sample => sample.scenario === e.target.value) ?? null)}>
        {samples.map(sample => <option key={sample.scenario} value={sample.scenario}>{sample.title}</option>)}
      </select></label>
      <p className="form-intro">{selected.detail}</p>
      <OriginalImage key={selected.scenario} name={selected.title} photoLabel="Foto de ejemplo" url={photoUrl(selected.scenario)} />
      <div className="modal-actions">
        <a className="button secondary" href={photoUrl(selected.scenario)} download={selected.filename}><Download size={16} /> Descargar foto</a>
        <button className="button primary" onClick={() => setSelected(null)}>Cerrar</button>
      </div>
    </Modal>}
  </section>;
}

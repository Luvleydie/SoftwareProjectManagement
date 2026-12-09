import { useState } from "react";
import { Download } from "lucide-react";
import { API_MODE } from "./api";
import { Modal } from "./components";
import { analyzeDocument, dateLabel, downloadText } from "./domain";
import DocumentOriginal, { fileFormat, isPracticeFile } from "./DocumentOriginal";
import DocumentReviewHistory from "./DocumentReviewHistory";
import ExtractionEditor from "./ExtractionEditor";
import type { Document } from "./types";

export type FileTab = "original" | "findings";

export default function DocumentFileDialog({ document, initialTab = "original", onClose, onSaved }: {
  document: Document; initialTab?: FileTab; onClose: () => void; onSaved: (value: Document) => Promise<void>;
}) {
  const format = fileFormat(document);
  const binaryPdf = format === "PDF" && API_MODE;
  const [tab, setTab] = useState<FileTab>(binaryPdf ? "original" : initialTab);
  const [reviewOpen, setReviewOpen] = useState(initialTab === "findings");
  const [busy, setBusy] = useState(false);
  const tabs: [FileTab, string][] = [["original", format === "Texto" ? "Documento original" : "Documento"], ["findings", "Revisión de fragmentos"]];
  const findings = tab === "findings" || (binaryPdf && reviewOpen)
    ? analyzeDocument(document).filter(group => group.matches.length) : [];
  return <Modal title={document.name} onClose={() => { if (!busy) onClose(); }} wide>
    <div className="file-metadata"><strong>{format}</strong><span>{dateLabel(document.created_at, true)}</span>
      {document.draft_source && <span>Copia de Borradores · versión {document.draft_source.version}</span>}
      {isPracticeFile(document) && <span className="practice-file-mark">Ejemplo ficticio</span>}</div>
    {!binaryPdf && <div className="document-tabs viewer-tabs" role="group" aria-label="Vista del documento">
      {tabs.map(([key, label]) => <button type="button" key={key} disabled={busy} aria-pressed={tab === key}
        className={tab === key ? "selected" : ""} onClick={() => setTab(key)}>{label}</button>)}
    </div>}
    {tab === "original" && <DocumentOriginal document={document} />}
    {binaryPdf && <details className="document-review-history" open={reviewOpen}
      onToggle={e => setReviewOpen(e.currentTarget.open)}>
      <summary>Temas detectados en el PDF</summary>
      {reviewOpen && (findings.length ? <ul>{findings.map(group => <li key={group.title}>
        <strong>{group.title}</strong> · {group.matches.map(match => match.locator).join(", ")}
      </li>)}</ul> : <p className="small muted">Sin coincidencias en pagos, plazos, partes o responsabilidades.</p>)}
    </details>}
    {tab === "findings" && <div className="findings">
      <p className="form-intro">Pasajes que contienen palabras sobre pagos, fechas, partes o responsabilidades.</p>
      {findings.map(group => <section key={group.title}><h3>{group.title}</h3>
        {group.matches.map(match => <blockquote key={match.locator}><span>{match.locator}</span>{match.text}</blockquote>)}
      </section>)}
      {!findings.length && <p>No se encontraron coincidencias. Puedes consultar el texto completo.</p>}
    </div>}
    {API_MODE && !!document.text && <ExtractionEditor document={document} disabled={busy} onBusy={setBusy} onSaved={onSaved} />}
    {API_MODE && <DocumentReviewHistory document={document} />}
    <div className="modal-actions">
      {API_MODE && <a className="button secondary" href={`/api/documents/${document.id}/file`} download={document.name}><Download size={16} /> Descargar original</a>}
      {!API_MODE && <button className="button secondary" onClick={() => downloadText(document.name.replace(/\.[^.]+$/, "") + ".txt", document.original_extraction?.text ?? document.text)}>Descargar texto</button>}
      <button className="button primary" disabled={busy} onClick={onClose}>Cerrar</button>
    </div>
  </Modal>;
}

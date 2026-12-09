import { useState } from "react";
import { Download } from "lucide-react";
import { API_MODE } from "./api";
import { Modal } from "./components";
import { analyzeDocument, dateLabel, downloadText } from "./domain";
import DocumentOriginal, { fileFormat, isPracticeFile } from "./DocumentOriginal";
import DocumentReviewHistory from "./DocumentReviewHistory";
import DocumentTextReader from "./DocumentTextReader";
import ExtractionEditor from "./ExtractionEditor";
import type { Document } from "./types";

export type FileTab = "original" | "text" | "findings";

export default function DocumentFileDialog({ document, initialTab = "original", onClose, onSaved }: {
  document: Document; initialTab?: FileTab; onClose: () => void; onSaved: (value: Document) => Promise<void>;
}) {
  const format = fileFormat(document);
  const hasPreview = format === "Texto" || (format === "PDF" && API_MODE);
  const canViewOriginal = hasPreview && (format !== "Texto" || !!document.original_extraction);
  const [tab, setTab] = useState<FileTab>(!canViewOriginal && initialTab === "original" ? "text" : initialTab);
  const [busy, setBusy] = useState(false);
  const activeTab = tab === "original" && !canViewOriginal ? "text" : tab;
  const tabs: [FileTab, string][] = [["text", "Texto del documento"], ["findings", "Revisión de fragmentos"]];
  if (canViewOriginal) tabs.unshift(["original", "Vista original"]);
  const findings = activeTab === "findings" ? analyzeDocument(document).filter(group => group.matches.length) : [];
  return <Modal title={document.name} onClose={() => { if (!busy) onClose(); }} wide>
    <div className="file-metadata"><strong>{format}</strong><span>{dateLabel(document.created_at, true)}</span>
      {document.draft_source && <span>Copia de Borradores · versión {document.draft_source.version}</span>}
      {isPracticeFile(document) && <span className="practice-file-mark">Ejemplo ficticio</span>}</div>
    <div className="document-tabs viewer-tabs" role="group" aria-label="Vista del documento">
      {tabs.map(([key, label]) => <button type="button" key={key} disabled={busy} aria-pressed={activeTab === key}
        className={activeTab === key ? "selected" : ""} onClick={() => setTab(key)}>{label}</button>)}
    </div>
    {activeTab === "original" && <DocumentOriginal document={document} />}
    {activeTab === "text" && <>
      {format === "Word" && <p className="small muted">Aquí puedes leer el contenido. Descarga el original para ver su formato en Word.</p>}
      <DocumentTextReader text={document.text} />
      {API_MODE && <ExtractionEditor document={document} disabled={busy} onBusy={setBusy} onSaved={onSaved} />}
    </>}
    {activeTab === "findings" && <div className="findings">
      <p className="form-intro">Pasajes que contienen palabras sobre pagos, fechas, partes o responsabilidades.</p>
      {findings.map(group => <section key={group.title}><h3>{group.title}</h3>
        {group.matches.map(match => <blockquote key={match.locator}><span>{match.locator}</span>{match.text}</blockquote>)}
      </section>)}
      {!findings.length && <p>No se encontraron coincidencias. Puedes consultar el texto completo.</p>}
    </div>}
    {API_MODE && <DocumentReviewHistory document={document} />}
    <div className="modal-actions">
      {API_MODE && <a className="button secondary" href={`/api/documents/${document.id}/file`} download={document.name}><Download size={16} /> Descargar original</a>}
      {(format !== "Texto" || document.original_extraction || !API_MODE) && <button className="button secondary" onClick={() => downloadText(document.name.replace(/\.[^.]+$/, "") + ".txt", document.text)}>Descargar texto</button>}
      <button className="button primary" disabled={busy} onClick={onClose}>Cerrar</button>
    </div>
  </Modal>;
}

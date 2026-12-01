import { useEffect, useState } from "react";
import { Clock3, RefreshCw } from "lucide-react";
import { api, API_MODE } from "./api";
import type { Document, DocumentReviewEntry } from "./types";

const labels = { scan: "Primera lectura", reanalyze: "Nueva lectura con IA", compare: "Comparación de datos", correction: "Corrección manual" };
const dates = new Intl.DateTimeFormat("es-MX", { dateStyle: "medium", timeStyle: "short" });

export default function DocumentReviewHistory({ document }: { document: Document }) {
  const [expanded, setExpanded] = useState(false);
  const [items, setItems] = useState<DocumentReviewEntry[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [refresh, setRefresh] = useState(0);
  useEffect(() => {
    if (!expanded || !API_MODE) return;
    let active = true;
    setLoading(true); setError("");
    api.documentReviews(document.id).then(value => { if (active) setItems(value); })
      .catch(e => { if (active) setError((e as Error).message); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [document, expanded, refresh]);
  if (!API_MODE) return null;
  return <details className="document-review-history" open={expanded} onToggle={event => setExpanded(event.currentTarget.open)}>
    <summary><Clock3 size={17} /> Historial de revisiones</summary>
    <div className="review-history-heading"><p className="small muted">Lecturas, comparaciones y correcciones guardadas de este documento.</p><button type="button" className="text-button" disabled={loading} onClick={() => setRefresh(value => value + 1)}><RefreshCw size={14} /> Actualizar historial</button></div>
    {loading && <p role="status">Cargando revisiones…</p>}
    {error && <p className="form-error" role="alert">{error}</p>}
    {!loading && !error && !items.length && <p className="small muted">Aún no hay revisiones guardadas. Analiza o compara el documento para registrar una.</p>}
    {!!items.length && <ol className="review-history-list">{items.map(item => <li key={item.id}>
      <div className="review-history-title"><strong>{labels[item.action] || item.action}</strong><time dateTime={item.created_at}>{dates.format(new Date(item.created_at))}</time></div>
      {item.scan_error ? <p className="form-error">Lectura no completada: {item.scan_error}</p> : <span className={`review-badge ${!item.review ? "pending" : item.review.status === "observed" ? "clear" : "warning"}`}>{!item.review ? "Texto actualizado" : item.review.status === "observed" ? "Sin diferencias detectadas" : "Con observaciones"}</span>}
      {item.review?.issues.filter(issue => issue.severity === "warning").map(issue => <p className="small review-history-warning" key={issue.code}>{issue.message}</p>)}
      {item.correction_reason && <p className="small">Motivo: {item.correction_reason}</p>}
      {item.fields && <details className="review-history-fields"><summary>Datos de esta revisión</summary><dl className="extracted-fields">{([['full_name', 'Nombre'], ['curp', 'CURP'], ['birth_date', 'Nacimiento'], ['address', 'Domicilio'], ['expiry_date', 'Vigencia']] as const).map(([key, label]) => <div key={key}><dt>{label}</dt><dd>{item.fields?.[key] || "No leído"}</dd></div>)}</dl></details>}
      <p className="small muted">Revisión de lectura {item.extraction_revision}{item.generation && (item.action === "scan" || item.action === "reanalyze") ? ` · ${item.generation.model}` : " · Sin nueva llamada a IA"}</p>
    </li>)}</ol>}
  </details>;
}

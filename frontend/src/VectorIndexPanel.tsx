import { useEffect, useRef, useState } from "react";
import { api, API_MODE } from "./api";
import { aiProviderLabel, isCloudAI } from "./aiProvider";
import type { Document, VectorIndexStatus } from "./types";
import RequestProgress from "./RequestProgress";

type Props = {
  caseId: string;
  documents: Document[];
  disabled?: boolean;
  onBusyChange?: (value: boolean) => void;
};

export default function VectorIndexPanel({ caseId, documents, disabled, onBusyChange }: Props) {
  const [status, setStatus] = useState<VectorIndexStatus | null>(null);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [consent, setConsent] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const currentCase = useRef(caseId);
  currentCase.current = caseId;
  useEffect(() => {
    let active = true;
    setStatus(null); setError(""); setConsent(false);
    if (!caseId || !API_MODE) return;
    setLoading(true);
    api.vectorIndex(caseId).then(value => { if (active) setStatus(value); })
      .catch(e => { if (active) setError((e as Error).message); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [caseId, documents, refresh]);
  useEffect(() => setConsent(false), [status?.provider, status?.model]);

  async function prepare() {
    if (!caseId || !consent || busy || disabled || !status || !isCloudAI(status.provider)) return;
    const requestedCase = caseId;
    setBusy(true); onBusyChange?.(true); setError("");
    try {
      const result = await api.prepareVectorIndex(requestedCase);
      if (currentCase.current === requestedCase) { setStatus(result); setConsent(false); }
    } catch (e) {
      if (currentCase.current === requestedCase) setError((e as Error).message);
    } finally {
      setBusy(false); onBusyChange?.(false);
    }
  }

  const ready = !!status && status.total_documents > 0 && status.indexed_documents === status.total_documents;
  return <section className="vector-index-panel" aria-labelledby="vector-index-heading">
    <div className="vector-index-heading"><div><h2 id="vector-index-heading">Búsqueda semántica del expediente</h2>
      <p>Prepara tus documentos una vez para encontrar fragmentos por significado. En el chat seguirás eligiendo qué documentos consultar.</p></div>
      {caseId && API_MODE && <button className="button secondary" disabled={busy || loading || disabled} onClick={() => setRefresh(n => n + 1)}>Actualizar estado</button>}
    </div>
    {!API_MODE ? <p>Esta función requiere la aplicación con cuentas.</p> : !caseId ? <p>Selecciona el expediente en «Expediente para el documento».</p> : <>
      {loading && <p role="status">Comprobando los documentos preparados…</p>}
      {status && <>
        <p className="vector-index-summary"><strong>{status.indexed_documents} de {status.total_documents} documentos preparados</strong><span>{status.indexed_chunks} fragmentos · {aiProviderLabel(status.provider)}</span></p>
        {status.detail && <p className="small muted">{status.detail}</p>}
        {status.documents.length > 0 && <ul className="vector-document-status">{status.documents.map(item => <li key={item.document_id}>
          <span>{documents.find(document => document.id === item.document_id)?.name || "Documento"}</span>
          <span className={`review-badge ${item.status === "ready" ? "clear" : "pending"}`}>{item.status === "ready" ? "Preparado" : item.status === "stale" ? "Requiere actualizar" : "Pendiente"}</span>
        </li>)}</ul>}
        {!status.total_documents && <p className="small muted">Añade documentos con texto. Para fotografías, completa primero su lectura con IA.</p>}
        {!ready && status.total_documents > 0 && isCloudAI(status.provider) && <>
          {status.total_documents - status.indexed_documents > 20 && <p className="small muted">Se preparan hasta 20 documentos por lote. Puedes repetir la preparación para continuar con los pendientes; los que ya están preparados se conservan.</p>}
          <label className="consent-field"><input type="checkbox" checked={consent} disabled={busy || disabled} onChange={e => setConsent(e.target.checked)} /><span>Autorizo enviar el texto completo de los documentos de este expediente a {aiProviderLabel(status.provider)} para preparar la búsqueda semántica. Confirmo que puedo utilizar estos documentos.</span></label>
          <button className="button primary" disabled={!consent || busy || disabled} onClick={() => void prepare()}>{busy ? "Preparando búsqueda…" : "Preparar búsqueda semántica"}</button>
        </>}
        {ready && <p role="status" className="small muted">La búsqueda está preparada. Los documentos que cambien deberán actualizarse.</p>}
      </>}
      {busy && <RequestProgress provider={aiProviderLabel(status?.provider)} label="Esperando preparación" />}
      {error && <p className="form-error" role="alert">{error}</p>}
    </>}
  </section>;
}

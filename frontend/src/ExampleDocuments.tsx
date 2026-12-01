import { useEffect, useRef, useState } from "react";
import { FileCheck2, FileWarning, FlaskConical, LoaderCircle } from "lucide-react";
import { api } from "./api";
import { Modal } from "./components";
import { aiProviderLabel, isKnownAI } from "./aiProvider";
import type { Document, ExampleKit, ServiceHealth } from "./types";
import { DocumentReviewDialog } from "./AccountWorkflows";
import RequestProgress from "./RequestProgress";

const names = { matching: "Datos coincidentes", mismatch: "Datos diferentes", expired: "Vigencia vencida" };
const comparisonFields = [
  { code: "PROFILE_FULL_NAME", key: "full_name", label: "Nombre" },
  { code: "PROFILE_CURP", key: "curp", label: "CURP" },
  { code: "PROFILE_BIRTH_DATE", key: "birth_date", label: "Nacimiento" },
] as const;

export function exampleResult(document: Document) {
  if (document.scan_error) return { label: "Lectura pendiente", tone: "warning" };
  if (!document.scan) return { label: "Sin analizar", tone: "pending" };
  const warnings = document.review?.issues.filter(issue => issue.severity === "warning" && !issue.code.startsWith("SCAN_WARNING_"));
  return document.scan.readable && warnings?.length === 0
    ? { label: "Sin diferencias detectadas", tone: "clear" }
    : { label: "Hay observaciones", tone: "warning" };
}

export default function ExampleDocuments({ health, onClose, onChanged }: {
  health: ServiceHealth | null; onClose: () => void; onChanged: (caseId: string) => Promise<void>;
}) {
  const [kit, setKit] = useState<ExampleKit | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [consent, setConsent] = useState(false);
  const [progress, setProgress] = useState(0);
  const [opened, setOpened] = useState<Document | null>(null);
  const [stopping, setStopping] = useState(false);
  const stop = useRef(false);
  const create = useRef<Promise<ExampleKit> | null>(null);
  const provider = health?.ai.provider;
  const providerReady = isKnownAI(provider) && !!health?.generation_enabled;
  useEffect(() => { setConsent(false); }, [provider]);
  useEffect(() => {
    let active = true;
    // Reuse the same request when React StrictMode checks this effect twice.
    create.current ??= api.createExamples();
    create.current.then(async result => {
      if (!active) return;
      setKit(result);
      await onChanged(result.case_id);
    }).catch(e => { if (active) setError((e as Error).message); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
    // Opening this dialog is the explicit action creating/reusing the practice kit.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function saved(document: Document) {
    setKit(previous => previous ? { ...previous, documents: previous.documents.map(item => item.id === document.id ? document : item) } : previous);
    setOpened(document);
    if (kit) await onChanged(kit.case_id);
  }

  async function analyze() {
    if (!kit || busy || !consent || !providerReady) return;
    setBusy(true); setError(""); setProgress(0); setStopping(false); stop.current = false;
    try {
      for (let index = 0; index < kit.documents.length; index++) {
        if (stop.current) break;
        setProgress(index + 1);
        const document = await api.reanalyzeDocument(kit.documents[index].id);
        setKit(previous => previous ? { ...previous, documents: previous.documents.map(item => item.id === document.id ? document : item) } : previous);
        await onChanged(kit.case_id);
        if (document.scan_error) {
          setError("La IA no completó esta lectura. Se conservó el intento en el historial. Abre el documento para reintentar.");
          break;
        }
      }
    } catch (e) { setError((e as Error).message); }
    finally { setBusy(false); setConsent(false); setStopping(false); }
  }

  return <Modal title="Documentos de práctica" onClose={() => { if (!loading && !busy) onClose(); }} wide>
    <p className="form-intro">Compara las tres imágenes ficticias con los datos de este titular.</p>
    {loading && <p role="status"><LoaderCircle size={17} className="is-spinning" /> Preparando documentos de ejemplo…</p>}
    {kit && <>
      <div className="example-reference"><FlaskConical size={21} /><div><strong>Titular de referencia</strong><span>{kit.reference_profile.full_name} · {kit.reference_profile.curp}</span><span>Nacimiento: {kit.reference_profile.birth_date}</span></div><span className="example-stamp">SIN VALIDEZ LEGAL</span></div>
      <div className="example-documents">{kit.documents.map(document => {
        const result = exampleResult(document);
        const issues = document.review?.issues.filter(issue => issue.severity === "warning") || [];
        const differences = comparisonFields.filter(field => issues.some(issue => issue.code === field.code));
        const remaining = issues.filter(issue => !differences.some(field => field.code === issue.code));
        return <article className={`example-document-card ${result.tone}`} key={document.id}>
          <img src={`/api/documents/${document.id}/file`} alt={`Documento ficticio: ${document.example ? names[document.example.scenario] : document.name}`} />
          <div><h3>{document.example ? names[document.example.scenario] : document.name}</h3><p className="small muted">Esperado: {document.example?.expected || "Revisar datos"}</p>
            <span className={`review-badge ${result.tone}`}>{result.tone === "clear" ? <FileCheck2 size={15} /> : result.tone === "warning" ? <FileWarning size={15} /> : null}{result.label}</span>
            {!!differences.length && <table className="example-comparison" aria-label="Diferencias encontradas">
              <thead><tr><th>Campo</th><th>Leído</th><th>Referencia</th></tr></thead>
              <tbody>{differences.map(field => <tr key={field.key}><th scope="row">{field.label}</th><td>{document.scan?.[field.key]}</td><td>{kit.reference_profile[field.key]}</td></tr>)}</tbody>
            </table>}
            {!!remaining.length && <ul className="example-issues">{remaining.map(issue => <li key={issue.code}>{issue.code === "EXPIRED" && document.scan?.expiry_date ? `Venció el ${document.scan.expiry_date}.` : issue.message}</li>)}</ul>}
            <button className="button secondary" disabled={busy} onClick={() => setOpened(document)}>Revisar documento</button>
          </div>
        </article>;
      })}</div>
      {providerReady ? <label className="consent-field"><input type="checkbox" checked={consent} disabled={busy} onChange={e => setConsent(e.target.checked)} /><span>Autorizo enviar estas imágenes de práctica a {aiProviderLabel(provider)} para analizarlas.</span></label> : <p className="small muted">Comprueba el proveedor de IA en Configuración para analizar los ejemplos.</p>}
      {busy && <><RequestProgress key={progress} provider={aiProviderLabel(provider)} label={`Analizando ${progress} de ${kit.documents.length}`} /><button className="text-button" disabled={stopping} onClick={() => { stop.current = true; setStopping(true); }}>Detener después de esta lectura</button>{stopping && <p className="small muted">La lectura actual terminará y se guardará antes de detenerse.</p>}</>}
    </>}
    {error && <p className="form-error" role="alert">{error}</p>}
    <div className="modal-actions"><button type="button" className="button secondary" disabled={loading || busy} onClick={onClose}>Cerrar ejemplos</button>{kit && <button className="button primary" disabled={busy || !consent || !providerReady} onClick={() => void analyze()}>Analizar ejemplos con IA</button>}</div>
    {opened && <DocumentReviewDialog document={opened} health={health} onClose={() => setOpened(null)} onSaved={saved} />}
  </Modal>;
}

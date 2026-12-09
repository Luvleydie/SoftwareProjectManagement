import { useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, ZoomIn, ZoomOut } from "lucide-react";
import type { Document } from "./types";
import "./documentViewer.css";

export function fileFormat(document: Document) {
  if (document.mime_type?.startsWith("image/")) return "Foto";
  if (document.mime_type === "application/pdf" || /\.pdf$/i.test(document.name)) return "PDF";
  if (document.mime_type?.includes("wordprocessingml") || /\.docx$/i.test(document.name)) return "Word";
  return "Texto";
}

export function isPracticeFile(document: Document) {
  return !!(document.example || document.procedure_sample ||
    document.text?.startsWith("DOCUMENTO DE PRÁCTICA · DATOS FICTICIOS\n"));
}

export default function DocumentOriginal({ document }: { document: Document }) {
  const format = fileFormat(document);
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(0);
  const [image, setImage] = useState("");
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [zoom, setZoom] = useState(false);
  const viewport = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (format !== "PDF" && format !== "Foto") return;
    const abort = new AbortController();
    let objectUrl = "";
    async function load() {
      setImage(""); setError("");
      try {
        const url = format === "PDF" ? `/api/documents/${document.id}/preview?page=${page}` : `/api/documents/${document.id}/file`;
        const response = await fetch(url, { credentials: "same-origin", cache: "no-store", signal: abort.signal });
        if (!response.ok) {
          const failure = await response.json().catch(() => null);
          throw new Error(typeof failure?.detail === "string" ? failure.detail : "No se pudo cargar la vista original.");
        }
        const blob = await response.blob();
        if (abort.signal.aborted) return;
        if (!["image/jpeg", "image/png", "image/webp"].includes(blob.type)) throw new Error("El archivo no contiene una imagen visible.");
        const count = Number(response.headers.get("X-Page-Count"));
        if (format === "PDF" && (!Number.isSafeInteger(count) || count < page)) throw new Error("No se pudo identificar la página del PDF.");
        objectUrl = URL.createObjectURL(blob);
        setImage(objectUrl);
        setPages(format === "PDF" ? count : 1);
        viewport.current?.scrollTo(0, 0);
      } catch (e) {
        if (!abort.signal.aborted) setError(e instanceof TypeError ? "No se pudo conectar para abrir el original." : (e as Error).message);
      }
    }
    void load();
    return () => { abort.abort(); if (objectUrl) URL.revokeObjectURL(objectUrl); };
  }, [document.id, format, page, attempt]);

  if (format === "Texto") return <pre className="document-text original-text">{document.original_extraction?.text ?? document.text}</pre>;
  return <section className="original-preview" aria-label="Vista original del documento">
    <div className="original-tools">
      {format === "PDF" ? <div className="original-paging">
        <button type="button" className="icon-button" aria-label="Página anterior" disabled={page <= 1} onClick={() => setPage(n => n - 1)}><ChevronLeft size={16} /></button>
        <span aria-live="polite">Página {page}{pages > 0 && ` de ${pages}`}</span>
        <button type="button" className="icon-button" aria-label="Página siguiente" disabled={!pages || page >= pages} onClick={() => setPage(n => n + 1)}><ChevronRight size={16} /></button>
      </div> : <strong>Foto guardada</strong>}
      <button type="button" className="text-button" disabled={!image || !!error} aria-pressed={zoom} onClick={() => setZoom(v => !v)}>
        {zoom ? <ZoomOut size={16} /> : <ZoomIn size={16} />}{zoom ? "Ajustar al ancho" : "Ampliar"}
      </button>
    </div>
    {error ? <p className="form-error" role="alert">{error} <button type="button" className="text-button" onClick={() => setAttempt(n => n + 1)}>Reintentar</button></p>
      : !image ? <p className="original-loading" role="status">Abriendo {format === "Foto" ? "la foto" : "la página"}…</p>
      : <div ref={viewport} className={`original-viewport${zoom ? " zoomed" : ""}`} tabIndex={0} aria-label="Área de lectura">
        <img src={image} alt={format === "Foto" ? `Foto guardada: ${document.name}` : `Página ${page} de ${document.name}`}
          onError={() => setError("El navegador no pudo mostrar la imagen.")} />
      </div>}
  </section>;
}

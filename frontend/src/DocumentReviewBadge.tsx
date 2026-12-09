import { useEffect, useRef } from "react";
import { Check, Clock3, PencilLine } from "lucide-react";
import type { Document, DocumentReviewEntry } from "./types";

export type ReviewGroup = "attention" | "unread" | "clear" | "text";

export function reviewResult(document: Document, revision?: DocumentReviewEntry): {
  label: string; tone: "warning" | "pending" | "clear"; group: ReviewGroup;
} {
  if (revision ? revision.scan_error : document.scan_error) {
    return { label: "Lectura no completada", tone: "warning", group: "unread" };
  }
  if (!document.mime_type?.startsWith("image/")) {
    return { label: revision ? "Texto actualizado" : "Texto disponible", tone: "pending", group: "text" };
  }

  const review = revision ? revision.review : document.review;
  const fields = revision ? revision.fields : document.scan;
  const readable = revision ? revision.readable : document.scan?.readable;
  if (!fields || !review || review.issues.some(issue => issue.code === "PENDING_SCAN")) {
    return { label: "Sin analizar", tone: "pending", group: "unread" };
  }
  const warnings = review.issues.filter(issue => issue.severity === "warning");
  if (document.example) {
    // The provider can flag a clearly legible card as fictitious. Report the
    // field comparison separately while all original warnings remain visible.
    const complete = fields.full_name && fields.curp && fields.birth_date && fields.expiry_date;
    if (complete && readable === true && warnings.every(issue => issue.code.startsWith("SCAN_WARNING_"))) {
      return { label: warnings.length ? "Coinciden los datos leídos" : "Sin diferencias detectadas", tone: "clear", group: "clear" };
    }
  } else if (readable === true && review.status === "observed" && warnings.length === 0) {
    return { label: "Sin diferencias detectadas", tone: "clear", group: "clear" };
  }
  return { label: "Hay observaciones", tone: "warning", group: "attention" };
}

export default function DocumentReviewBadge({ document, revision }: { document: Document; revision?: DocumentReviewEntry }) {
  const result = reviewResult(document, revision);
  return <span className={`review-badge ${result.group === "unread" ? "pending" : result.tone}`}>{result.label}</span>;
}

/** A new review changes the sequence; opening a saved result keeps the mark still. */
export function ReviewStamp({ document, sequence = 0 }: { document: Document; sequence?: number }) {
  const { label, tone } = reviewResult(document);
  const stamp = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    if (!sequence) return;
    // The action can be at the bottom of a long dialog or inside the camera dialog that just closed.
    const frame = requestAnimationFrame(() => stamp.current?.scrollIntoView({ block: "nearest", behavior: "instant" }));
    return () => cancelAnimationFrame(frame);
  }, [document.id, sequence]);
  if (tone === "pending") return <DocumentReviewBadge document={document} />;
  const mark = document.scan_error ? "incomplete" : tone;
  const Icon = mark === "clear" ? Check : mark === "warning" ? PencilLine : Clock3;
  return <span ref={stamp} key={sequence} className={`review-stamp stamp-${mark}`} data-fresh={sequence > 0}>
    <Icon size={20} aria-hidden="true" /><span>{label}</span>
  </span>;
}

export function PhotoReceipt({ document, onOpen }: { document: Document | null; onOpen: (document: Document) => void }) {
  const issue = document && reviewResult(document).tone === "warning"
    ? document.scan_error || document.review?.issues.find(item => item.severity === "warning")?.message
    : undefined;
  return <div aria-live="polite" aria-atomic="true">{document && (
    <div className="photo-receipt" key={document.id}>
      <ReviewStamp document={document} sequence={1} />
      <div className="receipt-document"><strong>{document.name}</strong>{issue && <p>{issue}</p>}</div>
      <button type="button" className="text-button" onClick={() => onOpen(document)}>Ver revisión</button>
    </div>
  )}</div>;
}

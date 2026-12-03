import type { Document, DocumentReviewEntry } from "./types";

export function reviewResult(document: Document, revision?: DocumentReviewEntry) {
  if (revision ? revision.scan_error : document.scan_error) {
    return { label: "Lectura no completada", tone: "warning" };
  }
  if (!document.mime_type?.startsWith("image/")) {
    return { label: revision ? "Texto actualizado" : "Texto disponible", tone: "pending" };
  }

  const review = revision ? revision.review : document.review;
  const fields = revision ? revision.fields : document.scan;
  const readable = revision ? revision.readable : document.scan?.readable;
  if (!fields || !review || review.issues.some(issue => issue.code === "PENDING_SCAN")) {
    return { label: "Sin analizar", tone: "pending" };
  }
  const warnings = review.issues.filter(issue => issue.severity === "warning");
  if (document.example) {
    // The provider can flag a clearly legible card as fictitious. Report the
    // field comparison separately while all original warnings remain visible.
    const complete = fields.full_name && fields.curp && fields.birth_date && fields.expiry_date;
    if (complete && readable === true && warnings.every(issue => issue.code.startsWith("SCAN_WARNING_"))) {
      return { label: warnings.length ? "Coinciden los datos leídos" : "Sin diferencias detectadas", tone: "clear" };
    }
  } else if (readable !== false && review.status === "observed" && warnings.length === 0) {
    return { label: "Sin diferencias detectadas", tone: "clear" };
  }
  return { label: "Hay observaciones", tone: "warning" };
}

export default function DocumentReviewBadge({ document, revision }: { document: Document; revision?: DocumentReviewEntry }) {
  const result = reviewResult(document, revision);
  return <span className={`review-badge ${result.tone}`}>{result.label}</span>;
}

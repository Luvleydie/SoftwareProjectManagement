import { describe, expect, it } from "vitest";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { PhotoReceipt, ReviewStamp, reviewResult } from "./DocumentReviewBadge";
import type { Document, DocumentReviewEntry } from "./types";

const photo: Document = {
  id: "doc", case_id: "case", name: "practica.jpg", size: 500, text: "", created_at: "",
  mime_type: "image/jpeg", example: { scenario: "matching", title: "Datos coincidentes", expected: "Coincidencia" },
  scan: {
    readable: true, document_kind: "identification", full_name: "Ana", curp: "LOGA900101MDFPRN09",
    birth_date: "1990-01-01", address: "", expiry_date: "2099-12-31", confidence: 0.95,
    summary: "", warnings: ["Tarjeta ficticia"],
  },
  review: { status: "needs_review", checked_at: "", issues: [
    { code: "SCAN_WARNING_0", severity: "warning", message: "Tarjeta ficticia" },
  ] },
};

describe("Resultado visible de la revisión", () => {
  it("distingue una coincidencia de práctica aunque la IA observe que la tarjeta es ficticia", () => {
    expect(reviewResult(photo).label).toBe("Coinciden los datos leídos");
    expect(reviewResult({ ...photo, example: undefined }).tone).toBe("warning");
  });

  it("reserva el resultado de coincidencia para lecturas completas y legibles", () => {
    expect(reviewResult({ ...photo, scan: { ...photo.scan!, curp: "" } }).tone).toBe("warning");
    expect(reviewResult({ ...photo, scan: { ...photo.scan!, readable: false } }).tone).toBe("warning");
    expect(reviewResult({ ...photo, scan_error: "Tiempo agotado" }).tone).toBe("warning");
  });

  it("conserva el resultado histórico aunque la lectura actual ya coincida", () => {
    const previous: DocumentReviewEntry = {
      id: "revision", document_id: photo.id, action: "reanalyze", created_at: "", extraction_revision: 1,
      readable: true, fields: { ...photo.scan!, full_name: "Beatriz" },
      review: { status: "needs_review", checked_at: "", issues: [
        { severity: "warning", code: "PROFILE_FULL_NAME", message: "El nombre difiere." },
      ] },
    };
    expect(reviewResult(photo, previous).tone).toBe("warning");
    expect(reviewResult(photo).tone).toBe("clear");
    const legacy = { ...previous, readable: undefined, review: { ...photo.review!, status: "observed" as const, issues: [] } };
    expect(reviewResult({ ...photo, example: undefined }, legacy).tone).toBe("warning");
  });

  it("muestra una lectura interrumpida sin marcar como incorrecta la foto de una lectura anterior", () => {
    const document = { ...photo, scan_error: "La lectura se interrumpió." };
    const markup = renderToStaticMarkup(createElement(PhotoReceipt, { document, onOpen: () => {} }));
    expect(markup).toContain("stamp-incomplete");
    expect(markup).toContain(document.scan_error);
    expect(markup).not.toMatch(/stamp-clear|stamp-warning/);
  });

  it("reserva el sello para fotos revisadas y lo mantiene quieto al abrir una guardada", () => {
    const render = (document: Document) => renderToStaticMarkup(createElement(ReviewStamp, { document }));
    expect(render({ ...photo, scan: undefined })).not.toContain("review-stamp");
    expect(render({ ...photo, mime_type: "text/plain" })).not.toContain("review-stamp");
    expect(render(photo)).toContain('data-fresh="false"');
  });

  it("clasifica cada documento por el resultado actual aun si falla una lectura posterior", () => {
    expect(reviewResult(photo).group).toBe("clear");
    expect(reviewResult({ ...photo, example: undefined }).group).toBe("attention");
    expect(reviewResult({ ...photo, scan_error: "Tiempo agotado" }).group).toBe("unread");
    expect(reviewResult({ ...photo, scan: null }).group).toBe("unread");
    expect(reviewResult({ ...photo, mime_type: undefined }).group).toBe("text");
  });
});

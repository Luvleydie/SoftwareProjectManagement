import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, expect, it, vi } from "vitest";
import { api } from "./api";
import { ReadinessVerdict } from "./ProceduresView";
import { PreparationSummary } from "./PreparationSummary";
import type { Checklist, Procedure, ReadinessReport } from "./types";

const sample: ReadinessReport = {
  case_id: "expediente", procedure_id: "acta-nacimiento", practice: true,
  status: "ready", items: [], confirmations: [], next_step: "Continúa en el portal oficial.",
  checked_at: "2026-12-08T12:00:00Z", generation: null,
};

afterEach(() => vi.unstubAllGlobals());

it("distingue la simulación, la revisión local y los requisitos pendientes", () => {
  const ready = renderToStaticMarkup(<ReadinessVerdict report={sample} />);
  expect(ready).toContain("Resultado de práctica · Listo para iniciar el trámite");
  expect(ready).toContain("Comprobación local");
  const missing = renderToStaticMarkup(<ReadinessVerdict report={{ ...sample, practice: false, status: "incomplete" }} />);
  expect(missing).toContain("Todavía falta información");
  expect(missing).not.toContain("Listo para iniciar");
  expect(missing).not.toContain("Resultado de práctica");
});

it("separa abrir un ejemplo, leer su resultado y autorizar una revisión nueva", async () => {
  const fetcher = vi.fn()
    .mockResolvedValueOnce(new Response(JSON.stringify({ case_id: "expediente", created: false })))
    .mockResolvedValueOnce(new Response("null"))
    .mockResolvedValueOnce(new Response(JSON.stringify(sample)))
    .mockResolvedValueOnce(new Response(JSON.stringify(sample)));
  vi.stubGlobal("fetch", fetcher);
  await api.openProcedureExample("acta-nacimiento");
  await api.readiness("expediente");
  await api.reviewReadiness("expediente", ["llave-mx"], true);
  await api.reviewReadiness("expediente", ["llave-mx", "medio-pago"], false, true);
  expect(fetcher.mock.calls.map(([url]) => url)).toEqual([
    "/api/procedures/acta-nacimiento/example", "/api/cases/expediente/readiness", "/api/cases/expediente/readiness",
    "/api/cases/expediente/readiness",
  ]);
  expect(fetcher.mock.calls[1][1].method || "GET").toBe("GET");
  expect(JSON.parse(fetcher.mock.calls[2][1].body)).toEqual({ consent: true, confirmations: ["llave-mx"], confirmations_only: false });
  expect(JSON.parse(fetcher.mock.calls[3][1].body)).toEqual({ consent: false, confirmations: ["llave-mx", "medio-pago"], confirmations_only: true });
});

const guide: Procedure = { id: "acta-nacimiento", title: "Copia", matter: "", description: "", authority: "", scope: "", requirements: [], steps: [], sources: [], reviewed_at: "",
  confirmations: [{ id: "llave", label: "Tengo Llave MX." }] };
const fileRequest = { id: "prueba", label: "Identificación", description: "", required: true, status: "needs_review" as const, document_ids: ["doc"] };
const checklist: Checklist = { procedure: guide, items: [fileRequest, { ...fileRequest, id: "apoyo", label: "Respaldo", required: false, document_ids: [] }],
  missing_required: 0, needs_review: 1, ready: false, disclaimer: "" };

it("separa reunir lo obligatorio, confirmarlo y comprobarlo", () => {
  const pending = renderToStaticMarkup(<PreparationSummary checklist={checklist} confirmed={[]} report={null} />);
  expect(pending).toContain("1 de 2 requisitos obligatorios reunidos");
  expect(pending).toContain("Ir a la confirmación");
  const gathered = renderToStaticMarkup(<PreparationSummary checklist={checklist} confirmed={["llave"]} report={null} />);
  expect(gathered).toContain("2 de 2 requisitos obligatorios reunidos");
  expect(gathered).toContain("Ir a la revisión");
  expect(gathered).not.toContain("requisitos obligatorios correctos");
});

it("dirige a corregir la evidencia observada aunque también falte una confirmación", () => {
  const report: ReadinessReport = { ...sample, status: "incomplete", items: [
    { id: "prueba", label: "Identificación", required: true, status: "issue", detail: "Titular distinto.", document_ids: ["doc"] },
    { id: "llave", label: "Tengo Llave MX.", required: true, status: "missing", detail: "", document_ids: [] },
  ] };
  const html = renderToStaticMarkup(<PreparationSummary checklist={checklist} confirmed={[]} report={report} />);
  expect(html).toContain("0 de 2 requisitos obligatorios correctos");
  expect(html).toContain("Corregir requisito");
  expect(html).toContain("Identificación");
});

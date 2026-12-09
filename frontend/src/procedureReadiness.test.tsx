import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, expect, it, vi } from "vitest";
import { api } from "./api";
import { ReadinessVerdict } from "./ProceduresView";
import type { ReadinessReport } from "./types";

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
    .mockResolvedValueOnce(new Response(JSON.stringify(sample)));
  vi.stubGlobal("fetch", fetcher);
  await api.openProcedureExample("acta-nacimiento");
  await api.readiness("expediente");
  await api.reviewReadiness("expediente", ["llave-mx"], true);
  expect(fetcher.mock.calls.map(([url]) => url)).toEqual([
    "/api/procedures/acta-nacimiento/example", "/api/cases/expediente/readiness", "/api/cases/expediente/readiness",
  ]);
  expect(fetcher.mock.calls[1][1].method || "GET").toBe("GET");
  expect(JSON.parse(fetcher.mock.calls[2][1].body)).toEqual({ consent: true, confirmations: ["llave-mx"] });
});

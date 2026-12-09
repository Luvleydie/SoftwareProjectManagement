import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { PhotoUpload, DocumentReviewDialog } from "./AccountWorkflows";
import ConsultationView from "./ConsultationView";
import ServiceStatus from "./ServiceStatus";
import { aiProviderLabel, isKnownAI } from "./aiProvider";
import type { ServiceHealth, Consultation, Document, Workspace } from "./types";

const workspace: Workspace = { cases: [], documents: [], consultations: [], drafts: [] };
const savedPhoto: Document = {
  id: "saved-photo", case_id: "case", name: "Prueba sintética.jpg", size: 10,
  text: "", created_at: "2026-11-24T12:00:00Z", mime_type: "image/jpeg",
};
const noop = () => {};
const saved = async () => {};

function status(provider: ServiceHealth["ai"]["provider"]): ServiceHealth {
  return {
    status: "ok", version: "test", database: { connected: true, engine: "mysql", port: 3306 },
    ai: { provider, model: "test-model", available: true, configured: true, verified: false },
    generation_enabled: true, legal_corpus_ready: true,
  };
}

function chat(health: ServiceHealth | null) {
  return renderToStaticMarkup(<ConsultationView data={workspace} selectedCase=""
    initialQuestion="¿Qué necesito?" onSubmit={async () => { throw new Error("No debe enviarse"); }}
    onUpload={async () => { throw new Error("Sin archivo"); }} onCreateCase={noop} notify={noop} health={health} />);
}

describe("Consentimiento según el proveedor real", () => {
  it.each([["openai", "OpenAI"], ["gemini", "Gemini (Google)"]] as const)(
    "%s se identifica antes de enviar chat, fotos o reanálisis", (provider, label) => {
      const health = status(provider);
      const chatHtml = chat(health);
      expect(chatHtml).toContain(`Autorizo enviar a ${label} mis mensajes`);
      expect(chatHtml).toMatch(/<button[^>]*disabled=""[^>]*>Enviar<\/button>/);
      expect(chatHtml).not.toMatch(/<input(?=[^>]*type="checkbox")[^>]*checked=/);
      const photoHtml = renderToStaticMarkup(<PhotoUpload cases={[]} onClose={noop} onSaved={saved} health={health} />);
      expect(photoHtml).toContain(`enviar esta imagen a ${label} en la nube`);
      const reviewHtml = renderToStaticMarkup(<DocumentReviewDialog document={savedPhoto} onClose={noop} onSaved={saved} health={health} />);
      expect(reviewHtml).toContain(`volver a enviar esta foto a ${label} en la nube`);
      expect(reviewHtml).toMatch(/<button[^>]*disabled=""[^>]*>Volver a escanear<\/button>/);
    },
  );

  it("bloquea un proveedor local devuelto por una API antigua", () => {
    // Runtime responses from an old server can violate the current API type.
    const health = { ...status("unknown"), ai: { ...status("unknown").ai, provider: "ollama", verified: true } } as unknown as ServiceHealth;
    expect(isKnownAI("ollama")).toBe(false);
    expect(aiProviderLabel("ollama")).toBe("Proveedor de IA no admitido");
    expect(chat(health)).not.toContain("Autorizo enviar a");
    expect(chat(health)).toMatch(/<button[^>]*disabled=""[^>]*>Enviar<\/button>/);
    const photoHtml = renderToStaticMarkup(<PhotoUpload cases={[]} onClose={noop} onSaved={saved} health={health} />);
    expect(photoHtml).not.toContain("Autorizo");
    expect(photoHtml).not.toContain("Ollama");
    expect(photoHtml).toMatch(/<button[^>]*disabled=""[^>]*>Guardar y analizar foto<\/button>/);
    const reviewHtml = renderToStaticMarkup(<DocumentReviewDialog document={savedPhoto} onClose={noop} onSaved={saved} health={health} />);
    expect(reviewHtml).not.toContain("Autorizo");
    expect(reviewHtml).toMatch(/<button[^>]*disabled=""[^>]*>Volver a escanear<\/button>/);
    const serviceHtml = renderToStaticMarkup(<ServiceStatus health={health} error="" loading={false} onRefresh={saved} />);
    expect(serviceHtml).toContain("Proveedor de IA no admitido · No disponible");
    expect(serviceHtml).not.toContain("Generación verificada");
  });

  it.each([null, status("unknown")])("bloquea el envío cuando no se ha identificado el proveedor", health => {
    expect(chat(health)).toMatch(/<button[^>]*disabled=""[^>]*>Enviar<\/button>/);
    const reviewHtml = renderToStaticMarkup(<DocumentReviewDialog document={savedPhoto} onClose={noop} onSaved={saved} health={health} />);
    expect(reviewHtml).toContain("identificar el proveedor que recibirá la foto");
    expect(reviewHtml).toMatch(/<button[^>]*disabled=""[^>]*>Volver a escanear<\/button>/);
  });

  it("el estado muestra Gemini configurado sin fingir generación verificada", () => {
    const html = renderToStaticMarkup(<ServiceStatus health={status("gemini")} error="" loading={false} onRefresh={saved} />);
    expect(html).toContain("Gemini (Google) · Configurado");
    expect(html).not.toContain("Generación verificada");
  });

  it("un PDF importado muestra texto y descarga sin tratarlo como una foto", () => {
    const html = renderToStaticMarkup(<DocumentReviewDialog
      document={{ ...savedPhoto, name: "Contrato.pdf", mime_type: "application/pdf", text: "Texto extraído de prueba" }}
      initialTab="text"
      onClose={noop} onSaved={saved} health={status("gemini")} />);
    expect(html).toContain("Vista original");
    expect(html).toContain("Texto extraído de prueba");
    expect(html).toContain("Descargar original");
    expect(html).not.toContain("<img");
    expect(html).not.toContain("Volver a escanear");
    expect(html).not.toContain("Autorizo");
  });

  it("el visor del PDF se abre sin depender del proveedor de IA", () => {
    const html = renderToStaticMarkup(<DocumentReviewDialog
      document={{ ...savedPhoto, name: "Prueba.pdf", mime_type: "application/pdf", text: "" }}
      onClose={noop} onSaved={saved} health={null} />);
    expect(html).toContain("Página siguiente");
    expect(html).toContain("Descargar original");
    expect(html).not.toContain("Volver a escanear");
  });
});

it("ordena las conversaciones por su última actividad y muestra un botón por hilo", () => {
  const turn = (question: string, conversation_id: string, created_at: string): Consultation => ({
    id: question, conversation_id, question, created_at, case_id: "", outcome: "INSUFFICIENT_EVIDENCE",
    citations: [], answer: "Texto de prueba", disclaimer: "Ejemplo.",
    context: { id: "", name: "Prueba", country: "México", region: "", locality: "", date: "", matter: "", context: "", status: "En preparación" },
  });
  const consultations = [
    turn("Seguimiento de A", "a", "2026-12-08"),
    turn("Consulta B", "b", "2026-12-07"),
    turn("Inicio de A", "a", "2026-12-06"),
  ];
  const html = renderToStaticMarkup(<ConsultationView data={{ ...workspace, consultations }}
    selectedCase="" initialQuestion="" onSubmit={async () => consultations[0]}
    onUpload={async () => savedPhoto} onCreateCase={noop} notify={noop} health={status("gemini")} />);
  const sidebar = html.slice(0, html.indexOf("</aside>"));
  expect(sidebar).toMatch(/Seguimiento de A.*Consulta B/);
  expect(sidebar).not.toContain("Inicio de A");
});

it("permite leer un hilo de riesgo guardado sin iniciar una consulta ni dar consentimiento", () => {
  const consultations: Consultation[] = [
    { id: "first", conversation_id: "risk-demo", question: "¿Qué reviso en mi ticket?", answer: "Compara los dos importes.",
      case_id: "", is_demo_script: true, created_at: "2026-12-01T10:00:00Z", citations: [], outcome: "DOCUMENT_REVIEW",
      context: { id: "", name: "", country: "México", region: "", locality: "", date: "", matter: "", context: "", status: "En preparación" },
      disclaimer: "", risk_findings: [{ title: "Cobro distinto", level: "medium", category: "possible_breach",
        exposure: "El cargo podría exceder el precio exhibido.", mitigation: "Conserva la etiqueta.", citation_indexes: [] }] },
  ];
  consultations.push({ ...consultations[0], id: "next", question: "¿Qué guardo?", answer: "Una copia del ticket.", created_at: "2026-12-01T11:00:00Z" });
  const props = { data: { ...workspace, consultations }, selectedCase: "", initialQuestion: "",
    health: status("gemini"), onCreateCase: noop, notify: noop,
    onSubmit: async (): Promise<Consultation> => { throw new Error("No iniciar una consulta al leer"); },
    onUpload: async () => savedPhoto };
  const personal = renderToStaticMarkup(<ConsultationView {...props} />);
  expect(personal).toContain("Riesgos · Ejemplo");
  expect(personal).not.toContain("Una copia del ticket.");
  const opened = renderToStaticMarkup(<ConsultationView {...props} initialThreadId="risk-demo" />);
  expect(opened).toContain("Una copia del ticket.");
  expect(opened).toContain("Riesgo medio");
  expect(opened).toContain("Conserva la etiqueta.");
  expect(opened).not.toMatch(/<input(?=[^>]*type="checkbox")[^>]*checked=/);
});

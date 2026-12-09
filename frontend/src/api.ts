import type {
  Case,
  Consultation, ConsultationMode, ChatExamplesCatalog,
  Document,
  Draft,
  DraftInput,
  ServiceHealth,
  User, PracticeProfile,
  Workspace,
  Checklist, Procedure, Profile, HistoryEntry, HistoryCategory, OfficialSource, VectorIndexStatus,
  CaseTask, ExtractionFields, ReadinessReport,
  ExampleKit, DocumentReviewEntry,
} from "./types";

export const API_MODE = import.meta.env.VITE_DATA_MODE !== "demo";
export class ApiError extends Error {
  constructor(message: string, public status: number) { super(message); }
}
let csrf = "";
const connectionError = "No se pudo conectar con Better Call Saul. Comprueba que el servidor esté en ejecución y vuelve a intentar.";
const sessionIndependent = new Set(["/auth/login", "/auth/register", "/auth/me", "/auth/demo-profiles", "/health", "/procedures", "/legal-sources", "/chat/examples"]);

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const requestToken = csrf;
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      ...options,
      credentials: "same-origin",
      headers: {
        ...(options.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
        ...(csrf ? { "X-CSRF-Token": csrf } : {}),
        ...options.headers,
      },
    });
  } catch {
    throw new ApiError(connectionError, 0);
  }
  const body = response.status === 204 ? undefined : response.ok
    ? await response.json()
    : await response.json().catch(() => null);
  const sessionBound = !sessionIndependent.has(path);
  if (sessionBound && requestToken !== csrf) {
    throw new ApiError("La sesión cambió durante la solicitud.", 409);
  }
  if (!response.ok) {
    if (response.status === 401 && sessionBound) {
      csrf = "";
      window.dispatchEvent(new Event("better-call-saul:session-expired"));
    }
    const detail = typeof body?.detail === "string" ? body.detail : body?.detail?.detail;
    if (typeof detail === "string" && detail.trim()) throw new ApiError(detail, response.status);
    const message = [502, 503, 504].includes(response.status)
      ? connectionError
      : "No se pudo completar la operación. Revisa los datos e inténtalo de nuevo.";
    throw new ApiError(message, response.status);
  }
  return body as T;
}
export const api = {
  practiceProfiles: () => request<PracticeProfile[]>("/auth/demo-profiles"),
  async openPracticeProfile(id: string) {
    const result = await request<{ user: User; csrf: string }>(`/auth/demo-profiles/${encodeURIComponent(id)}`, { method: "POST" });
    csrf = result.csrf;
    return result.user;
  },
  chatExamples: () => request<ChatExamplesCatalog>("/chat/examples"),
  procedures: () => request<Procedure[]>("/procedures"),
  openProcedureExample: (slug: string) => request<{ case_id: string; created: boolean }>(
    `/procedures/${encodeURIComponent(slug)}/example`, { method: "POST" }),
  readiness: (caseId: string) => request<ReadinessReport | null>(`/cases/${encodeURIComponent(caseId)}/readiness`),
  setProcedureDocumentIncluded: (caseId: string, documentId: string, included: boolean) =>
    request<{ included: boolean }>(`/cases/${encodeURIComponent(caseId)}/documents/${encodeURIComponent(documentId)}/inclusion`,
      { method: "PUT", body: JSON.stringify({ included }) }),
  choosePracticeIdentity: (caseId: string, scenario: string) =>
    request<{ document_id: string }>(`/procedures/curp-correccion/example/${encodeURIComponent(caseId)}/identification`,
      { method: "PUT", body: JSON.stringify({ scenario }) }),
  reviewReadiness: (caseId: string, confirmations: string[], consent: boolean, confirmationsOnly = false) => request<ReadinessReport>(
    `/cases/${encodeURIComponent(caseId)}/readiness`, { method: "POST", body: JSON.stringify({ consent, confirmations, confirmations_only: confirmationsOnly }) }),
  legalSources: () => request<OfficialSource[]>("/legal-sources"),
  profile: () => request<Profile>("/profile"),
  saveProfile: (value: Profile) => request<Profile>("/profile", { method: "PUT", body: JSON.stringify(value) }),
  history: (filters: { category?: HistoryCategory | ""; case_id?: string; before?: string; limit?: number } = {}) => {
    const query = new URLSearchParams();
    for (const [key, value] of Object.entries(filters)) if (value) query.set(key, String(value));
    return request<HistoryEntry[]>(query.size ? `/history?${query}` : "/history");
  },
  createExamples: () => request<ExampleKit>("/examples", { method: "POST", body: JSON.stringify({}) }),
  documentReviews: (documentId: string) => request<DocumentReviewEntry[]>(`/documents/${documentId}/reviews`),
  checklist: (caseId: string) => request<Checklist>(`/cases/${caseId}/checklist`),
  vectorIndex: (caseId: string) => request<VectorIndexStatus>(`/cases/${encodeURIComponent(caseId)}/vector-index`),
  prepareVectorIndex: (caseId: string) => request<VectorIndexStatus>(`/cases/${encodeURIComponent(caseId)}/vector-index`, {
    method: "POST", body: JSON.stringify({ consent: true }),
  }),
  scanDocument: (value: {case_id: string; name: string; kind: string; image_data: string; consent: boolean; requirement_id?: string}) => request<Document>("/documents/scan", { method: "POST", body: JSON.stringify(value) }),
  reanalyzeDocument: (documentId: string) => request<Document>(`/documents/${documentId}/reanalyze`, { method: "POST", body: JSON.stringify({consent: true}) }),
  checkDocument: (documentId: string) => request<Document>(`/documents/${documentId}/check`, { method: "POST" }),
  correctExtraction: (documentId: string, value: { expected_revision: number; text: string; reason: string; fields?: ExtractionFields }) => request<Document>(`/documents/${documentId}/extraction`, { method: "PATCH", body: JSON.stringify(value) }),
  caseTasks: (caseId: string) => request<CaseTask[]>(`/cases/${caseId}/tasks`),
  createTask: (caseId: string, value: Pick<CaseTask, "title" | "notes" | "due_date">) => request<CaseTask>(`/cases/${caseId}/tasks`, { method: "POST", body: JSON.stringify(value) }),
  updateTask: (task: CaseTask) => request<CaseTask>(`/cases/${task.case_id}/tasks/${task.id}`, { method: "PATCH", body: JSON.stringify({ title: task.title, notes: task.notes, due_date: task.due_date, completed: task.completed, expected_revision: task.revision }) }),
  deleteTask: (task: CaseTask) => request<void>(`/cases/${task.case_id}/tasks/${task.id}?expected_revision=${task.revision}`, { method: "DELETE" }),
  async ingestDocument(caseId: string, file: File, requirementId?: string) {
    const body = new FormData();
    body.append("file", file);
    return request<{ document_id: string; workspace_document: Document }>(
      `/pipeline/ingest?case_id=${encodeURIComponent(caseId)}${requirementId ? "&requirement_id=" + encodeURIComponent(requirementId) : ""}`, { method: "POST", body },
    );
  },
  health: () => request<ServiceHealth>("/health"),
  async me() {
    const result = await request<{ user: User; csrf: string }>("/auth/me");
    csrf = result.csrf;
    return result.user;
  },
  async authenticate(
    mode: "login" | "register",
    values: { name: string; email: string; password: string },
  ) {
    const result = await request<{ user: User; csrf: string }>(
      `/auth/${mode}`,
      { method: "POST", body: JSON.stringify({ ...values, name: values.name.trim(), email: values.email.trim() }) },
    );
    csrf = result.csrf;
    return result.user;
  },
  async logout() {
    await request("/auth/logout", { method: "POST" });
    csrf = "";
  },
  workspace: () => request<Workspace>("/workspace"),
  ensureHistoryExamples: () => request<void>("/workspace/history-examples", { method: "POST" }),
  exportWorkspace: () => request<Workspace & { draft_versions: Draft[] }>("/workspace/export"),
  saveCase: (value: Case) =>
    request<Case>(`/cases/${value.id}`, {
      method: "PUT",
      body: JSON.stringify(value),
    }),
  deleteCase: (caseId: string) =>
    request<void>(`/cases/${caseId}`, { method: "DELETE" }),
  saveDocument: (value: Document) =>
    request<Document>("/documents", {
      method: "POST",
      body: JSON.stringify(value),
    }),
  uploadDocument: (file: File, caseId: string) =>
    request<Document>(`/cases/${caseId}/documents/upload?name=${encodeURIComponent(file.name)}`, {
      method: "POST", body: file, headers: { "Content-Type": "application/octet-stream" },
    }),
  deleteDocument: (docId: string) =>
    request<void>(`/documents/${docId}`, { method: "DELETE" }),
  consult: (caseId: string, question: string, documentIds: string[], mode: ConsultationMode, conversationId?: string, consent = false, exampleId?: string) =>
    request<Consultation>("/consultations", {
      method: "POST",
      body: JSON.stringify({
        case_id: caseId || null,
        conversation_id: conversationId,
        question,
        document_ids: documentIds,
        mode,
        consent,
        example_id: exampleId,
      }),
    }),
  saveDraft: (value: Draft) =>
    request<Draft>(`/drafts/${value.id}`, {
      method: "PUT",
      body: JSON.stringify(value),
    }),
  generateDraft: (value: DraftInput) =>
    request<Draft>("/drafts/generate", {
      method: "POST",
      body: JSON.stringify(value),
    }),
  draftVersions: (draftId: string) => request<Draft[]>(`/drafts/${draftId}/versions`),
  fileDraftVersion: (draftId: string, version: number) =>
    request<Document>(`/drafts/${draftId}/versions/${version}/document`, { method: "PUT" }),
  deleteDraft: (draftId: string) =>
    request<void>(`/drafts/${draftId}`, { method: "DELETE" }),
};

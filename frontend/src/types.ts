export type View =
  | "inicio"
  | "tramites"
  | "perfil"
  | "historial"
  | "consultas"
  | "expedientes"
  | "documentos"
  | "borradores"
  | "fuentes"
  | "ajustes";
export interface Case {
  id: string;
  name: string;
  country: string;
  region: string;
  locality: string;
  date: string;
  matter: string;
  context: string;
  status: "En preparación" | "En revisión" | "Completado";
  procedure_id?: string | null;
  example_kit?: string;
  procedure_example?: boolean;
  practice_profile_case?: boolean;
  example_profile?: Profile;
}
export interface Document {
  id: string;
  case_id: string;
  name: string;
  size: number;
  text: string;
  created_at: string;
  kind?: string;
  mime_type?: string;
  scan?: DocumentScan | null;
  scan_error?: string;
  generation?: GenerationMetadata;
  review?: DocumentReview;
  extraction_revision?: number;
  procedure_sample?: boolean;
  omit_from_procedure?: boolean;
  draft_source?: { id: string; version: number };
  requirement_id?: string;
  original_extraction?: { text: string; scan: DocumentScan | null };
  correction?: { reason: string; corrected_at: string; revision: number };
  example?: { scenario: "matching" | "mismatch" | "expired"; title: string; expected: string };
}
export interface ExampleKit {
  case_id: string;
  case: Case;
  documents: Document[];
  reference_profile: Profile;
  created: boolean;
}
export interface DocumentReviewEntry {
  id: string;
  document_id: string;
  action: "scan" | "reanalyze" | "compare" | "correction";
  created_at: string;
  extraction_revision: number;
  review: DocumentReview | null;
  scan_error?: string | null;
  generation?: GenerationMetadata | null;
  fields?: Partial<DocumentScan> | null;
  readable?: boolean | null;
  correction_reason?: string | null;
}
export type ExtractionFields = Pick<DocumentScan, "full_name" | "curp" | "birth_date" | "address" | "expiry_date">;
export interface CaseTask {
  id: string;
  case_id: string;
  title: string;
  notes: string;
  due_date: string;
  completed: boolean;
  revision: number;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
}
export interface DocumentScan {
  readable: boolean;
  document_kind: string;
  full_name: string;
  curp: string;
  birth_date: string;
  address: string;
  expiry_date: string;
  confidence: number;
  warnings: string[];
  summary: string;
}
export interface DocumentReview {
  status: "needs_review" | "observed";
  issues: { code: string; severity: "warning" | "info"; message: string }[];
  checked_at: string;
}
export interface Profile {
  full_name: string;
  curp: string;
  birth_date: string;
  address: string;
  state: string;
  phone: string;
}
export type HistoryCategory = "case" | "document" | "draft" | "chat" | "risk" | "task" | "profile" | "other";
export interface HistoryTarget {
  type: "case" | "document" | "draft" | "conversation" | "tasks" | "profile";
  id: string;
}
export interface HistoryEntry {
  id: string;
  action: string;
  description: string;
  created_at: string;
  case_id?: string | null;
  category: HistoryCategory;
  target: HistoryTarget | null;
  unavailable?: boolean;
}
export interface OfficialSource {
  id?: string;
  title: string;
  url: string;
  summary?: string;
  scope?: string;
  reviewed_at?: string;
}
export interface Procedure {
  id: string;
  title: string;
  matter: string;
  description: string;
  authority: string;
  scope: string;
  preparation?: string[];
  confirmations?: { id: string; label: string }[];
  requirements: { id: string; label: string; description: string; required: boolean; accepted_kinds: string[] }[];
  steps: string[];
  sources: OfficialSource[];
  reviewed_at: string;
}
export interface Checklist {
  procedure: Procedure | null;
  items: { id: string; label: string; description: string; required: boolean; status: "missing" | "needs_review" | "provided"; document_ids: string[] }[];
  missing_required: number;
  needs_review: number;
  ready: boolean;
  disclaimer: string;
}
export interface ReadinessReport {
  case_id: string;
  procedure_id: string;
  practice: boolean;
  excluded_samples?: number;
  status: "ready" | "needs_attention" | "incomplete";
  items: {
    id: string;
    label: string;
    required: boolean;
    status: "ok" | "issue" | "missing" | "unverified";
    detail: string;
    document_ids: string[];
    evidence?: { document_id: string; quote: string }[];
  }[];
  confirmations: string[];
  confirmations_updated_at?: string;
  next_step: string;
  checked_at: string;
  generation: { provider: string; model: string } | null;
}
export interface Citation {
  document_id: string;
  title: string;
  passage: string;
  locator: string;
  origin: "private" | "official" | "example";
  url?: string;
}
export interface GenerationMetadata {
  chat_style?: "saul";
  provider: string;
  model: string;
  generated_at: string;
  duration_ms?: number;
  total_duration_ms?: number;
  retrieval?: { method: "vector" | "hybrid" | "keyword" | "none"; detail?: string; dimensions?: number; query_cache_hit?: boolean };
}
export interface VectorIndexStatus {
  provider: "openai" | "gemini" | "unknown";
  model: string;
  documents: { document_id: string; status: "ready" | "pending" | "stale"; indexed_chunks: number }[];
  indexed_documents: number;
  total_documents: number;
  indexed_chunks: number;
  detail?: string;
}
export interface ServiceHealth {
  mode?: "local" | "shared-demo";
  status: "ok" | "degraded";
  version: string;
  database: { connected: boolean; engine: string; port: number | null };
  ai: { available: boolean; configured?: boolean; verified?: boolean; provider: "openai" | "gemini" | "unknown"; model: string; detail?: string };
  generation_enabled: boolean;
  legal_corpus_ready: boolean;
}
export type ConsultationMode = "ai" | "risk" | "document";
export interface ChatExample {
  id: string;
  title: string;
  prompt: string;
  mode: "ai" | "risk";
  file?: { name: string; url: string };
  procedure?: Procedure;
}
export type ChatExamplesCatalog = Record<"questions" | "files" | "procedures", ChatExample[]>;
export interface RiskFinding {
  category: "possible_breach" | "conditional" | "unclear";
  level: "low" | "medium" | "high" | "unknown";
  title: string;
  exposure: string;
  mitigation: string;
  citation_indexes: number[];
}
export interface Consultation {
  is_demo_script?: boolean;
  example_id?: string;
  conversation_id?: string;
  id: string;
  case_id: string;
  question: string;
  answer: string;
  citations: Citation[];
  context: Case;
  created_at: string;
  outcome: "DOCUMENT_REVIEW" | "INSUFFICIENT_EVIDENCE" | "OUT_OF_SCOPE";
  disclaimer: string;
  generation?: GenerationMetadata;
  limitations?: string[];
  input_document_ids?: string[];
  risk_findings?: RiskFinding[];
}
export interface DraftInput {
  case_id: string;
  kind: string;
  parties: string;
  terms: string;
  request_text?: string;
  mode?: "ai" | "template";
  consent?: boolean;
}
export interface Draft {
  id: string;
  case_id: string;
  title: string;
  kind: string;
  text: string;
  original_text: string;
  version: number;
  updated_at: string;
  generation?: GenerationMetadata;
}
export interface Workspace {
  cases: Case[];
  documents: Document[];
  consultations: Consultation[];
  drafts: Draft[];
}
export interface User {
  name: string;
  email: string;
  demo_profile?: string;
}
export interface PracticeProfile {
  id: string;
  name: string;
  description: string;
}

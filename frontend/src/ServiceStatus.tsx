import { RefreshCw } from "lucide-react";
import type { ServiceHealth } from "./types";

export function aiProviderInfo(provider?: string) {
  switch (provider) {
    case "gemini": return { label: "Gemini", service: "Google · Gemini", cloud: "Google", script: "./scripts/configurar-gemini.ps1", keyUrl: "https://aistudio.google.com/apikey" };
    case "openai": return { label: "GPT", service: "OpenAI · GPT", cloud: "OpenAI", script: "./scripts/configurar-gpt.ps1", keyUrl: "https://platform.openai.com/api-keys" };
    case "ollama": return { label: "IA local", service: "Ollama", cloud: "", script: "", keyUrl: "" };
    default: return { label: "IA", service: "Proveedor sin configurar", cloud: "", script: "", keyUrl: "" };
  }
}

export function aiStatusLabel(health: ServiceHealth | null) {
  if (!health) return "Comprobando disponibilidad de IA";
  const provider = aiProviderInfo(health.ai.provider);
  if (provider.cloud) return health.ai.available ? `${provider.label} configurado · ${health.ai.model}` : `${provider.label} pendiente de conexión`;
  return health.ai.available
    ? `${provider.label} disponible · ${health.ai.model}`
    : `${provider.label} no disponible${health.ai.model ? ` · ${health.ai.model}` : ""}`;
}

export default function ServiceStatus({
  health,
  error,
  loading,
  onRefresh,
}: {
  health: ServiceHealth | null;
  error: string;
  loading: boolean;
  onRefresh: () => Promise<void>;
}) {
  const provider = aiProviderInfo(health?.ai.provider);
  return (
    <section className="service-status" aria-label="Estado de conexión">
      <div className="section-heading">
        <h3>Conexión de servicios</h3>
        <button
          type="button"
          className="text-button"
          disabled={loading}
          onClick={() => void onRefresh()}
        >
          <RefreshCw size={14} className={loading ? "is-spinning" : ""} />
          {loading ? "Comprobando…" : "Comprobar conexión"}
        </button>
      </div>
      {error ? (
        <p className="form-error" role="status">{error}</p>
      ) : health ? (
        <>
          <div className="service-status-items">
            <span className={`status ${health.database.connected ? "green" : "amber"}`}>
              {health.database.engine} · {health.database.connected ? "Conectado" : "Sin conexión"}
              {health.database.port ? ` · Puerto ${health.database.port}` : ""}
            </span>
            <span className={`status ${health.ai.available ? "green" : "amber"}`}>
              {provider.service} · {health.ai.available ? (provider.cloud ? "Configurado" : "Disponible") : "Pendiente de conexión"}
            </span>
          </div>
          <p className="small muted">Modelo: {health.ai.model}</p>
          {health.ai.detail && (
            <p className="small muted">
              {health.ai.detail}
            </p>
          )}
          {provider.cloud && <p className="small muted">Al consultar, la pregunta, el contexto, el historial reciente y los fragmentos seleccionados se envían a {provider.cloud}. La clave permanece en el servidor.</p>}
          {provider.cloud && !health.ai.available && <p className="small muted">Configura tu cuenta con <code>{provider.script}</code> y reinicia juridIA. <a href={provider.keyUrl} target="_blank" rel="noreferrer">Obtener clave de API</a>.</p>}
          {!health.database.connected && (
            <p className="small muted">Inicia MySQL en XAMPP para guardar y abrir tus expedientes.</p>
          )}
          {health.ai.available && !health.generation_enabled && (
            <p className="small muted">La generación todavía no está habilitada en el servidor.</p>
          )}
        </>
      ) : (
        <p className="small muted" role="status">Consultando la disponibilidad de la base de datos y la IA…</p>
      )}
    </section>
  );
}

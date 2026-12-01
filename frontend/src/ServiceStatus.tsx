import { RefreshCw } from "lucide-react";
import type { ServiceHealth } from "./types";
import { aiProviderLabel, isCloudAI } from "./aiProvider";

export function aiStatusLabel(health: ServiceHealth | null) {
  if (!health) return "Comprobando disponibilidad de IA";
  if (!isCloudAI(health.ai.provider)) return "IA no disponible · Configura Gemini u OpenAI";
  return health.ai.available
    ? `IA ${health.ai.verified ? "verificada" : "configurada"} · ${health.ai.model}`
    : `IA no disponible · ${health.ai.model}`;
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
  const providerReady = isCloudAI(health?.ai.provider);
  const aiAvailable = providerReady && health?.ai.available;
  return (
    <section className="service-status" aria-label="Estado de conexión">
      <div className="section-heading">
        <h3>Estado de los servicios</h3>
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
            <span className={`status ${aiAvailable ? "green" : "amber"}`}>
              {aiProviderLabel(health.ai.provider)} · {aiAvailable ? (health.ai.verified ? "Generación verificada" : "Configurado") : "No disponible"}
            </span>
          </div>
          {providerReady ? <p className="small muted">Modelo: {health.ai.model}</p> : <p className="small muted">Configura Gemini u OpenAI en el servidor.</p>}
          {providerReady && health.ai.detail && (
            <p className="small muted">
              {health.ai.detail}
            </p>
          )}
          {!health.database.connected && (
            <p className="small muted">Comprueba el servidor y su configuración de base de datos para guardar y abrir tus expedientes.</p>
          )}
          {aiAvailable && !health.generation_enabled && (
            <p className="small muted">La generación todavía no está habilitada en el servidor.</p>
          )}
        </>
      ) : (
        <p className="small muted" role="status">Consultando la disponibilidad de la base de datos y la IA…</p>
      )}
    </section>
  );
}

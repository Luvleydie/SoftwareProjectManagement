import { useState } from "react";
import type { ServiceHealth, User } from "./types";
import { Eye, EyeOff, FolderOpen } from "lucide-react";
import { api } from "./api";
import ServiceStatus from "./ServiceStatus";
import SaulBrand from "./SaulBrand";
import PracticeProfiles from "./PracticeProfiles";

export default function AuthView({
  onAuthenticated,
  startWithProfiles = false,
  health,
  healthError,
  healthLoading,
  onRefreshHealth,
}: {
  onAuthenticated: (user: User) => void;
  startWithProfiles?: boolean;
  health: ServiceHealth | null;
  healthError: string;
  healthLoading: boolean;
  onRefreshHealth: () => Promise<void>;
}) {
  const [selectedMode, setMode] = useState<"login" | "register">("login");
  const sharedDemo = health?.mode === "shared-demo";
  const mode = sharedDemo ? "login" : selectedMode;
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [profiles, setProfiles] = useState(startWithProfiles);
  return (
    <main className="auth-page">
      <div className="auth-story">
        <img className="auth-photo" src="/series/jimmy-mcgill-s6.jpg" alt="" fetchPriority="high" />
        <a className="brand" href="/"><SaulBrand large /></a>
      </div>
      <div className="auth-form">
        {profiles && !sharedDemo ? <PracticeProfiles onOpen={onAuthenticated} onBack={() => setProfiles(false)} /> : <>
        <h1>
          {mode === "login" ? "Iniciar sesión" : "Crear cuenta"}
        </h1>
        <p>
          {sharedDemo ? "Entra con la cuenta de visita. El historial es compartido. Usa datos ficticios para probar los trámites." : mode === "login"
            ? "Accede a tus trámites, documentos y consultas en México."
            : "Reúne tus documentos y da seguimiento a tus trámites en México."}
        </p>
        <form
          method="post"
          onSubmit={async (e) => {
            e.preventDefault();
            const fields = new FormData(e.currentTarget);
            setBusy(true);
            setError("");
            try {
              onAuthenticated(
                await api.authenticate(mode, {
                  name: String(fields.get("name") ?? ""),
                  email: String(fields.get("email") ?? ""),
                  password: String(fields.get("password") ?? ""),
                }),
              );
            } catch (e) {
              setError((e as Error).message);
            } finally {
              setBusy(false);
            }
          }}
        >
          {mode === "register" && (
            <label className="field">
              Nombre
              <input
                name="name"
                autoComplete="name"
                required
                maxLength={100}
              />
            </label>
          )}
          <label className="field">
            Correo electrónico
            <input
              name="email"
              type="email"
              required
              autoComplete="username"
              autoCapitalize="none"
              spellCheck={false}
              maxLength={254}
            />
          </label>
          <label className="field">
            Contraseña
            <span className="password-control">
              <input
                name="password"
                type={showPassword ? "text" : "password"}
                aria-label="Contraseña"
                required
                minLength={mode === "register" ? 12 : 1}
                maxLength={128}
                autoComplete={mode === "login" ? "current-password" : "new-password"}
              />
              <button type="button" className="icon-button" aria-label={showPassword ? "Ocultar contraseña" : "Mostrar contraseña"} aria-pressed={showPassword} onClick={() => setShowPassword(!showPassword)}>
                {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
              </button>
            </span>
            {mode === "register" && (
              <span className="small muted">Al menos 12 caracteres.</span>
            )}
          </label>
          {error && (
            <p className="form-error" role="alert">
              {error}
            </p>
          )}
          <button className="button primary" disabled={busy}>
            {busy
              ? "Un momento…"
              : mode === "login"
                ? "Entrar a mi espacio"
                : "Crear cuenta"}
          </button>
        </form>
        {!sharedDemo && !healthLoading && <button
          className="text-button auth-switch"
          disabled={busy}
          onClick={() => {
            setMode(mode === "login" ? "register" : "login");
            setError("");
          }}
        >
          {mode === "login"
            ? "¿Primera vez? Crea una cuenta"
            : "Ya tengo una cuenta"}
        </button>}
        {mode === "register" && (
          <p className="auth-notice">Guarda tu contraseña. La recuperación de cuenta aún no está disponible.</p>
        )}
        {mode === "login" && !sharedDemo && !healthLoading && <div className="practice-access"><button type="button" className="button secondary" disabled={busy}
          onClick={() => { setError(""); setProfiles(true); }}><FolderOpen size={17} /> Explorar perfiles de práctica</button></div>}
        </>}
        {(healthError || (health && !health.database.connected)) && <ServiceStatus health={health} error={healthError} loading={healthLoading} onRefresh={onRefreshHealth} />}
      </div>
    </main>
  );
}

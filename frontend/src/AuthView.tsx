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
  const [mode, setMode] = useState<"login" | "register">(() =>
    new URLSearchParams(window.location.search).get("registro") === "1" ? "register" : "login",
  );
  const sharedDemo = health?.mode === "shared-demo";
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [profiles, setProfiles] = useState(startWithProfiles);

  function changeForm(next: "login" | "register") {
    const url = new URL(window.location.href);
    if (next === "register") url.searchParams.set("registro", "1");
    else url.searchParams.delete("registro");
    window.history.replaceState(window.history.state, "", url);
    setMode(next);
    setShowPassword(false);
    setError("");
  }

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
          {mode === "register"
            ? "Tu cuenta tendrá su propio espacio para expedientes, documentos y consultas."
            : sharedDemo ? "Entra con tu cuenta o explora el historial compartido del perfil de visita con datos ficticios."
            : "Accede a tus trámites, documentos y consultas en México."}
        </p>
        <form
          key={mode}
          method="post"
          onSubmit={async (e) => {
            e.preventDefault();
            const fields = new FormData(e.currentTarget);
            setBusy(true);
            setError("");
            try {
              const user = await api.authenticate(mode, {
                name: String(fields.get("name") ?? ""),
                email: String(fields.get("email") ?? ""),
                password: String(fields.get("password") ?? ""),
              });
              if (mode === "register") changeForm("login");
              onAuthenticated(user);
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
              autoComplete={mode === "login" ? "username" : "email"}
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
        <button
          type="button"
          className="text-button auth-switch"
          disabled={busy}
          onClick={() => changeForm(mode === "login" ? "register" : "login")}
        >
          {mode === "login"
            ? "Registrar nuevo usuario"
            : "Ya tengo una cuenta"}
        </button>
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

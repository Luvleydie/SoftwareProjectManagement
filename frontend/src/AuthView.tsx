import { useState } from "react";
import type { ServiceHealth, User } from "./types";
import { Scale, Eye, EyeOff, ArrowRight, PhoneCall } from "lucide-react";
import { api } from "./api";
import ServiceStatus from "./ServiceStatus";
import { Brand, BroadcastBar } from "./Brand";

export default function AuthView({
  onAuthenticated,
  health,
  healthError,
  healthLoading,
  onRefreshHealth,
}: {
  onAuthenticated: (user: User) => void;
  health: ServiceHealth | null;
  healthError: string;
  healthLoading: boolean;
  onRefreshHealth: () => Promise<void>;
}) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  return (
    <main className="auth-page">
      <BroadcastBar />
      <header className="auth-header">
        <Brand />
        <span className="masthead-note">EL DESPACHO DIGITAL</span>
      </header>
      <div className="auth-content">
        <section className="auth-story" aria-label="Bienvenido a juridIA">
          <span className="slanted-label"><PhoneCall size={17} /> ¿DUDAS LEGALES?</span>
          <p className="auth-headline">MEJOR<br />PREGUNTA.<span>A JURIDIA.</span></p>
          <p className="auth-pitch">Tus documentos en orden.<br />Tus dudas, sobre la mesa.</p>
          <div className="auth-services" aria-label="Qué puedes hacer">
            <span><b>01</b> CONSULTA</span>
            <span><b>02</b> REVISA</span>
            <span><b>03</b> PREPARA</span>
          </div>
        </section>
        <section className="auth-console" aria-labelledby="auth-title">
          <div className="console-strip"><span><span className="console-dot" /> ACCESO AL DESPACHO</span><span aria-hidden="true">● ● ●</span></div>
      <div className="auth-form">

        <h1 id="auth-title">
          {mode === "login" ? "Iniciar sesión" : "Crear cuenta"}
        </h1>
        <p>
          {mode === "login"
            ? "Accede a tus expedientes."
            : "Guarda tus expedientes y documentos."}
        </p>
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            setBusy(true);
            setError("");
            try {
              onAuthenticated(
                await api.authenticate(mode, { name, email, password }),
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
                autoComplete="name"
                required
                maxLength={100}
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
            </label>
          )}
          <label className="field">
            Correo electrónico
            <input
              type="email"
              required
              autoComplete="email"
              value={email}
              maxLength={254}
              onChange={(e) => setEmail(e.target.value)}
            />
          </label>
          <label className="field">
            Contraseña
            <span className="password-control">
            <input
              type={showPassword ? "text" : "password"}
              aria-label="Contraseña"
              required
              minLength={mode === "register" ? 12 : 1}
              maxLength={128}
              autoComplete={
                mode === "login" ? "current-password" : "new-password"
              }
              value={password}
              onChange={(e) => setPassword(e.target.value)}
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
            <div className="form-error" role="alert">
              <p>{error}</p>
              {mode === "login" && error.includes("Correo o contraseña") && <p className="auth-error-help">Usa la cuenta que creaste en juridIA. Si aún no tienes una, selecciona «¿Primera vez? Crea una cuenta».</p>}
            </div>
          )}
          <button className="button primary" disabled={busy}>
            {busy
              ? "Un momento…"
              : mode === "login"
                ? "Entrar a mi espacio"
                : "Crear cuenta"}
            {!busy && <ArrowRight size={17} />}
          </button>
        </form>
        <button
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
        </button>
        {(healthError || (health && !health.database.connected)) && <ServiceStatus health={health} error={healthError} loading={healthLoading} onRefresh={onRefreshHealth} />}
      </div>
          <div className="console-foot"><Scale size={17} /> AQUÍ EMPIEZA TU CASO.</div>
        </section>
      </div>
      <footer className="auth-footer"><span>juridIA · Asistencia con IA</span><span>Orientación preliminar. Requiere revisión profesional.</span></footer>
    </main>
  );
}

import { useEffect, useState } from "react";

/** Elapsed request time only: the server does not report intermediate stages. */
export default function RequestProgress({ provider, label = "Esperando respuesta" }: { provider: string; label?: string }) {
  const [started] = useState(() => Date.now());
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const timer = window.setInterval(() => setSeconds(Math.floor((Date.now() - started) / 1000)), 1000);
    return () => window.clearInterval(timer);
  }, [started]);
  return <div className="request-progress" aria-busy="true">
    <p role="status"><span className="request-spinner" aria-hidden="true" />{label} de {provider}…</p>
    <span className="request-time" aria-label="Tiempo transcurrido">{seconds} s</span>
    {seconds >= 15 && <p className="small muted">La solicitud sigue en curso. Si el proveedor no responde a tiempo, verás un error y podrás reintentar.</p>}
  </div>;
}

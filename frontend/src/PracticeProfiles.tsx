import { useEffect, useState } from "react";
import { ArrowLeft, ArrowUpRight } from "lucide-react";
import { api } from "./api";
import type { PracticeProfile, User } from "./types";

export default function PracticeProfiles({ onBack, onOpen }: { onBack: () => void; onOpen: (user: User) => void }) {
  const [profiles, setProfiles] = useState<PracticeProfile[] | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [pending, setPending] = useState("");
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    setError("");
    api.practiceProfiles().then(items => { if (active) setProfiles(items); })
      .catch(e => { if (active) setError(e.message); });
    return () => { active = false; };
  }, [attempt]);

  async function open(profile: PracticeProfile) {
    setPending(profile.id); setError("");
    try { onOpen(await api.openPracticeProfile(profile.id)); }
    catch (e) { setError((e as Error).message); setPending(""); }
  }
  return <>
    <button type="button" className="practice-back text-button" disabled={!!pending} onClick={onBack}><ArrowLeft size={16} /> Volver al acceso</button>
    <h1>Perfiles de práctica</h1>
    <p>Elige un caso ficticio para explorar sus expedientes, documentos, borradores y chats.</p>
    {error && <p className="form-error" role="alert">{error}</p>}
    {profiles ? <ul className="practice-choices">{profiles.map(profile =>
      <li key={profile.id}><button type="button" onClick={() => void open(profile)} disabled={!!pending}>
        <span><strong>{profile.name}</strong><span>{profile.description}</span></span>
        <ArrowUpRight size={18} aria-hidden="true" />
      </button></li>)}</ul> : error
      ? <button type="button" className="button secondary" onClick={() => setAttempt(value => value + 1)}>Volver a cargar perfiles</button>
      : <p role="status">Cargando perfiles…</p>}
    {pending && <p role="status">Abriendo el perfil…</p>}
  </>;
}

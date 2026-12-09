import { useEffect, useMemo, useState } from "react";
import { ArrowRight, ClipboardList, Clock3, FilePenLine, Files, FolderOpen, MessagesSquare, RefreshCw, Scale, UserRound } from "lucide-react";
import { api, API_MODE } from "./api";
import { Empty } from "./components";
import type { HistoryCategory, HistoryEntry, HistoryTarget, Workspace } from "./types";

const categories = {
  risk: { filter: "Chats de riesgo", label: "Chat de riesgo", icon: Scale },
  chat: { filter: "Consultas", label: "Consulta", icon: MessagesSquare },
  case: { filter: "Expedientes", label: "Expediente", icon: FolderOpen },
  document: { filter: "Documentos y revisiones", label: "Documento", icon: Files },
  draft: { filter: "Borradores y versiones", label: "Borrador", icon: FilePenLine },
  task: { filter: "Pendientes", label: "Pendiente", icon: ClipboardList },
  profile: { filter: "Perfil", label: "Perfil", icon: UserRound },
  other: { filter: "Otras acciones", label: "Actividad", icon: Clock3 },
} satisfies Record<HistoryCategory, { filter: string; label: string; icon: typeof Clock3 }>;
const openLabel: Record<HistoryTarget["type"], string> = {
  conversation: "Abrir chat", case: "Ver expediente", tasks: "Ver pendientes",
  document: "Ver documento", draft: "Ver borrador", profile: "Ver perfil",
};
const dates = new Intl.DateTimeFormat("es-MX", { dateStyle: "medium", timeStyle: "short" });
const pageSize = 50;

function indexWorkspace(data: Workspace) {
  const documents = new Map(data.documents.map(item => [item.id, item.name]));
  const drafts = new Map(data.drafts.map(item => [item.id, item.title]));
  const cases = new Map(data.cases.map(item => [item.id, item.name]));
  const chats = new Map<string, { title: string; started: string; sample: boolean }>();
  for (const turn of data.consultations) {
    const key = turn.conversation_id || turn.id;
    const thread = chats.get(key);
    if (!thread) chats.set(key, { title: turn.question, started: turn.created_at, sample: !!turn.is_demo_script });
    else {
      if (turn.created_at < thread.started) { thread.started = turn.created_at; thread.title = turn.question; }
      thread.sample &&= !!turn.is_demo_script;
    }
  }
  function resolve(target: HistoryTarget | null) {
    if (!target) return undefined;
    switch (target.type) {
      case "conversation": return chats.get(target.id);
      case "draft": return drafts.has(target.id) ? { title: drafts.get(target.id) } : undefined;
      case "document": return documents.has(target.id) ? { title: documents.get(target.id) } : undefined;
      case "case":
      case "tasks": return cases.has(target.id) ? { title: cases.get(target.id) } : undefined;
      case "profile": return { title: "Mi perfil" };
    }
  }
  return { cases, resolve };
}

type ActivityProps = {
  data: Workspace;
  onOpen: (target: HistoryTarget) => void;
};

function ActivityList({ data, onOpen, category, caseId }: ActivityProps & { category: HistoryCategory | ""; caseId: string }) {
  const [items, setItems] = useState<HistoryEntry[]>([]);
  const [before, setBefore] = useState("");
  const [more, setMore] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const index = useMemo(() => indexWorkspace(data), [data]);
  useEffect(() => {
    let active = true;
    setLoading(true); setError("");
    api.history({ limit: pageSize + 1, before, category, case_id: caseId }).then(rows => {
      if (!active) return;
      const page = rows.slice(0, pageSize);
      setItems(previous => before ? [...previous, ...page] : page);
      setMore(rows.length > pageSize);
    }).catch((e: Error) => { if (active) setError(e.message); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [category, caseId, before, attempt]);
  return <>
    {items.length > 0 && <ol className="activity-list">
      {items.map(item => {
        const categoryInfo = categories[item.category] ?? categories.other;
        const Icon = categoryInfo.icon;
        const target = item.target;
        const resource = index.resolve(target);
        const caseName = item.case_id ? index.cases.get(item.case_id) : undefined;
        const label = [categoryInfo.label, resource && "sample" in resource && resource.sample && "Ejemplo",
          caseName, resource && resource.title !== caseName && resource.title,
          item.unavailable && "Recurso eliminado"].filter(Boolean).join(" · ");
        return <li key={item.id}>
          <Icon size={19} aria-hidden="true" />
          <div><strong>{item.description}</strong><span>{label}</span>
            {resource && target && <button className="text-button history-open" onClick={() => onOpen(target)}>
              {openLabel[target.type]} <ArrowRight size={14} aria-hidden="true" />
            </button>}
          </div>
          <time dateTime={item.created_at}>{dates.format(new Date(item.created_at))}</time>
        </li>;
      })}
    </ol>}
    {loading && <p role="status">Cargando actividad…</p>}
    {error && <div className="form-error" role="alert">{error} <button className="text-button"
      onClick={() => setAttempt(value => value + 1)}>Reintentar</button></div>}
    {!loading && !error && !items.length && <Empty title={category || caseId ? "Sin actividad para estos filtros" : "Tu actividad aparecerá aquí"}
      description={category || caseId ? "Selecciona otro tipo de actividad o expediente." : "Los cambios de tu perfil y tus expedientes se guardan aquí."} />}
    {more && !loading && !error && <button className="button secondary"
      onClick={() => setBefore(items[items.length - 1].id)}>Cargar actividad anterior</button>}
  </>;
}

export default function HistoryView({ data, onOpen, onRefreshWorkspace }: ActivityProps & { onRefreshWorkspace: () => Promise<void> }) {
  const [category, setCategory] = useState<HistoryCategory | "">("");
  const [caseId, setCaseId] = useState("");
  const activeCase = data.cases.some(item => item.id === caseId) ? caseId : "";
  const [refresh, setRefresh] = useState(0);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");
  async function refreshAll() {
    setRefreshing(true); setError("");
    try { await onRefreshWorkspace(); setRefresh(v => v + 1); }
    catch (e) { setError((e as Error).message); }
    finally { setRefreshing(false); }
  }
  if (!API_MODE) return <Empty title="Historial por perfil"
    description="Abre la aplicación con cuentas para consultar las conversaciones, los documentos y la actividad guardada de cada perfil." />;
  return <section className="history-page">
    <div className="view-toolbar history-filters">
      <label className="field">Tipo de actividad<select aria-label="Tipo de actividad" value={category} onChange={e => setCategory(e.target.value as HistoryCategory | "")}>
        <option value="">Todos los tipos</option>
        {Object.entries(categories).map(([key, value]) => <option key={key} value={key}>{value.filter}</option>)}
      </select></label>
      <label className="field">Expediente<select aria-label="Expediente" value={activeCase} onChange={e => setCaseId(e.target.value)}>
        <option value="">Todos los expedientes</option>
        {data.cases.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
      </select></label>
      <button className="button secondary" disabled={refreshing} onClick={() => void refreshAll()}>
        <RefreshCw size={16} /> Actualizar
      </button>
    </div>
    {error && <p className="form-error" role="alert">{error}</p>}
    <ActivityList key={`${category}/${activeCase}/${refresh}`} data={data} onOpen={onOpen} category={category} caseId={activeCase} />
  </section>;
}

import { useEffect, useState } from "react";
import { CalendarDays, Check, PencilLine, Plus, RotateCcw, Trash2 } from "lucide-react";
import { api } from "./api";
import type { CaseTask } from "./types";
import { dateLabel } from "./domain";

const blank = { title: "", notes: "", due_date: "" };
export default function CaseTasksPanel({ caseId }: { caseId: string }) {
  const [tasks, setTasks] = useState<CaseTask[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [form, setForm] = useState(blank);
  const [editing, setEditing] = useState<CaseTask | null>(null);
  const [adding, setAdding] = useState(false);
  const [deleting, setDeleting] = useState("");
  const [showCompleted, setShowCompleted] = useState(false);
  const [reload, setReload] = useState(0);
  useEffect(() => {
    let active = true; setLoaded(false); setError("");
    api.caseTasks(caseId).then(value => { if (active) setTasks(value); }).catch(e => { if (active) setError(e.message); }).finally(() => { if (active) setLoaded(true); });
    return () => { active = false; };
  }, [caseId, reload]);
  async function mutate(action: () => Promise<unknown>) {
    if (busy) return;
    setBusy(true); setError("");
    try { await action(); setAdding(false); setEditing(null); setDeleting(""); setForm(blank); setReload(value => value + 1); }
    catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  }
  const today = new Date();
  const todayText = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`;
  const pending = tasks.filter(task => !task.completed).length;
  return <section className="case-tasks" aria-label="Pendientes del expediente">
    <div className="section-heading"><h2><CalendarDays size={20} /> Pendientes <span className="task-count">{pending}</span></h2><button className="button secondary" disabled={busy || adding || !!editing || !loaded} onClick={() => { setForm(blank); setAdding(true); }}><Plus size={16} /> Añadir pendiente</button></div>
    <p className="small muted">Fechas personales. Confirma los plazos legales con la autoridad.</p>
    {error && <p className="form-error" role="alert">{error} <button className="text-button" disabled={busy} onClick={() => { setAdding(false); setEditing(null); setForm(blank); setDeleting(""); setReload(value => value + 1); }}>Actualizar lista</button></p>}
    {!loaded && <p role="status">Cargando pendientes…</p>}
    {(adding || editing) && <form className="task-form" onSubmit={e => { e.preventDefault(); void mutate(() => editing ? api.updateTask({ ...editing, ...form }) : api.createTask(caseId, form)); }}>
      <fieldset disabled={busy} className="workflow-fieldset">
        <label className="field">Pendiente<input autoFocus required maxLength={150} value={form.title} onChange={e => setForm({ ...form, title: e.target.value })} placeholder="Ejemplo: reunir comprobante de domicilio" /></label>
        <div className="form-grid"><label className="field">Fecha prevista<input type="date" value={form.due_date} onChange={e => setForm({ ...form, due_date: e.target.value })} /></label><label className="field">Notas opcionales<input maxLength={2000} value={form.notes} onChange={e => setForm({ ...form, notes: e.target.value })} /></label></div>
        <div className="modal-actions"><button type="button" className="button secondary" onClick={() => { setAdding(false); setEditing(null); }}>Cancelar</button><button className="button primary">{busy ? "Guardando…" : "Guardar pendiente"}</button></div>
      </fieldset>
    </form>}
    {loaded && !tasks.length && !adding && !error && <p className="task-empty">Sin pendientes. Añade tu próximo paso.</p>}
    {!!tasks.length && <label className="task-filter"><input type="checkbox" checked={showCompleted} onChange={e => setShowCompleted(e.target.checked)} /> Mostrar completados ({tasks.length - pending})</label>}
    {tasks.filter(task => showCompleted || !task.completed).map(task => <article className={`task-item${task.completed ? " completed" : ""}`} key={task.id}>
      <button className="task-check icon-button" disabled={busy || adding || !!editing} aria-label={`${task.completed ? "Reabrir" : "Completar"} ${task.title}`} onClick={() => void mutate(() => api.updateTask({ ...task, completed: !task.completed }))}>{task.completed ? <RotateCcw size={18} /> : <Check size={18} />}</button>
      <div className="task-body"><strong>{task.title}</strong>{task.notes && <p>{task.notes}</p>}{task.due_date && <span className={`small${!task.completed && task.due_date < todayText ? " overdue" : " muted"}`}>{dateLabel(task.due_date, true)}{!task.completed && task.due_date < todayText ? " · Fecha pasada" : ""}</span>}</div>
      <div className="task-actions"><button className="icon-button" disabled={busy || adding || !!editing} aria-label={`Editar ${task.title}`} onClick={() => { setForm({ title: task.title, notes: task.notes, due_date: task.due_date }); setEditing(task); }}><PencilLine size={17} /></button><button className="icon-button" disabled={busy} aria-label={`Eliminar ${task.title}`} onClick={() => setDeleting(task.id)}><Trash2 size={17} /></button></div>
      {deleting === task.id && <div className="task-delete"><span>¿Eliminar este pendiente?</span><button className="button destructive" disabled={busy} onClick={() => void mutate(() => api.deleteTask(task))}>Eliminar pendiente</button><button className="text-button" disabled={busy} onClick={() => setDeleting("")}>Cancelar</button></div>}
    </article>)}
  </section>;
}

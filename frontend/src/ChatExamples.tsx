import { ArrowUpRight, ChevronDown, Download, FileText, FolderOpen, Send } from "lucide-react";
import type { ChatExample, ChatExamplesCatalog } from "./types";
import ProcedureRequirements from "./ProcedureRequirements";

type Section = keyof ChatExamplesCatalog;
const sections: { id: Section; title: string }[] = [
  { id: "questions", title: "Preguntas" }, { id: "files", title: "Archivos" }, { id: "procedures", title: "Trámites" },
];
type Props = {
  catalog: ChatExamplesCatalog | null;
  open: boolean;
  section: Section;
  mode: "ai" | "risk";
  provider: string;
  disabled: boolean;
  error: string;
  onToggle: () => void;
  onSection: (section: Section) => void;
  onRetry: () => void;
  onSend: (example: ChatExample) => void;
};

export default function ChatExamples({ catalog, open, section, mode, provider, disabled, error, onToggle, onSection, onRetry, onSend }: Props) {
  const items = catalog?.[section].filter(e => section !== "questions" || e.mode === mode) ?? [];
  return <section className="chat-library" aria-label="Ejemplos para el chat">
    <button className="library-toggle" type="button" aria-expanded={open} aria-controls="library-body" onClick={onToggle}>
      <FolderOpen size={19} aria-hidden="true" /> Ejemplos para el chat <ChevronDown size={16} aria-hidden="true" />
    </button>
    <div id="library-body" hidden={!open}>
      <div className="library-intro">
        <div><h2>{mode === "risk" ? "¿Qué te hace dudar?" : "¿Qué necesitas resolver?"}</h2>
          <p>Al elegir «Enviar», abres un chat nuevo y compartes con {provider} la pregunta y, si lo hay, su archivo de práctica.</p>
        </div><img src="/series/saul-goodman.jpg" alt="" />
      </div>
      <div className="library-sections" role="group" aria-label="Tipo de ejemplo">{sections.map(s =>
        <button type="button" key={s.id} aria-pressed={s.id === section} onClick={() => onSection(s.id)}>{s.title}</button>)}
      </div>
      {error ? <p role="alert">{error} <button className="text-button" type="button" onClick={onRetry}>Volver a cargar</button></p>
        : !catalog ? <p role="status">Cargando ejemplos…</p>
        : <ul className="library-items">{items.map(item => <li key={item.id}>
          {section === "questions" ? <button type="button" className="library-question" disabled={disabled}
            aria-label={`Enviar a ${provider}: ${item.prompt}`} onClick={() => onSend(item)}>
            <span><strong>{item.title}</strong><span>{item.prompt}</span></span>
            <span className="library-send">Enviar <ArrowUpRight size={15} aria-hidden="true" /></span>
          </button> : <>
            <button type="button" className="library-row" disabled={disabled}
              aria-label={`Enviar a ${provider}: ${item.title}`} onClick={() => onSend(item)}>
              <span className="library-caption">
              {item.file && <FileText size={19} aria-hidden="true" />}<strong>{item.title}</strong>
              {item.file && <span className="library-format">{item.file.name.split(".").pop()?.toUpperCase()}</span>}
              </span><span className="library-send">Enviar <Send size={14} aria-hidden="true" /></span>
            </button>
            {item.file && <div className="library-file"><p>{item.prompt}</p><a href={item.file.url} download={item.file.name} aria-label={`Descargar ${item.file.name}`}><Download size={14} aria-hidden="true" /> Descargar {item.file.name}</a></div>}
            {item.procedure && <details className="requirements-disclosure"><summary>Ver qué necesitas</summary><ProcedureRequirements procedure={item.procedure} /></details>}
          </>}
        </li>)}</ul>}
    </div>
  </section>;
}

import type { Procedure } from "./types";

export default function ProcedureRequirements({ procedure }: { procedure: Procedure }) {
  const groups = [
    { title: "Documentos requeridos", items: procedure.requirements.filter(item => item.required) },
    { title: "Apoyos opcionales", items: procedure.requirements.filter(item => !item.required) },
  ];
  return <div className="procedure-requirements">
    <p>{procedure.scope}</p>
    {procedure.preparation?.length ? <><h4>Antes de empezar</h4>
      <ul>{procedure.preparation.map(line => <li key={line}>{line}</li>)}</ul></> : null}
    {groups.map(({ title, items }) => items.length > 0 && <div key={title}><h4>{title}</h4>
      <ul>{items.map(item => <li key={item.id}><strong>{item.label}.</strong> {item.description}</li>)}</ul></div>)}
    {procedure.sources[0] && <a href={procedure.sources[0].url} target="_blank" rel="noreferrer">Consultar requisitos oficiales</a>}
  </div>;
}

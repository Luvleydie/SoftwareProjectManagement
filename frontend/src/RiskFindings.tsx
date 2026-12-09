import type { Citation, Consultation, RiskFinding } from "./types";

const categories: Record<RiskFinding["category"], string> = {
  possible_breach: "Posible incumplimiento",
  conditional: "Permitido bajo condiciones",
  unclear: "Faltan datos",
};
const levels: Record<RiskFinding["level"], string> = {
  low: "Riesgo bajo", medium: "Riesgo medio", high: "Riesgo alto", unknown: "Riesgo sin determinar",
};

export function consultationText(message: Consultation): string {
  const blocks = (message.risk_findings || []).map(finding => [
    finding.title, categories[finding.category] + " · " + levels[finding.level], finding.exposure,
    "Qué hacer: " + finding.mitigation,
    ...finding.citation_indexes.map(index => message.citations[index]).filter(Boolean).map(c => c.title + " · " + c.locator),
  ].join("\n"));
  const sources = message.citations.map(c => [c.title + " · " + c.locator, c.passage, c.url].filter(Boolean).join("\n"));
  return [message.question, message.answer, ...blocks, ...sources, ...(message.limitations || []), message.disclaimer].join("\n\n");
}

export default function RiskFindings({ findings, citations }: { findings: RiskFinding[]; citations: Citation[] }) {
  return <div className="risk-findings">{findings.map((finding, i) =>
    <section className={`risk-finding ${finding.category}`} key={i} aria-label={finding.title}>
      <header><strong>{categories[finding.category]}</strong><span>{levels[finding.level]}</span></header>
      <h3>{finding.title}</h3>
      <p>{finding.exposure}</p>
      <div className="risk-action"><b>Qué hacer</b><p>{finding.mitigation}</p></div>
      {finding.citation_indexes.length > 0 && <ul aria-label="Fundamento del hallazgo">
        {finding.citation_indexes.map(index => {
          const c = citations[index];
          if (!c) return null;
          return <li key={index}>{c.origin === "official" && c.url
            ? <a href={c.url} target="_blank" rel="noreferrer">{c.title}</a>
            : <span>{c.title} · {c.locator}</span>}</li>;
        })}
      </ul>}
    </section>
  )}</div>;
}

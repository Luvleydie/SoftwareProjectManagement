import { ArrowDown, ClipboardList } from "lucide-react";
import type { Checklist, ReadinessReport } from "./types";

type Step = { id: string; label: string; confirmation: boolean; done: boolean; issue: boolean };

export function PreparationSummary({ checklist, confirmed, report }: {
  checklist: Checklist; confirmed: string[]; report: ReadinessReport | null;
}) {
  const steps: Step[] = [
    ...checklist.items.filter(item => item.required).map(item => ({
      id: item.id, label: item.label, confirmation: false, done: item.document_ids.length > 0, issue: false,
    })),
    ...(checklist.procedure?.confirmations || []).map(item => ({
      id: item.id, label: item.label, confirmation: true, done: confirmed.includes(item.id), issue: false,
    })),
  ];
  if (report) {
    for (const step of steps) {
      const finding = report.items.find(item => item.id === step.id);
      step.done = finding?.status === "ok";
      step.issue = finding?.status === "issue" || finding?.status === "unverified";
    }
  }
  const next = steps.find(step => step.issue) || steps.find(step => !step.done);
  const complete = steps.filter(step => step.done).length;
  const button = next ? (next.confirmation ? "Ir a la confirmación" : next.issue ? "Corregir requisito" : "Ir al requisito") : report ? "Ver resultado" : "Ir a la revisión";
  function follow() {
    const target = document.getElementById(next ? `preparacion-${next.id}` : "preparacion-revision");
    target?.focus({ preventScroll: true });
    target?.scrollIntoView({ block: "center" });
  }
  if (!steps.length) return null;
  return <section className="preparation-summary" aria-label="Preparación del expediente">
    <div className="preparation-count"><ClipboardList size={20} aria-hidden="true" />
      <strong>{complete} de {steps.length} requisitos obligatorios {report ? "correctos" : "reunidos"}</strong>
      <progress value={complete} max={steps.length} aria-label={report ? "Requisitos correctos" : "Requisitos reunidos"} />
    </div>
    <div className="preparation-next">
      <p>{next ? <><strong>{next.issue ? "Revisa" : next.confirmation ? "Confirma" : "Por completar"}</strong> · {next.label}</>
        : report ? report.status === "ready" ? "Tu expediente cumple los requisitos de esta guía." : report.next_step
        : "Ya puedes comprobar si los datos concuerdan."}</p>
      <button type="button" className="text-button" onClick={follow}>{button}<ArrowDown size={15} aria-hidden="true" /></button>
    </div>
  </section>;
}

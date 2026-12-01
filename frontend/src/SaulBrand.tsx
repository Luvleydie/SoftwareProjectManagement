import { Scale } from "lucide-react";

/** A code-drawn title treatment inspired by the show's roadside-ad lettering. */
export default function SaulBrand({ large = false }: { large?: boolean }) {
  return <span className={`saul-brand${large ? " saul-brand-large" : ""}`} aria-label="Better Call Saul">
    <span className="saul-brand-kicker">Better Call</span>
    <span className="saul-brand-name">Saul<span className="saul-brand-bang">!</span></span>
    <Scale className="saul-brand-scales" aria-hidden="true" strokeWidth={1.35} />
  </span>;
}

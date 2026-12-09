import { useEffect, useMemo, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, Search } from "lucide-react";

// The display text is NFC. Folding each accented Latin letter to one letter
// keeps search offsets aligned with the original Spanish spelling.
function foldLetters(value: string) {
  return value.replace(/[\u00c0-\u017f]/g, letter => letter.normalize("NFD").replace(/\p{M}/gu, "")).toLowerCase();
}

export default function DocumentTextReader({ text }: { text: string }) {
  const [query, setQuery] = useState("");
  const [index, setIndex] = useState(0);
  const content = useMemo(() => text.normalize("NFC"), [text]);
  const folded = useMemo(() => foldLetters(content), [content]);
  const needle = foldLetters(query.trim().normalize("NFC"));
  const hits = useMemo(() => {
    const offsets: number[] = [];
    if (needle) {
      for (let i = folded.indexOf(needle); i !== -1; i = folded.indexOf(needle, i + needle.length)) offsets.push(i);
    }
    return offsets;
  }, [needle, folded]);
  const active = Math.min(index, hits.length - 1);
  const start = hits[active];
  const panel = useRef<HTMLPreElement>(null);
  const match = useRef<HTMLElement>(null);
  useEffect(() => {
    if (!panel.current || !match.current) return;
    const container = panel.current.getBoundingClientRect();
    const found = match.current.getBoundingClientRect();
    if (found.top < container.top || found.bottom > container.bottom)
      panel.current.scrollTop += found.top - container.top - container.height / 2;
  }, [start, needle]);
  function step(direction: number) {
    if (hits.length) setIndex((active + hits.length + direction) % hits.length);
  }
  if (!text) return <p className="document-text">Este archivo todavía no tiene texto legible.</p>;
  return <div className="searchable-reading">
    <div className="file-search-tools">
      <label><Search size={16} aria-hidden="true" /><span className="visually-hidden">Buscar en el documento</span>
        <input type="search" placeholder="Buscar un nombre, folio o importe…" value={query}
          onChange={e => { setQuery(e.target.value); setIndex(0); }}
          onKeyDown={e => { if (e.key === "Enter") { e.preventDefault(); step(e.shiftKey ? -1 : 1); } }} />
      </label>
      {needle && <><span role="status">{hits.length ? `${active + 1} de ${hits.length}` : "Sin coincidencias"}</span>
        <button type="button" className="icon-button" aria-label="Coincidencia anterior" disabled={hits.length < 2} onClick={() => step(-1)}><ChevronLeft size={16} /></button>
        <button type="button" className="icon-button" aria-label="Coincidencia siguiente" disabled={hits.length < 2} onClick={() => step(1)}><ChevronRight size={16} /></button></>}
    </div>
    <pre className="document-text" ref={panel} tabIndex={0} aria-label="Texto de lectura">
      {start === undefined ? content : <>{content.slice(0, start)}<mark ref={match}>{content.slice(start, start + needle.length)}</mark>{content.slice(start + needle.length)}</>}
    </pre>
  </div>;
}

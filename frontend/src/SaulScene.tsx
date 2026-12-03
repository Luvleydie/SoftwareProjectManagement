/** Roadside payphone and the yellow sedan with its red door. */
export default function SaulScene({ compact = false }: { compact?: boolean }) {
  return <svg className={`saul-scene${compact ? " compact" : ""}`} viewBox="0 0 520 230" fill="none" aria-hidden="true" focusable="false">
    <circle cx="401" cy="68" r="48" fill="#e8a928" />
    <path d="M0 162 57 112 84 144 119 105 167 167 220 137 252 165 316 128 359 157 430 107 520 166V230H0Z" fill="#cc9d58" opacity=".32" />
    <path d="M0 190 115 170 204 192 321 164 520 186V230H0Z" fill="#b87b43" opacity=".17" />
    <path d="M29 197H489M410 158v-36m0 19h14v-20m-14 8h-11v-17" stroke="#745035" strokeWidth="4" strokeLinecap="round" />
    <g stroke="#573b2b" strokeWidth="2.5" strokeLinejoin="round">
      <path d="M438 105h36v91h-36z" fill="#f2deac" />
      <path d="m474 105 12-7v92l-12 6z" fill="#aac0b4" />
      <path d="M434 96h40v12h-40z" fill="#a32a29" />
      <path d="m474 96 12-7v12l-12 7z" fill="#812626" />
      <path d="m434 96 12-7h40l-12 7z" fill="#c35b40" />
      <rect x="444" y="118" width="23" height="34" rx="3" fill="#849e94" />
      <path d="M450 121c-3 3-3 16 0 20" stroke="#352d27" strokeWidth="4" strokeLinecap="round" />
      <path d="M450 142v11q0 8 5 7t3-10" strokeWidth="1.8" strokeLinecap="round" />
      <path d="M456 125h7m-7 6h2m3 0h2m-7 4h2m3 0h2" strokeWidth="1.8" strokeLinecap="round" />
    </g>
    <ellipse cx="243" cy="202" rx="161" ry="8" fill="#533426" opacity=".13" />
    <path d="m101 159 26-6 44-46h112l56 44 43 9 11 25-12 10H91l-8-13 5-16Z" fill="#eac64a" stroke="#573b2b" strokeWidth="3" strokeLinejoin="round" />
    <path d="m142 150 37-35h44v35Zm91-35h46l45 35h-91Z" fill="#d8e0d5" stroke="#573b2b" strokeWidth="3" strokeLinejoin="round" />
    <path d="M228 154h98l9 40H229Z" fill="#a32a29" stroke="#573b2b" strokeWidth="2" />
    <path d="M228 154v40m-84-40-10 40m-43-20h51m195 0h52m-144-12h13m-79 0h13" stroke="#573b2b" strokeWidth="3" strokeLinecap="round" />
    <path d="m89 163-4 11h19v-13Zm285 0 12 3 4 8h-16Z" fill="#fff3bd" />
    <path d="M82 185h38m228 0h44" stroke="#bfc0ab" strokeWidth="7" strokeLinecap="round" />
    {[149, 320].map(x => <g key={x}><circle cx={x} cy="191" r="21" fill="#3a312b" /><circle cx={x} cy="191" r="11" fill="#c3bba2" /><circle cx={x} cy="191" r="5" fill="#746651" /></g>)}
    <path d="m181 115 11 35m53-35 17 35" stroke="#fffdf1" strokeWidth="5" opacity=".7" />
  </svg>;
}

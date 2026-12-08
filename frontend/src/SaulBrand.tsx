export default function SaulBrand({ large = false }: { large?: boolean }) {
  return (
    <img
      className={large ? "saul-brand saul-brand-large" : "saul-brand"}
      src="/series/better-call-saul-logo.svg"
      alt="Better Call Saul"
    />
  );
}

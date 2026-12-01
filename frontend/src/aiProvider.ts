export function aiProviderLabel(provider?: string) {
  if (provider === "openai") return "OpenAI";
  if (provider === "gemini") return "Gemini (Google)";
  if (provider && provider !== "unknown") return "Proveedor de IA no admitido";
  return "Proveedor de IA pendiente";
}

export function isCloudAI(provider?: string) {
  return provider === "openai" || provider === "gemini";
}

export function isKnownAI(provider?: string) {
  return isCloudAI(provider);
}

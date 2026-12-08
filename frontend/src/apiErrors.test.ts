import { afterEach, expect, it, vi } from "vitest";
import { api } from "./api";

afterEach(() => vi.unstubAllGlobals());

it("explica que el servidor no respondió cuando el proxy devuelve un 502 vacío", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(null, { status: 502 })));
  await expect(api.health()).rejects.toMatchObject({ status: 502, message: expect.stringContaining("servidor") });
});

it.each([
  [401, "Correo o contraseña incorrectos."],
  [503, "Gemini está temporalmente ocupado. Vuelve a intentar."],
])("conserva el mensaje específico enviado por la API con estado %i", async (status, detail) => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json({ detail }, { status })));
  await expect(api.authenticate("login", { name: "", email: "prueba@example.invalid", password: "ejemplo" }))
    .rejects.toMatchObject({ status, message: detail });
});

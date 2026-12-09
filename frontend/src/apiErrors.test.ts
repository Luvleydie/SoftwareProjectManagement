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

it.each([200, 401])("descarta la respuesta tardía de la cuenta anterior (HTTP %i)", async status => {
  const identity = (id: string) => Response.json({ user: { name: id }, csrf: id });
  let finish!: (response: Response) => void;
  const pending = new Promise<Response>(resolve => { finish = resolve; });
  const dispatchEvent = vi.fn();
  vi.stubGlobal("window", { dispatchEvent });
  vi.stubGlobal("fetch", vi.fn()
    .mockResolvedValueOnce(identity("primera"))
    .mockReturnValueOnce(pending)
    .mockResolvedValueOnce(new Response(null, { status: 204 }))
    .mockResolvedValueOnce(identity("segunda")));
  await api.me();
  const previous = api.workspace();
  await api.logout();
  await api.authenticate("login", { email: "segunda@example.invalid", name: "", password: "prueba" });
  finish(Response.json({ detail: "Respuesta de la primera cuenta." }, { status }));
  await expect(previous).rejects.toMatchObject({ status: 409 });
  expect(dispatchEvent).not.toHaveBeenCalled();
});

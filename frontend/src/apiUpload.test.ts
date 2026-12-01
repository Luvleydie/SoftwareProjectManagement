import { afterEach, expect, it, vi } from "vitest";
import { api } from "./api";

afterEach(() => vi.unstubAllGlobals());

it("importa archivos multipart conservando sesión, CSRF y expediente", async () => {
  const imported = { document_id: "doc", workspace_document: { id: "doc", name: "Prueba.pdf" } };
  const fetchMock = vi.fn()
    .mockResolvedValueOnce(new Response(JSON.stringify({ user: { name: "Prueba", email: "test@example.invalid" }, csrf: "test-csrf" })))
    .mockResolvedValueOnce(new Response(JSON.stringify(imported)));
  vi.stubGlobal("fetch", fetchMock);
  await api.me();
  const file = new File(["%PDF-test-only"], "Prueba.pdf", { type: "application/pdf" });
  expect(await api.ingestDocument("case&unexpected=value", file)).toEqual(imported);
  const [url, options] = fetchMock.mock.calls[1];
  expect(url).toBe("/api/pipeline/ingest?case_id=case%26unexpected%3Dvalue");
  expect(options.method).toBe("POST");
  expect(options.credentials).toBe("same-origin");
  expect(options.headers["X-CSRF-Token"]).toBe("test-csrf");
  expect(options.headers).not.toHaveProperty("Content-Type");
  expect(options.body).toBeInstanceOf(FormData);
  expect(options.body.get("file")).toBe(file);
});

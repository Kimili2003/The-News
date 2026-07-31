import { ApiError, buildApiUrl, fetchJson, normalizeApiBaseUrl } from "./client";

describe("API client", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("builds correct URLs with filters", () => {
    const url = buildApiUrl("/api/events", { status: "confirmed", minConfidence: 80, empty: "" });

    expect(url).toContain("/api/events");
    expect(url).toContain("status=confirmed");
    expect(url).toContain("minConfidence=80");
    expect(url).not.toContain("empty=");
  });

  it("normalizes absolute API bases without duplicating the API prefix", () => {
    expect(normalizeApiBaseUrl("https://example.test/api/")).toBe("https://example.test");
    expect(new URL("/api/events", normalizeApiBaseUrl("https://example.test/api")).toString()).toBe(
      "https://example.test/api/events"
    );
  });

  it("rejects unsafe or malformed API base URLs", () => {
    expect(normalizeApiBaseUrl("javascript:alert(1)")).toBe("");
    expect(normalizeApiBaseUrl("https://user:secret@example.test")).toBe("");
    expect(normalizeApiBaseUrl("example.test")).toBe("");
  });

  it("throws a structured error for 404 responses", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue({
      ok: false,
      status: 404,
      json: async () => ({ error: { code: "EVENT_NOT_FOUND", message: "Missing", details: {} } })
    } as Response);

    await expect(fetchJson("/api/events/missing")).rejects.toMatchObject({
      status: 404,
      body: { error: { code: "EVENT_NOT_FOUND", message: "Missing", details: {} } }
    } satisfies Partial<ApiError>);
  });

  it("handles 501 Ask AI responses without producing answers", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue({
      ok: false,
      status: 501,
      json: async () => ({
        error: {
          code: "NOT_IMPLEMENTED",
          message: "Ask AI is not implemented in Step 3.",
          details: { phase: "future_ask_ai_rag" }
        }
      })
    } as Response);

    await expect(fetchJson("/api/ask")).rejects.toMatchObject({
      status: 501,
      body: { error: { code: "NOT_IMPLEMENTED", message: "Ask AI is not implemented in Step 3.", details: { phase: "future_ask_ai_rag" } } }
    });
  });
});

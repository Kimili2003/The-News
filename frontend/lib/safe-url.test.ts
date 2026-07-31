import { safeExternalUrl } from "./safe-url";

describe("safeExternalUrl", () => {
  it("accepts public http and https links", () => {
    expect(safeExternalUrl("https://example.org/evidence?q=1")).toBe(
      "https://example.org/evidence?q=1"
    );
    expect(safeExternalUrl("http://example.org/source")).toBe(
      "http://example.org/source"
    );
  });

  it("rejects executable, relative, malformed, and credential-bearing links", () => {
    expect(safeExternalUrl("javascript:alert(1)")).toBeNull();
    expect(safeExternalUrl("/relative")).toBeNull();
    expect(safeExternalUrl("not a url")).toBeNull();
    expect(safeExternalUrl("https://user:secret@example.org/")).toBeNull();
    expect(safeExternalUrl(null)).toBeNull();
  });
});

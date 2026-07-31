import { safeHttpOrigin } from "./safe-origin";

describe("safeHttpOrigin", () => {
  it("normalizes an HTTP(S) API URL to its origin", () => {
    expect(safeHttpOrigin("https://api.example.org/api?region=ca")).toBe(
      "https://api.example.org"
    );
    expect(safeHttpOrigin("http://127.0.0.1:8000/api")).toBe(
      "http://127.0.0.1:8000"
    );
  });

  it("rejects non-network schemes, credentials, and malformed input", () => {
    expect(safeHttpOrigin("javascript:alert(1)")).toBeNull();
    expect(safeHttpOrigin("data:text/plain,hello")).toBeNull();
    expect(safeHttpOrigin("https://user:secret@example.org/api")).toBeNull();
    expect(safeHttpOrigin("not a url; script-src *")).toBeNull();
    expect(safeHttpOrigin(undefined)).toBeNull();
  });

  it("never carries paths or CSP-like text into the returned source", () => {
    expect(
      safeHttpOrigin("https://api.example.org/path/%3Bscript-src%20*?x=1")
    ).toBe("https://api.example.org");
  });
});

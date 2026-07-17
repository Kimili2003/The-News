import {
  CLAIM_STATUS_VALUES,
  CLAIM_TYPE_VALUES,
  EVENT_STATUS_VALUES,
  SOURCE_TYPE_VALUES,
  SUPPORT_TYPE_VALUES
} from "./common";

describe("frontend contract enums", () => {
  it("matches backend/API canonical enum values", () => {
    expect(EVENT_STATUS_VALUES).toEqual([
      "weak_signal",
      "reported",
      "confirmed",
      "disputed",
      "debunked",
      "resolved",
      "developing"
    ]);
    expect(CLAIM_TYPE_VALUES).toContain("community_signal");
    expect(CLAIM_STATUS_VALUES).toContain("contradicted");
    expect(SUPPORT_TYPE_VALUES).toContain("mentions");
    expect(SOURCE_TYPE_VALUES).toContain("github");
  });
});


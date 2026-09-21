import { describe, expect, it } from "vitest";

import { baseline } from "./baseline";

describe("engineering baseline", () => {
  it("does not enable business features during S0", () => {
    expect(baseline.businessFeaturesEnabled).toBe(false);
  });
});

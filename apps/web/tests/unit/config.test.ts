import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { getHarnessStatusMeta, resolveApiBaseUrl } from "../../lib/config.ts";

describe("Osmosis Act I Web Harness Config", () => {
  it("falls back to default FastAPI local URL when unset", () => {
    assert.equal(resolveApiBaseUrl(undefined), "http://127.0.0.1:8000");
    assert.equal(resolveApiBaseUrl("   "), "http://127.0.0.1:8000");
  });

  it("strips trailing slashes cleanly", () => {
    assert.equal(
      resolveApiBaseUrl("http://localhost:8000///"),
      "http://localhost:8000"
    );
  });

  it("exposes immutable Act I pre-production harness metadata", () => {
    const meta = getHarnessStatusMeta("http://127.0.0.1:8000/");
    assert.equal(meta.phase, "act-1-pre-production");
    assert.equal(meta.primaryModel, "gemini/gemini-4-carbon");
    assert.equal(meta.defaultMockAi, true);
    assert.equal(meta.apiBaseUrl, "http://127.0.0.1:8000");
  });
});

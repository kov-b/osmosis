import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const API_URL = "http://127.0.0.1:8100";

test.describe("Act IV: PWA Manifest, Excerpt Compiler & 20-Second Zero-Signup Demo", () => {
  test("serves valid PWA manifest and runs 1-click Duplicate Merge + 16:8 Conflict demos", async ({
    page,
    request,
  }) => {
    await request.post(`${API_URL}/v1/system/dev-reset`, {
      data: { seed_atoms: [] },
    });

    const manifestRes = await request.get("/manifest.webmanifest");
    expect(manifestRes.status()).toBe(200);
    const manifestJson = (await manifestRes.json()) as {
      short_name: string;
      display: string;
    };
    expect(manifestJson.short_name).toBe("Osmosis");
    expect(manifestJson.display).toBe("standalone");

    await page.goto("/");

    // 1-Click Duplicate Merge Demo (auto-seeds baseline & shows Merge Reinforcement)
    await page.getByTestId("sample-dedupe-btn").click();
    await expect(page.getByTestId("triage-merge-badge")).toBeVisible();
    await page.getByTestId("triage-approve-btn").click();
    await expect(page.getByTestId("slot-card-upon_waking")).toContainText(
      "×2 Evidence"
    );

    // 1-Click 16:8 vs 35g Protein NLI Conflict Demo
    await page.getByTestId("sample-conflict-btn").click();
    await expect(page.getByTestId("nli-conflict-card")).toBeVisible();

    const axe = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
      .analyze();
    expect(axe.violations).toEqual([]);
  });

  test("compiles Book/PDF Excerpt into 3 circadian protocols and renders Mental Model Spaced Review badge", async ({
    page,
    request,
  }) => {
    await request.post(`${API_URL}/v1/system/dev-reset`, {
      data: { seed_atoms: [] },
    });

    await page.goto("/");
    await page.getByTestId("sample-book-excerpt-btn").click();

    await expect(page.getByTestId("multi-atom-proposal-list")).toBeVisible();
    await page.getByTestId("triage-approve-btn").click();
    await expect(page.getByTestId("stat-active-habits")).toHaveText("3");

    // Capture a Mental Model and verify Spaced Review badge in Life Taxonomy Bento
    await page.getByTestId("open-capture-modal-btn").click();
    await page
      .getByTestId("capture-title-input")
      .fill("Gall's Law Systems Principle");
    await page
      .getByTestId("capture-summary-input")
      .fill("Every complex system evolved from a simple system that worked.");
    await page
      .getByTestId("capture-domain-select")
      .selectOption("behavioral-psychology-mental-models");
    await page
      .getByTestId("capture-primitive-select")
      .selectOption("mental_model");
    await page.getByTestId("capture-submit-btn").click();

    await page.getByTestId("tab-taxonomy-bento").click();
    await page
      .getByTestId("bento-domain-behavioral-psychology-mental-models")
      .click();
    await expect(page.getByTestId("mental-model-badge")).toContainText(
      "Mental Model · Spaced Review"
    );

    const axe = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
      .analyze();
    expect(axe.violations).toEqual([]);
  });
});

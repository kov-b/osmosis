import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const API_URL = "http://127.0.0.1:8100";

test.describe("Gate 4: Grounded Validator, Guardrails, Neo4j Graph & Cascading Privacy", () => {
  test("clickbait hype Reel triggers Red-Flag banner, safety caveat & automatic Incubator experiment downgrade", async ({
    page,
    request,
  }) => {
    await request.post(`${API_URL}/v1/system/dev-reset`, {
      data: { seed_atoms: [] },
    });

    await page.goto("/");
    await expect(page.getByTestId("stat-active-habits")).toHaveText("0");
    await expect(page.getByTestId("stat-incubator-count")).toHaveText("0");

    // 1. Verify empirical PubMed citation grounding on standard circadian Reel
    await page
      .getByTestId("social-url-input")
      .fill("https://www.instagram.com/reel/MorningSunPMID/");
    await page.getByTestId("submit-url-btn").click();

    await expect(page.getByTestId("triage-evidence-badge")).toContainText(
      "PMID:32919936"
    );
    await expect(page.getByTestId("triage-citations-list")).toContainText(
      "PMID:32919936"
    );
    await page.getByTestId("triage-reject-btn").click();

    // 2. Submit Clickbait Hype Reel (undiluted oregano oil miracle claim)
    await page.getByTestId("sample-hype-btn").click();

    await expect(page.getByTestId("triage-red-flag-banner")).toBeVisible();
    await expect(page.getByTestId("triage-red-flag-banner")).toContainText(
      "RED FLAG"
    );
    await expect(page.getByTestId("triage-safety-caveat")).toBeVisible();
    await expect(page.getByTestId("triage-hype-warning")).toBeVisible();
    await expect(page.getByTestId("triage-primitive-select")).toHaveValue(
      "experiment"
    );

    // Approving a hype-flagged experiment routes safely to Incubator, never active habits
    await page.getByTestId("triage-approve-btn").click();
    await expect(page.getByTestId("stat-active-habits")).toHaveText("0");
    await expect(page.getByTestId("stat-incubator-count")).toHaveText("1");
  });

  test("Neo4j Relationship Graph, 403 tenant guard, WCAG 2.1 AA Dark/Light, Export & 0-residual Cascading Delete", async ({
    page,
    request,
  }) => {
    await request.post(`${API_URL}/v1/system/dev-reset`, {
      data: {
        seed_atoms: [
          {
            title: "16:8 Time-Restricted Fasting Until Noon",
            claim_summary:
              "Consume zero calories (water or black coffee only) from 20:00 until 12:00 PM upon waking daily.",
            domain_slug: "nutrition-metabolic",
            slot_key: "upon_waking",
            primitive_type: "micro_habit",
            status: "active",
            automaticity_score: 0.4,
          },
        ],
      },
    });

    // Verify cross-user tenant boundary returns HTTP 403 Forbidden
    const crossTenantRes = await request.get(
      `${API_URL}/v1/users/99999999-9999-4999-8999-999999999999/export`
    );
    expect(crossTenantRes.status()).toBe(403);

    await page.goto("/");
    await expect(page.getByTestId("stat-active-habits")).toHaveText("1");

    // Trigger NLI contradiction & approve replacement to record CONTRADICTS edge
    await page
      .getByTestId("social-url-input")
      .fill("https://www.instagram.com/reel/WakingProtein35g/");
    await page.getByTestId("submit-url-btn").click();

    await expect(page.getByTestId("nli-conflict-card")).toBeVisible();
    await page.getByTestId("conflict-res-replace").check();
    await page.getByTestId("triage-approve-btn").click();
    await expect(page.getByTestId("slot-card-upon_waking")).toContainText(
      "35g Early-Morning Protein Intake"
    );

    // Open Neo4j Relationship Graph Explorer tab
    await page.getByTestId("tab-graph-explorer").click();
    await expect(page.getByTestId("knowledge-graph-explorer")).toBeVisible();
    await expect(page.getByTestId("graph-conflict-count")).toHaveText(
      "CONTRADICTS: 1"
    );
    await expect(page.getByTestId("graph-anchor-count")).toHaveText(
      "ANCHORED_TO: 1"
    );
    await expect(page.getByTestId("graph-edge-CONTRADICTS")).toContainText(
      "16:8 Time-Restricted Fasting Until Noon"
    );

    // WCAG 2.1 AA zero-violation contrast audit on Graph Explorer in Dark & Light modes
    const darkGraphAxe = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
      .analyze();
    expect(darkGraphAxe.violations).toEqual([]);

    await page.getByTestId("theme-toggle-btn").click();
    await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
    const lightGraphAxe = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
      .analyze();
    expect(lightGraphAxe.violations).toEqual([]);

    // One-click portable JSON data export
    await page.getByTestId("export-data-btn").click();
    await expect(page.getByTestId("status-banner")).toContainText(
      "Exported portable JSON archive (2 atoms"
    );

    // One-click Cascading Delete modal + WCAG check + 0 residual records proof
    await page.getByTestId("open-delete-modal-btn").click();
    await expect(page.getByTestId("privacy-delete-modal")).toBeVisible();

    const modalAxe = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
      .analyze();
    expect(modalAxe.violations).toEqual([]);

    await page.getByTestId("confirm-cascade-delete-btn").click();
    await expect(page.getByTestId("status-banner")).toContainText(
      "0 residual records remaining"
    );
    await expect(page.getByTestId("stat-active-habits")).toHaveText("0");
    await expect(page.getByTestId("stat-incubator-count")).toHaveText("0");
    await expect(page.getByTestId("graph-conflict-count")).toHaveText(
      "CONTRADICTS: 0"
    );
    await expect(page.getByTestId("graph-anchor-count")).toHaveText(
      "ANCHORED_TO: 0"
    );
  });
});

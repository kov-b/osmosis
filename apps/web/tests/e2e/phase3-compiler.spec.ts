import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const API_URL = "http://127.0.0.1:8100";

test.describe("Gate 3: 6-Node LangGraph Compiler, Dedupe & NLI Conflict Card", () => {
  test("multi-point Reel splits cleanly into 3 atoms across distinct circadian slots", async ({
    page,
    request,
  }) => {
    await request.post(`${API_URL}/v1/system/dev-reset`, {
      data: { seed_atoms: [] },
    });

    await page.goto("/");
    await expect(page.getByTestId("stat-active-habits")).toHaveText("0");

    await page.getByTestId("sample-multitip-btn").click();

    await expect(page.getByTestId("multi-atom-proposal-list")).toBeVisible();
    await expect(page.getByTestId("split-proposal-item-0")).toContainText(
      "500ml Morning Hydration Upon Waking"
    );
    await expect(page.getByTestId("split-proposal-item-1")).toContainText(
      "2-Minute Bar Dead Hang & Mobility"
    );
    await expect(page.getByTestId("split-proposal-item-2")).toContainText(
      "Single MIT Index Card Before Slack"
    );

    await page.getByTestId("triage-approve-btn").click();
    await expect(page.getByTestId("stat-active-habits")).toHaveText("3");
    await expect(page.getByTestId("slot-card-upon_waking")).toContainText(
      "500ml Morning Hydration Upon Waking"
    );
    await expect(page.getByTestId("slot-card-morning_ramp")).toContainText(
      "2-Minute Bar Dead Hang & Mobility"
    );
    await expect(page.getByTestId("slot-card-deep_work")).toContainText(
      "Single MIT Index Card Before Slack"
    );
  });

  test("semantic duplicate hydration tip (>=0.86) increments evidence_count to ×2 Evidence", async ({
    page,
    request,
  }) => {
    await request.post(`${API_URL}/v1/system/dev-reset`, {
      data: {
        seed_atoms: [
          {
            title: "500ml Morning Hydration Upon Waking",
            claim_summary:
              "Drink 500ml water with a pinch of electrolytes immediately upon waking.",
            domain_slug: "nutrition-metabolic",
            slot_key: "upon_waking",
            primitive_type: "micro_habit",
            status: "active",
            automaticity_score: 0.25,
          },
        ],
      },
    });

    await page.goto("/");
    await expect(page.getByTestId("stat-active-habits")).toHaveText("1");

    await page
      .getByTestId("social-url-input")
      .fill("https://www.instagram.com/reel/DuplicateHydration/");
    await page.getByTestId("submit-url-btn").click();

    await expect(page.getByTestId("triage-merge-badge")).toBeVisible();
    await expect(page.getByTestId("triage-merge-badge")).toContainText(
      "Merge Reinforcement"
    );

    await page.getByTestId("triage-approve-btn").click();
    await expect(page.getByTestId("stat-active-habits")).toHaveText("1");
    await expect(page.getByTestId("slot-card-upon_waking")).toContainText(
      "×2 Evidence"
    );
  });

  test("16:8 Fasting vs 35g Waking Protein triggers NLI Conflict Card and passes WCAG 2.1 AA", async ({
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

    await page.goto("/");
    await page
      .getByTestId("social-url-input")
      .fill("https://www.instagram.com/reel/WakingProtein35g/");
    await page.getByTestId("submit-url-btn").click();

    await expect(page.getByTestId("nli-conflict-card")).toBeVisible();
    await expect(page.getByTestId("nli-conflict-card")).toContainText("16:8");

    // Verify WCAG 2.1 AA zero-violation contrast on Conflict Card in Dark & Light modes
    const darkAxe = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
      .analyze();
    expect(darkAxe.violations).toEqual([]);

    await page.getByTestId("theme-toggle-btn").click();
    await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
    const lightAxe = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
      .analyze();
    expect(lightAxe.violations).toEqual([]);

    // Resolve by replacing existing fasting protocol with morning protein
    await page.getByTestId("conflict-res-replace").check();
    await page.getByTestId("triage-approve-btn").click();

    await expect(page.getByTestId("slot-card-upon_waking")).toContainText(
      "35g Early-Morning Protein Intake"
    );
    await expect(page.getByTestId("slot-card-upon_waking")).not.toContainText(
      "16:8 Time-Restricted Fasting Until Noon"
    );
  });
});

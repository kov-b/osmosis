import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const API_URL = "http://127.0.0.1:8100";

test.describe("Gate 1: Core Lifestyle Engine & WCAG 2.1 AA Accessibility", () => {
  test("manual capture, cognitive load overflow to Incubator, and atomic Habit Swap", async ({
    page,
    request,
  }) => {
    const resetRes = await request.post(`${API_URL}/v1/system/dev-reset`, {
      data: { seed_atoms: [] },
    });
    expect(resetRes.ok()).toBeTruthy();

    await page.goto("/");
    await expect(
      page.getByTestId("slot-capacity-upon_waking")
    ).toHaveText("0 / 3 Active");

    // Capture 3 habits to fill Upon Waking (3/3)
    const morningHabits = [
      "Morning Outdoor Sunlight",
      "500ml Electrolyte Water",
      "2-Minute Mobility Hang",
    ];
    for (const [idx, title] of morningHabits.entries()) {
      await page.getByTestId("open-capture-modal-btn").click();
      await page.getByTestId("capture-title-input").fill(title);
      await page
        .getByTestId("capture-summary-input")
        .fill(`Actionable circadian morning step: ${title}.`);
      await page
        .getByTestId("capture-anchor-input")
        .fill("After feet touch floor");
      await page.getByTestId("capture-submit-btn").click();

      await expect(
        page.getByTestId("slot-capacity-upon_waking")
      ).toHaveText(`${idx + 1} / 3 Active`);
    }

    // 4th habit into Upon Waking MUST overflow automatically to Incubator Queue
    await page.getByTestId("open-capture-modal-btn").click();
    await page
      .getByTestId("capture-title-input")
      .fill("Cold Water Face Splash");
    await page
      .getByTestId("capture-summary-input")
      .fill("Brief cold water immersion for morning alertness.");
    await page.getByTestId("capture-submit-btn").click();

    await expect(page.getByTestId("status-banner")).toContainText(
      "Routed automatically to Incubator Queue"
    );
    await expect(
      page.getByTestId("slot-capacity-upon_waking")
    ).toHaveText("3 / 3 Active");
    await expect(page.getByTestId("stat-incubator-count")).toHaveText("1");
    await expect(page.getByTestId("incubator-queue-panel")).toContainText(
      "Cold Water Face Splash"
    );

    // Swap Cold Water Face Splash into Upon Waking via Habit Swap Modal
    await page
      .getByRole("button", { name: /Swap Into Upon Waking/i })
      .click();
    await expect(page.getByTestId("habit-swap-modal")).toBeVisible();
    await page.getByTestId("confirm-habit-swap-btn").click();

    await expect(
      page.getByTestId("slot-card-upon_waking")
    ).toContainText("Cold Water Face Splash");
    await expect(
      page.getByTestId("slot-capacity-upon_waking")
    ).toHaveText("3 / 3 Active");
  });

  test("forgiving automaticity EMA graduation (>=80%) and one-click Incubator promotion", async ({
    page,
    request,
  }) => {
    const resetRes = await request.post(`${API_URL}/v1/system/dev-reset`, {
      data: {
        seed_atoms: [
          {
            title: "Morning Sunlight Anchor",
            claim_summary: "10 minutes outdoor daylight upon waking.",
            anchor_cue: "After morning water",
            domain_slug: "sleep-circadian",
            slot_key: "upon_waking",
            primitive_type: "micro_habit",
            status: "active",
            automaticity_score: 0.792,
          },
          {
            title: "Delayed 90m Caffeine",
            claim_summary: "Wait 90 minutes post-wake before first espresso.",
            domain_slug: "sleep-circadian",
            slot_key: "upon_waking",
            primitive_type: "micro_habit",
            status: "incubator",
            automaticity_score: 0.0,
          },
        ],
      },
    });
    expect(resetRes.ok()).toBeTruthy();

    await page.goto("/");
    await expect(
      page.getByTestId("slot-capacity-upon_waking")
    ).toHaveText("1 / 3 Active");

    // Complete check-in -> crosses 80% threshold -> graduates to Second Nature
    await page
      .getByRole("button", { name: "Complete Morning Sunlight Anchor" })
      .click();

    await expect(page.getByTestId("status-banner")).toContainText(
      "graduated to Second Nature"
    );
    await expect(
      page.getByTestId("second-nature-list-upon_waking")
    ).toContainText("Morning Sunlight Anchor");
    await expect(page.getByTestId("stat-second-nature-count")).toHaveText("1");
    await expect(
      page.getByTestId("slot-capacity-upon_waking")
    ).toHaveText("0 / 3 Active");

    // Promote top Incubator item directly from the Graduation Banner
    await page.getByTestId("graduation-promote-btn").click();
    await expect(
      page.getByTestId("slot-card-upon_waking")
    ).toContainText("Delayed 90m Caffeine");
    await expect(page.getByTestId("stat-incubator-count")).toHaveText("0");
  });

  test("Life Taxonomy Bento Explorer and WCAG 2.1 AA zero-violation contrast in Dark & Light themes", async ({
    page,
    request,
  }) => {
    await request.post(`${API_URL}/v1/system/dev-reset`, {
      data: {
        seed_atoms: [
          {
            title: "Post-Meal 10m Walk",
            claim_summary: "Brisk 10-minute walk after midday carbohydrates.",
            domain_slug: "nutrition-metabolic",
            slot_key: "midday_fuel",
            primitive_type: "contextual_rule",
            status: "active",
            automaticity_score: 0.35,
          },
          {
            title: "Queued NSDR Reset",
            claim_summary: "12-minute afternoon non-sleep deep rest.",
            domain_slug: "neuroscience-focus",
            slot_key: "afternoon_reset",
            primitive_type: "micro_habit",
            status: "incubator",
            automaticity_score: 0.0,
          },
        ],
      },
    });

    await page.goto("/");
    await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");

    // 1. WCAG 2.1 AA scan on Today's Flow in Dark Mode
    const darkFlowAxe = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
      .analyze();
    expect(darkFlowAxe.violations).toEqual([]);

    // 2. WCAG 2.1 AA scan on Manual Capture Modal in Dark Mode
    await page.getByTestId("open-capture-modal-btn").click();
    await expect(page.getByTestId("manual-capture-modal")).toBeVisible();
    const darkModalAxe = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
      .analyze();
    expect(darkModalAxe.violations).toEqual([]);
    await page.keyboard.press("Escape");

    // 3. Switch to Light Mode & verify WCAG 2.1 AA on Today's Flow
    await page.getByTestId("theme-toggle-btn").click();
    await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
    const lightFlowAxe = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
      .analyze();
    expect(lightFlowAxe.violations).toEqual([]);

    // 4. Switch to Life Taxonomy Bento Explorer (11 Domains) & verify WCAG 2.1 AA in Light Mode
    await page.getByTestId("tab-taxonomy-bento").click();
    await expect(page.getByTestId("taxonomy-bento-explorer")).toBeVisible();
    await page.getByTestId("bento-domain-nutrition-metabolic").click();
    await expect(page.getByTestId("selected-domain-detail")).toContainText(
      "Post-Meal 10m Walk"
    );
    const lightBentoAxe = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
      .analyze();
    expect(lightBentoAxe.violations).toEqual([]);
  });
});

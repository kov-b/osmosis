import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const API_URL = "http://127.0.0.1:8100";

test.describe("Gate 2: Multimodal Social Link Ingestion, SSE & Tier-2 Fallback", () => {
  test("streams X, IG Reel, and YouTube stages via SSE, hits Tier-0 cache, and enforces HITL triage", async ({
    page,
    request,
  }) => {
    const resetRes = await request.post(`${API_URL}/v1/system/dev-reset`, {
      data: { seed_atoms: [] },
    });
    expect(resetRes.ok()).toBeTruthy();

    await page.goto("/");
    await expect(page.getByTestId("stat-active-habits")).toHaveText("0");

    // 1. Paste X/Twitter thread link -> streams stages -> pauses at HITL Triage
    await page
      .getByTestId("social-url-input")
      .fill("https://twitter.com/calnewport/status/900100?s=20&t=xyz");
    await page.getByTestId("submit-url-btn").click();

    await expect(page.getByTestId("hitl-triage-card")).toBeVisible();
    await expect(
      page.getByTestId("sse-stage-pill-extracting")
    ).toBeVisible();
    await expect(
      page.getByTestId("sse-stage-pill-validating")
    ).toBeVisible();
    await expect(page.getByTestId("sse-stage-pill-slotting")).toBeVisible();
    await expect(
      page.getByTestId("sse-stage-pill-ready_for_triage")
    ).toBeVisible();

    // Verify zero routine mutation before HITL approval
    await expect(page.getByTestId("stat-active-habits")).toHaveText("0");
    await page.getByTestId("triage-approve-btn").click();
    await expect(page.getByTestId("stat-active-habits")).toHaveText("1");

    // 2. Paste Instagram Reel link -> approve -> 2 active habits
    await page
      .getByTestId("social-url-input")
      .fill("https://www.instagram.com/reel/MorningSun77/?igsh=first_share");
    await page.getByTestId("submit-url-btn").click();
    await expect(page.getByTestId("hitl-triage-card")).toBeVisible();
    await page.getByTestId("triage-approve-btn").click();
    await expect(page.getByTestId("stat-active-habits")).toHaveText("2");

    // 3. Re-paste same IG Reel with different tracking params -> Tier-0 Cache Hit!
    await page
      .getByTestId("social-url-input")
      .fill(
        "https://instagram.com/reels/MorningSun77?igsh=second_share&utm_source=ig_web"
      );
    await page.getByTestId("submit-url-btn").click();
    await expect(page.getByTestId("tier0-cache-hit-badge")).toBeVisible();
    await expect(page.getByTestId("hitl-triage-card")).toBeVisible();
    await page.getByTestId("triage-reject-btn").click();
    await expect(page.getByTestId("hitl-triage-card")).toBeHidden();
    await expect(page.getByTestId("stat-active-habits")).toHaveText("2");

    // 4. Paste YouTube short link -> approve -> 3 active habits
    await page
      .getByTestId("social-url-input")
      .fill("https://youtu.be/PostMealWalk99?si=yt_track");
    await page.getByTestId("submit-url-btn").click();
    await expect(page.getByTestId("hitl-triage-card")).toBeVisible();
    await page.getByTestId("triage-approve-btn").click();
    await expect(page.getByTestId("stat-active-habits")).toHaveText("3");
  });

  test("private URL gracefully triggers Tier-2 User Assist with zero crashes and passes WCAG 2.1 AA", async ({
    page,
    request,
  }) => {
    await request.post(`${API_URL}/v1/system/dev-reset`, {
      data: { seed_atoms: [] },
    });

    await page.goto("/");
    await page.getByTestId("sample-private-btn").click();

    await expect(page.getByTestId("tier2-assist-dropzone")).toBeVisible();
    await expect(
      page.getByTestId("sse-stage-pill-needs_user_assist")
    ).toBeVisible();

    // WCAG 2.1 AA scan on Tier-2 User Assist Dropzone in Dark Mode
    const darkAssistAxe = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
      .analyze();
    expect(darkAssistAxe.violations).toEqual([]);

    // Paste caption to resume compilation -> reaches HITL Triage Card
    await page
      .getByTestId("tier2-assist-textarea")
      .fill(
        "Step outdoors within 20 minutes of waking for 10 minutes of natural morning sunlight."
      );
    await page.getByTestId("tier2-assist-submit-btn").click();

    await expect(page.getByTestId("hitl-triage-card")).toBeVisible();

    // Switch to Light Mode & verify WCAG 2.1 AA on HITL Triage Card
    await page.getByTestId("theme-toggle-btn").click();
    await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
    const lightTriageAxe = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
      .analyze();
    expect(lightTriageAxe.violations).toEqual([]);

    await page.getByTestId("triage-approve-btn").click();
    await expect(page.getByTestId("stat-active-habits")).toHaveText("1");
  });
});

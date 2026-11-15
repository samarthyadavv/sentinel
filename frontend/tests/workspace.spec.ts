import { test, expect } from "@playwright/test";
test("OIDC sign-in, upload, processing, cited answer, and deletion", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Sign in to your workspace" }).click();
  await expect(
    page.getByRole("button", { name: "New workspace", exact: false }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "New workspace", exact: false })
    .click();
  await page
    .getByLabel("Workspace name")
    .fill("Browser workspace " + Date.now());
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Create workspace", exact: false })
    .click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await page
    .getByRole("navigation")
    .getByRole("button", { name: "Documents", exact: false })
    .click();
  await page
    .locator("input[type=file]")
    .setInputFiles({
      name: "security-policy.md",
      mimeType: "text/markdown",
      buffer: Buffer.from(
        "Company security policy: administrators must use hardware security keys for sign-in. Keys are mandatory for production access.",
      ),
    });
  await expect(page.getByText("ready", { exact: true })).toBeVisible({
    timeout: 45000,
  });
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await page
    .getByLabel("Your question")
    .fill("What security keys must administrators use?");
  await page.getByRole("button", { name: "Send question" }).click();
  await expect(page.locator("summary")).toContainText("security-policy.md");
  await page.locator("summary").click();
  await expect(page.locator(".citations details p")).toContainText(
    "hardware security keys",
  );
  await page.screenshot({
    path: "test-results/ask-desktop.png",
    fullPage: true,
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.locator("body")).toHaveJSProperty("scrollWidth", 390);
  await page.screenshot({
    path: "test-results/ask-mobile.png",
    fullPage: true,
  });
  await page
    .getByRole("navigation")
    .getByRole("button", { name: "Documents", exact: false })
    .click();
  page.once("dialog", (d) => d.accept());
  await page.getByTitle("Delete security-policy.md").click();
  await expect(
    page.getByRole("heading", { name: "Your library is empty" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Settings", exact: true }).click();
  await page.getByLabel("Key name").fill("E2E integration");
  await page.getByRole("button", { name: "Create", exact: true }).click();
  await expect(page.locator(".secret code")).toContainText("snt_");
  await page.getByRole("button", { name: "Dismiss", exact: true }).click();
  await page.getByRole("button", { name: "Revoke", exact: true }).click();
  await expect(page.getByText(/Ask · Revoked/i)).toBeVisible();
});

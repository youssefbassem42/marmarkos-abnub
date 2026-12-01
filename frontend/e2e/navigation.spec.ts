import { expect, test } from "@playwright/test";

/**
 * The way back to the landing page.
 *
 * The blog, the administration and the footer had no way home: a
 * member who arrived deep in the platform had to guess the address.
 * This journey proves it in the browser: every one of them leads to
 * the landing page, and so does the logo.
 */

const ADMIN = {
  email: "e2e-admin@example.com",
  password: "E2eAdmin!2026",
};

const HOME = "العودة إلى الصفحة الرئيسية";

async function signIn(page: import("@playwright/test").Page) {
  await page.goto("/login");
  await page.locator("#email").fill(ADMIN.email);
  await page.locator("#password").fill(ADMIN.password);
  await page
    .getByRole("button", { name: /تسجيل الدخول|دخول|sign in/i })
    .click();
  await page.waitForURL(/\/profile|\/$/, { timeout: 20_000 });
}

test.describe("the way back to the landing page", () => {
  test("the blog leads home", async ({ page }) => {
    await page.goto("/blog");

    await page.getByRole("link", { name: HOME }).first().click();
    await page.waitForURL(/\/$|\/#/, { timeout: 20_000 });
    await expect(page).toHaveURL(/\/$/);
  });

  test("the administration leads home", async ({ page }) => {
    await signIn(page);

    await page.goto("/admin/dashboard");
    await page.getByRole("link", { name: HOME }).first().click();
    await page.waitForURL(/\/$|\/#/, { timeout: 20_000 });
    await expect(page).toHaveURL(/\/$/);
  });

  test("the logo of the footer leads home", async ({ page }) => {
    await page.goto("/about-us");

    await page.locator("footer").getByRole("link", { name: HOME }).click();
    await page.waitForURL(/\/$|\/#/, { timeout: 20_000 });
    await expect(page).toHaveURL(/\/$/);
  });
});

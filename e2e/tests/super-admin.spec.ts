import { expect, test } from "@playwright/test";
import { DEV_PASSWORD, shot, signIn, totp } from "./helpers";

// §6.1 onboarding: Super Admin enrols MFA, creates a tenant, and sees counts but no tenant content.
test("super admin enrols MFA, creates and suspends a tenant", async ({ page }) => {
  await signIn(page, "superadmin@cognivue.example.com");
  await expect(page.getByRole("heading", { name: "Protect your account" })).toBeVisible();
  await page.getByRole("button", { name: "Set up authenticator" }).click();
  const secret = (await page.locator("code.secret").textContent())!.trim();
  await shot(page, "06-mfa-enrolment");
  await page.getByLabel(/6-digit code/).fill(totp(secret));
  await page.getByRole("button", { name: "Verify and turn on" }).click();

  await expect(page.getByRole("heading", { name: "Tenants", exact: true })).toBeVisible();
  const slug = `e2e-${Date.now()}`;
  await page.getByLabel("Organization name").fill("E2E Hiring Co");
  await page.getByLabel("Workspace slug").fill(slug);
  await page.getByLabel("Segment").selectOption("agency");
  await page.getByLabel("First Organization Admin email").fill(`${slug}@example.com`);
  await page.getByRole("button", { name: "Create tenant" }).click();
  await expect(page.getByText(/Tenant created/)).toBeVisible();
  const row = page.getByRole("row", { name: new RegExp(slug) });
  await expect(row).toContainText("active");

  page.once("dialog", (dialog) => dialog.accept());
  await row.getByRole("button", { name: "Suspend" }).click();
  await expect(row).toContainText("suspended");
  await shot(page, "07-tenants");

  // Org-only pages are not available to the platform admin.
  await page.goto("/users");
  await expect(page.getByRole("heading", { name: "Not available" })).toBeVisible();

  // Next sign-in requires the second factor.
  await page.getByRole("button", { name: "Sign out" }).click();
  await signIn(page, "superadmin@cognivue.example.com", DEV_PASSWORD);
  await expect(page.getByLabel("Verification code")).toBeVisible();
  // Wait for a fresh TOTP window so the code differs from the one used at enrolment.
  await page.waitForTimeout(31_000 - (Date.now() % 30_000));
  await page.getByLabel("Verification code").fill(totp(secret));
  await page.getByRole("button", { name: "Verify" }).click();
  await expect(page.getByRole("heading", { name: "Tenants", exact: true })).toBeVisible();
});

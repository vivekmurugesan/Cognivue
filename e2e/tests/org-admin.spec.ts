import { expect, test } from "@playwright/test";
import { shot, signIn, signOut, tokenFromEmail } from "./helpers";

// §16.1: a tenant administrator can invite users and assign role-based permissions.
test("org admin invites a user who activates, signs in with limited access, and is deactivated", async ({ page }) => {
  const email = `e2e-${Date.now()}@example.com`;

  await signIn(page, "org-admin@acme.example.com");
  await expect(page.getByRole("heading", { name: /Welcome/ })).toBeVisible();
  await shot(page, "01-org-dashboard");

  await page.getByRole("link", { name: "Users", exact: true }).click();
  await page.getByLabel("Work email").fill(email);
  await page.getByRole("checkbox", { name: /Interviewer/ }).check();
  await page.getByRole("checkbox", { name: /Recruiter/ }).uncheck();
  await page.getByRole("button", { name: "Send invitation" }).click();
  await expect(page.getByText(`Invitation sent to ${email}.`)).toBeVisible();
  await expect(page.getByRole("cell", { name: email })).toBeVisible();
  await shot(page, "02-users");
  await signOut(page);

  const token = await tokenFromEmail(email);
  await page.goto(`/accept-invitation?token=${token}`);
  await expect(page.getByText("Acme Talent Partners")).toBeVisible();
  await page.getByLabel("Full name").fill("Ivy Interviewer");
  await page.getByLabel("Password", { exact: true }).fill("Interviewer-pass-2026");
  await page.getByLabel("Repeat password").fill("Interviewer-pass-2026");
  await shot(page, "03-accept-invitation");
  await page.getByRole("button", { name: "Activate account" }).click();
  await expect(page.getByText("Your account is ready")).toBeVisible();

  // The same link cannot be used twice.
  await page.goto(`/accept-invitation?token=${token}`);
  await expect(page.getByRole("heading", { name: "Invitation unavailable" })).toBeVisible();

  await signIn(page, email, "Interviewer-pass-2026");
  await expect(page.getByRole("heading", { name: "Welcome, Ivy Interviewer" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Users", exact: true })).toHaveCount(0);
  await page.goto("/users");
  await expect(page.getByRole("heading", { name: "Not available" })).toBeVisible();
  await signOut(page);

  await signIn(page, "org-admin@acme.example.com");
  await page.getByRole("link", { name: "Users", exact: true }).click();
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("row", { name: new RegExp(email) }).getByRole("button", { name: "Deactivate" }).click();
  await expect(page.getByText(`${email} deactivated.`)).toBeVisible();

  await page.getByRole("link", { name: "Audit log", exact: true }).click();
  await expect(page.getByRole("cell", { name: "user.deactivated" }).first()).toBeVisible();
  await expect(page.getByRole("cell", { name: "user.activated" }).first()).toBeVisible();
  await shot(page, "04-audit-log");
});

test("organization settings are validated and saved", async ({ page }) => {
  await signIn(page, "org-admin@globex.example.com");
  await page.getByRole("link", { name: "Organization settings", exact: true }).click();
  await page.getByLabel("Primary colour").fill("not-a-colour");
  await page.getByRole("button", { name: "Save settings" }).click();
  await expect(page.getByRole("alert")).toContainText("hex colour");
  await page.getByLabel("Primary colour").fill("#0b6e4f");
  await page.getByLabel("Keep candidate data for (days)").fill("180");
  await page.getByRole("button", { name: "Save settings" }).click();
  await expect(page.getByText("Settings saved.")).toBeVisible();
  await shot(page, "05-settings");
});

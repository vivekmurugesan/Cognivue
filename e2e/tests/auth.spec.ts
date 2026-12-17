import { expect, test } from "@playwright/test";
import { DEV_PASSWORD, shot, signIn, tokenFromEmail } from "./helpers";

test("wrong password shows a generic error", async ({ page }) => {
  await signIn(page, "recruiter@acme.example.com", "definitely-wrong-password");
  await expect(page.getByRole("alert")).toHaveText("Invalid email or password");
  await shot(page, "00-login-error");
});

test("password reset by email", async ({ page }) => {
  const email = "support@globex.example.com";
  await page.goto("/forgot-password");
  await page.getByLabel("Work email").fill(email);
  await page.getByRole("button", { name: "Send reset link" }).click();
  await expect(page.getByText(/we have emailed a reset link/)).toBeVisible();

  const token = await tokenFromEmail(email);
  await page.goto(`/reset-password?token=${token}`);
  await page.getByLabel("New password").fill("Brand-new-password-77");
  await page.getByLabel("Repeat password").fill("Brand-new-password-77");
  await page.getByRole("button", { name: "Change password" }).click();
  await expect(page.getByText("Your password has been changed")).toBeVisible();

  await signIn(page, email, DEV_PASSWORD);
  await expect(page.getByRole("alert")).toHaveText("Invalid email or password");
  await signIn(page, email, "Brand-new-password-77");
  await expect(page.getByRole("heading", { name: /Welcome/ })).toBeVisible();
});

test("protected pages redirect to sign-in", async ({ page }) => {
  await page.goto("/users");
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
});

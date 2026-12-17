import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Session } from "../api";
import { AuthProvider } from "../auth";
import { Layout } from "../components/Layout";

const base: Session = {
  user: {
    id: "u1", tenant_id: "t1", email: "r@example.com", full_name: "Rae Recruiter", roles: ["recruiter"],
    status: "active", mfa_enabled: false, last_login_at: null, created_at: "2026-01-01T00:00:00Z",
  },
  tenant: {
    id: "t1", name: "Acme", slug: "acme", segment: "agency", status: "active", plan_code: null,
    settings: { branding: { primary_color: null, logo_url: null }, retention: { candidate_data_days: 365 }, ai: { permitted_providers: ["openai"] } },
    created_at: "2026-01-01T00:00:00Z",
  },
  permissions: ["org.profile.read"],
  stage: "full",
};

async function renderWith(session: Session) {
  vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(new Response(JSON.stringify(session), { status: 200 }))));
  render(
    <AuthProvider>
      <MemoryRouter>
        <Layout />
      </MemoryRouter>
    </AuthProvider>,
  );
  await screen.findByText("Acme");
}

afterEach(() => vi.unstubAllGlobals());

describe("Layout navigation", () => {
  it("hides admin pages from a recruiter", async () => {
    await renderWith(base);
    expect(screen.getByRole("link", { name: "Dashboard" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Users" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Audit log" })).not.toBeInTheDocument();
  });

  it("shows admin pages to an organization admin", async () => {
    await renderWith({
      ...base,
      user: { ...base.user, roles: ["org_admin"] },
      permissions: ["org.profile.read", "org.profile.manage", "users.read", "users.manage", "audit.read"],
    });
    expect(screen.getByRole("link", { name: "Users" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Organization settings" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Audit log" })).toBeInTheDocument();
  });
});

import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../auth";
import { Login } from "../pages/Login";

function respond(status: number, body: unknown) {
  return Promise.resolve(new Response(JSON.stringify(body), { status }));
}

afterEach(() => vi.unstubAllGlobals());

describe("Login", () => {
  it("asks for a verification code when MFA is required", async () => {
    const fetchMock = vi.fn((url: string) => {
      if (url === "/api/v1/auth/session") return respond(401, { detail: "Not authenticated" });
      return respond(401, { detail: "mfa_required" });
    });
    vi.stubGlobal("fetch", fetchMock);
    render(
      <AuthProvider>
        <MemoryRouter>
          <Login />
        </MemoryRouter>
      </AuthProvider>,
    );
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Work email"), "admin@example.com");
    await user.type(screen.getByLabelText("Password"), "a-password-123");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByLabelText("Verification code")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("shows a generic error for bad credentials", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string) =>
        url === "/api/v1/auth/session"
          ? respond(401, { detail: "Not authenticated" })
          : respond(401, { detail: "Invalid email or password" }),
      ),
    );
    render(
      <AuthProvider>
        <MemoryRouter>
          <Login />
        </MemoryRouter>
      </AuthProvider>,
    );
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Work email"), "x@example.com");
    await user.type(screen.getByLabelText("Password"), "wrong-password");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Invalid email or password");
  });
});

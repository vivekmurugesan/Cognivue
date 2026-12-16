import { afterEach, describe, expect, it, vi } from "vitest";
import { api, ApiError } from "../api";

function mockFetch(status: number, body: unknown, headers: Record<string, string> = {}) {
  const fetchMock = vi.fn(() =>
    Promise.resolve(new Response(body === undefined ? null : JSON.stringify(body), { status, headers })),
  );
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function headersOf(mock: { mock: { calls: unknown[][] } }, call: number): Record<string, string> {
  return (mock.mock.calls[call][1] as RequestInit).headers as Record<string, string>;
}

async function failure(promise: Promise<unknown>): Promise<ApiError> {
  try {
    await promise;
  } catch (error) {
    return error as ApiError;
  }
  throw new Error("expected the request to fail");
}

afterEach(() => {
  vi.unstubAllGlobals();
  document.cookie = "cv_csrf=; expires=Thu, 01 Jan 1970 00:00:00 GMT";
});

describe("api client", () => {
  it("sends the CSRF token on unsafe requests only", async () => {
    document.cookie = "cv_csrf=abc123";
    const fetchMock = mockFetch(200, { ok: true });
    await api("/x", { method: "POST", body: { a: 1 } });
    expect(headersOf(fetchMock, 0)["X-CSRF-Token"]).toBe("abc123");
    await api("/x");
    expect(headersOf(fetchMock, 1)["X-CSRF-Token"]).toBeUndefined();
  });

  it("surfaces the API's error message and request id", async () => {
    mockFetch(409, { detail: "Slug is already taken" }, { "X-Request-ID": "req-1" });
    const error = await failure(api("/x"));
    expect(error).toBeInstanceOf(ApiError);
    expect(error.message).toBe("Slug is already taken");
    expect(error.requestId).toBe("req-1");
  });

  it("formats validation errors by field", async () => {
    mockFetch(422, { detail: [{ loc: ["body", "email"], msg: "value is not a valid email address" }] });
    const error = await failure(api("/x"));
    expect(error.message).toBe("email: value is not a valid email address");
  });

  it("hides server internals on 500", async () => {
    mockFetch(500, { trace: "secret" });
    const error = await failure(api("/x"));
    expect(error.message).toBe("Something went wrong. Please try again.");
  });
});

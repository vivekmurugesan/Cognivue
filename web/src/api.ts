/** Minimal API client. Sessions use an HttpOnly cookie; unsafe requests send the
 * CSRF token from the readable cv_csrf cookie in the X-CSRF-Token header. */

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    public requestId?: string,
  ) {
    super(message);
  }
}

function csrfToken(): string {
  const match = document.cookie.match(/(?:^|;\s*)cv_csrf=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : "";
}

function messageFrom(body: unknown, status: number): string {
  if (body && typeof body === "object" && "detail" in body) {
    const detail = (body as { detail: unknown }).detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) {
      return detail
        .map((d: { loc?: unknown[]; msg?: string }) => {
          const field = d.loc?.filter((p) => p !== "body").join(".");
          return field ? `${field}: ${d.msg}` : d.msg;
        })
        .join("; ");
    }
  }
  if (status === 429) return "Too many attempts. Please wait and try again.";
  if (status >= 500) return "Something went wrong. Please try again.";
  return `Request failed (${status})`;
}

export async function api<T = unknown>(
  path: string,
  options: { method?: string; body?: unknown } = {},
): Promise<T> {
  const method = options.method ?? "GET";
  const headers: Record<string, string> = { Accept: "application/json" };
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  if (method !== "GET") headers["X-CSRF-Token"] = csrfToken();
  const response = await fetch(path, {
    method,
    headers,
    credentials: "same-origin",
    body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
  });
  if (response.status === 204) return undefined as T;
  const text = await response.text();
  const body = text ? JSON.parse(text) : undefined;
  if (!response.ok) {
    throw new ApiError(
      response.status,
      messageFrom(body, response.status),
      response.headers.get("X-Request-ID") ?? undefined,
    );
  }
  return body as T;
}

// --- Types mirrored from the API schemas -----------------------------------------
export type Role =
  | "super_admin"
  | "org_admin"
  | "recruiter"
  | "assessment_author"
  | "interviewer"
  | "support";

export const TENANT_ROLES: { value: Role; label: string; description: string }[] = [
  { value: "org_admin", label: "Organization Admin", description: "Users, settings, audit" },
  { value: "recruiter", label: "Recruiter", description: "Invitations and pipeline" },
  { value: "assessment_author", label: "Assessment Author", description: "Tasks and rubrics" },
  { value: "interviewer", label: "Interviewer", description: "Report review" },
  { value: "support", label: "Support / Compliance", description: "Audit and support access" },
];

export const roleLabel = (role: string) =>
  role === "super_admin"
    ? "Super Admin"
    : (TENANT_ROLES.find((r) => r.value === role)?.label ?? role);

export interface User {
  id: string;
  tenant_id: string | null;
  email: string;
  full_name: string | null;
  roles: Role[];
  status: "active" | "deactivated";
  mfa_enabled: boolean;
  last_login_at: string | null;
  created_at: string;
}

export interface OrgSettings {
  branding: { primary_color: string | null; logo_url: string | null };
  retention: { candidate_data_days: number };
  ai: { permitted_providers: string[] };
}

export interface Tenant {
  id: string;
  name: string;
  slug: string;
  segment: "agency" | "corporate";
  status: "active" | "suspended";
  plan_code: string | null;
  settings: OrgSettings;
  created_at: string;
}

export interface TenantSummary extends Tenant {
  active_users: number;
  pending_invitations: number;
}

export interface Session {
  user: User;
  tenant: Tenant | null;
  permissions: string[];
  stage: "full" | "mfa_enroll";
}

export interface Invitation {
  id: string;
  email: string;
  roles: Role[];
  status: string;
  expires_at: string;
  created_at: string;
}

export interface AuditEvent {
  id: number;
  seq: number;
  occurred_at: string;
  actor_type: string;
  actor_id: string | null;
  action: string;
  target_type: string | null;
  target_id: string | null;
  outcome: string;
  ip: string | null;
  request_id: string | null;
  details: Record<string, unknown>;
}

export interface AuditPage {
  events: AuditEvent[];
  next_before_id: number | null;
}

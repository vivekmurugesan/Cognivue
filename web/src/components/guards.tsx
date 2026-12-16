import type { ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";
import { useAuth } from "../auth";

/** Requires a fully authenticated session; sends MFA-pending users to enrolment. */
export function RequireAuth({ children }: { children: ReactNode }) {
  const { session, loading } = useAuth();
  const location = useLocation();
  if (loading) return <p className="loading">Loading…</p>;
  if (!session) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  if (session.stage === "mfa_enroll") return <Navigate to="/mfa-setup" replace />;
  return <>{children}</>;
}

export function RequirePermission({ permission, children }: { permission: string; children: ReactNode }) {
  const { can } = useAuth();
  if (!can(permission)) {
    return (
      <section>
        <h1>Not available</h1>
        <p>Your role does not include access to this page. Ask your Organization Admin if you need it.</p>
      </section>
    );
  }
  return <>{children}</>;
}

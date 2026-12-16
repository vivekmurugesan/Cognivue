import { useState } from "react";
import type { FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { api, ApiError } from "../api";
import type { Session } from "../api";
import { useAuth } from "../auth";
import { AuthShell } from "../components/AuthShell";
import { Alert, Field } from "../components/ui";

export function Login() {
  const { session, setSession } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [mfaCode, setMfaCode] = useState("");
  const [needsMfa, setNeedsMfa] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  if (session) return <Navigate to={session.stage === "mfa_enroll" ? "/mfa-setup" : "/"} replace />;

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      const result = await api<Session>("/api/v1/auth/login", {
        method: "POST",
        body: { email, password, mfa_code: needsMfa ? mfaCode : undefined },
      });
      setSession(result);
      const from = (location.state as { from?: string } | null)?.from ?? "/";
      navigate(result.stage === "mfa_enroll" ? "/mfa-setup" : from, { replace: true });
    } catch (err) {
      if (err instanceof ApiError && err.message === "mfa_required") {
        setNeedsMfa(true);
      } else {
        setError(err instanceof Error ? err.message : "Sign-in failed");
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell title="Sign in">
      <form onSubmit={submit} noValidate>
        <Alert>{error}</Alert>
        {!needsMfa ? (
          <>
            <Field label="Work email" type="email" autoComplete="username" required value={email}
              onChange={(e) => setEmail(e.target.value)} />
            <Field label="Password" type="password" autoComplete="current-password" required value={password}
              onChange={(e) => setPassword(e.target.value)} />
          </>
        ) : (
          <Field label="Verification code" hint="Enter the 6-digit code from your authenticator app."
            inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]*" maxLength={8} required autoFocus
            value={mfaCode} onChange={(e) => setMfaCode(e.target.value)} />
        )}
        <button type="submit" className="btn btn-primary btn-block" disabled={busy}>
          {busy ? "Signing in…" : needsMfa ? "Verify" : "Sign in"}
        </button>
      </form>
      <p className="auth-links">
        <Link to="/forgot-password">Forgot your password?</Link>
      </p>
      <p className="muted small">
        Candidates: use the link in your assessment invitation email instead.
      </p>
    </AuthShell>
  );
}

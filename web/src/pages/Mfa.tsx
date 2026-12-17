import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import QRCode from "qrcode";
import { Navigate, useNavigate } from "react-router-dom";
import { api } from "../api";
import type { Session } from "../api";
import { useAuth } from "../auth";
import { AuthShell } from "../components/AuthShell";
import { Alert, Field } from "../components/ui";

/** TOTP enrolment. Required before first use for roles that need MFA. */
export function MfaEnrollment({ onDone }: { onDone?: () => void }) {
  const { setSession } = useAuth();
  const [secret, setSecret] = useState("");
  const [qr, setQr] = useState("");
  const [code, setCode] = useState("");
  const [error, setError] = useState("");

  async function start() {
    setError("");
    try {
      const setup = await api<{ secret: string; otpauth_uri: string }>("/api/v1/auth/mfa/setup", {
        method: "POST",
      });
      setSecret(setup.secret);
      setQr(await QRCode.toDataURL(setup.otpauth_uri, { margin: 1, width: 200 }));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start setup");
    }
  }

  async function activate(event: FormEvent) {
    event.preventDefault();
    setError("");
    try {
      setSession(await api<Session>("/api/v1/auth/mfa/activate", { method: "POST", body: { code } }));
      onDone?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Verification failed");
    }
  }

  if (!secret) {
    return (
      <div>
        <Alert>{error}</Alert>
        <p>Use an authenticator app (for example Microsoft Authenticator or Google Authenticator).</p>
        <button type="button" className="btn btn-primary" onClick={start}>Set up authenticator</button>
      </div>
    );
  }
  return (
    <form onSubmit={activate}>
      <Alert>{error}</Alert>
      <ol className="steps">
        <li>Scan this code with your authenticator app.</li>
      </ol>
      {qr && <img className="qr" src={qr} alt="QR code for authenticator setup" width={200} height={200} />}
      <p className="small">
        Can't scan? Enter this key manually: <code className="secret">{secret}</code>
      </p>
      <Field label="Enter the 6-digit code shown in the app" inputMode="numeric" autoComplete="one-time-code"
        maxLength={8} required value={code} onChange={(e) => setCode(e.target.value)} />
      <button type="submit" className="btn btn-primary">Verify and turn on</button>
    </form>
  );
}

export function MfaSetupPage() {
  const { session, loading } = useAuth();
  const navigate = useNavigate();
  useEffect(() => {
    if (session?.stage === "full") navigate("/", { replace: true });
  }, [session, navigate]);
  if (loading) return <p className="loading">Loading…</p>;
  if (!session) return <Navigate to="/login" replace />;
  return (
    <AuthShell title="Protect your account">
      <p>Your role requires two-step verification. Set it up to continue.</p>
      <MfaEnrollment onDone={() => navigate("/", { replace: true })} />
    </AuthShell>
  );
}

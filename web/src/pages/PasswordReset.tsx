import { useState } from "react";
import type { FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api";
import { AuthShell } from "../components/AuthShell";
import { Alert, Field } from "../components/ui";

export function ForgotPassword() {
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    try {
      await api("/api/v1/auth/password-reset/request", { method: "POST", body: { email } });
      setSent(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Request failed");
    }
  }

  return (
    <AuthShell title="Reset your password">
      {sent ? (
        <Alert kind="success">
          If an account exists for {email}, we have emailed a reset link. It expires in 30 minutes.
        </Alert>
      ) : (
        <form onSubmit={submit}>
          <Alert>{error}</Alert>
          <Field label="Work email" type="email" autoComplete="username" required value={email}
            onChange={(e) => setEmail(e.target.value)} />
          <button type="submit" className="btn btn-primary btn-block">Send reset link</button>
        </form>
      )}
      <p className="auth-links"><Link to="/login">Back to sign in</Link></p>
    </AuthShell>
  );
}

export function ResetPassword() {
  const [params] = useSearchParams();
  const token = params.get("token") ?? "";
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [done, setDone] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    if (password !== confirm) {
      setError("The passwords do not match.");
      return;
    }
    try {
      await api("/api/v1/auth/password-reset/confirm", {
        method: "POST",
        body: { token, new_password: password },
      });
      setDone(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reset failed");
    }
  }

  return (
    <AuthShell title="Choose a new password">
      {done ? (
        <>
          <Alert kind="success">Your password has been changed and other sessions were signed out.</Alert>
          <p className="auth-links"><Link to="/login">Sign in</Link></p>
        </>
      ) : (
        <form onSubmit={submit}>
          <Alert>{error}</Alert>
          <PasswordFields password={password} confirm={confirm} setPassword={setPassword} setConfirm={setConfirm} />
          <button type="submit" className="btn btn-primary btn-block">Change password</button>
        </form>
      )}
    </AuthShell>
  );
}

export function PasswordFields(props: {
  password: string;
  confirm: string;
  setPassword: (v: string) => void;
  setConfirm: (v: string) => void;
  label?: string;
}) {
  return (
    <>
      <Field label={props.label ?? "New password"} type="password" autoComplete="new-password" required
        minLength={12} hint="At least 12 characters. A passphrase works well." value={props.password}
        onChange={(e) => props.setPassword(e.target.value)} />
      <Field label="Repeat password" type="password" autoComplete="new-password" required value={props.confirm}
        onChange={(e) => props.setConfirm(e.target.value)} />
    </>
  );
}

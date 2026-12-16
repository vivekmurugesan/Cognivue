import { useState } from "react";
import type { FormEvent } from "react";
import { api, roleLabel } from "../api";
import { useAuth } from "../auth";
import { Alert, Badge, Field, PageHeader } from "../components/ui";
import { MfaEnrollment } from "./Mfa";
import { PasswordFields } from "./PasswordReset";

export function Account() {
  const { session, refresh } = useAuth();
  const [current, setCurrent] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  if (!session) return null;
  const user = session.user;

  async function changePassword(event: FormEvent) {
    event.preventDefault();
    setError("");
    setMessage("");
    if (password !== confirm) {
      setError("The passwords do not match.");
      return;
    }
    try {
      await api("/api/v1/auth/password/change", {
        method: "POST",
        body: { current_password: current, new_password: password },
      });
      setCurrent("");
      setPassword("");
      setConfirm("");
      setMessage("Password changed. Your other sessions were signed out.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not change password");
    }
  }

  return (
    <>
      <PageHeader title="My account" />
      <section className="card">
        <h2>Profile</h2>
        <dl className="details">
          <dt>Name</dt><dd>{user.full_name ?? "—"}</dd>
          <dt>Email</dt><dd>{user.email}</dd>
          <dt>Roles</dt><dd>{user.roles.map(roleLabel).join(", ")}</dd>
        </dl>
      </section>
      <section className="card">
        <h2>Two-step verification</h2>
        {user.mfa_enabled ? (
          <p><Badge tone="good">On</Badge> Sign-in requires a code from your authenticator app.</p>
        ) : (
          <MfaEnrollment onDone={() => void refresh()} />
        )}
      </section>
      <section className="card">
        <h2>Change password</h2>
        <form onSubmit={changePassword} className="narrow">
          <Alert>{error}</Alert>
          <Alert kind="success">{message}</Alert>
          <Field label="Current password" type="password" autoComplete="current-password" required value={current}
            onChange={(e) => setCurrent(e.target.value)} />
          <PasswordFields password={password} confirm={confirm} setPassword={setPassword} setConfirm={setConfirm} />
          <button type="submit" className="btn btn-primary">Change password</button>
        </form>
      </section>
    </>
  );
}

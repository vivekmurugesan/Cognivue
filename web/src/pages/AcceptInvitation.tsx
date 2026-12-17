import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, roleLabel } from "../api";
import { AuthShell } from "../components/AuthShell";
import { Alert, Field } from "../components/ui";
import { PasswordFields } from "./PasswordReset";

interface Preview {
  email: string;
  organization: string | null;
  roles: string[];
}

export function AcceptInvitation() {
  const [params] = useSearchParams();
  const token = params.get("token") ?? "";
  const [preview, setPreview] = useState<Preview | null>(null);
  const [loadError, setLoadError] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);

  useEffect(() => {
    api<Preview>(`/api/v1/invitations/${encodeURIComponent(token)}`)
      .then(setPreview)
      .catch((err: Error) => setLoadError(err.message));
  }, [token]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    if (password !== confirm) {
      setError("The passwords do not match.");
      return;
    }
    try {
      await api(`/api/v1/invitations/${encodeURIComponent(token)}/accept`, {
        method: "POST",
        body: { full_name: name, password },
      });
      setDone(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Activation failed");
    }
  }

  if (loadError) {
    return (
      <AuthShell title="Invitation unavailable">
        <Alert>{loadError}</Alert>
        <p>Ask your Organization Admin to send a new invitation.</p>
      </AuthShell>
    );
  }
  if (!preview) return <AuthShell title="Activate your account"><p className="loading">Loading…</p></AuthShell>;
  if (done) {
    return (
      <AuthShell title="Account activated">
        <Alert kind="success">Your account is ready. Sign in with {preview.email}.</Alert>
        <p className="auth-links"><Link to="/login">Sign in</Link></p>
      </AuthShell>
    );
  }

  return (
    <AuthShell title="Activate your account">
      <p>
        You have been invited to <strong>{preview.organization}</strong> as{" "}
        {preview.roles.map(roleLabel).join(", ")}.
      </p>
      <form onSubmit={submit}>
        <Alert>{error}</Alert>
        <Field label="Email" value={preview.email} readOnly />
        <Field label="Full name" autoComplete="name" required value={name} onChange={(e) => setName(e.target.value)} />
        <PasswordFields label="Password" password={password} confirm={confirm} setPassword={setPassword}
          setConfirm={setConfirm} />
        <button type="submit" className="btn btn-primary btn-block">Activate account</button>
      </form>
    </AuthShell>
  );
}

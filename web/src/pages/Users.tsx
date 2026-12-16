import { useState } from "react";
import type { FormEvent } from "react";
import { api, roleLabel, TENANT_ROLES } from "../api";
import type { Invitation, Role, User } from "../api";
import { useAuth } from "../auth";
import { Alert, Badge, Field, PageHeader, formatDate } from "../components/ui";
import { useResource } from "../useResource";

function RolePicker({ value, onChange, legend }: { value: Role[]; onChange: (r: Role[]) => void; legend: string }) {
  return (
    <fieldset className="roles">
      <legend>{legend}</legend>
      {TENANT_ROLES.map((role) => (
        <label key={role.value} className="checkbox">
          <input
            type="checkbox"
            checked={value.includes(role.value)}
            onChange={(e) =>
              onChange(e.target.checked ? [...value, role.value] : value.filter((r) => r !== role.value))
            }
          />
          <span>
            {role.label} <span className="muted small">— {role.description}</span>
          </span>
        </label>
      ))}
    </fieldset>
  );
}

export function Users() {
  const { session, can } = useAuth();
  const manage = can("users.manage");
  const directory = useResource<{ users: User[]; invitations: Invitation[] }>("/api/v1/org/users");
  const users = directory.data?.users ?? [];
  const invitations = directory.data?.invitations ?? [];
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [email, setEmail] = useState("");
  const [roles, setRoles] = useState<Role[]>(["recruiter"]);
  const [editing, setEditing] = useState<string | null>(null);
  const [editRoles, setEditRoles] = useState<Role[]>([]);

  async function run(action: () => Promise<unknown>, success: string) {
    setError("");
    setMessage("");
    try {
      await action();
      setMessage(success);
      directory.reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed");
    }
  }

  async function invite(event: FormEvent) {
    event.preventDefault();
    await run(async () => {
      await api("/api/v1/org/invitations", { method: "POST", body: { email, roles } });
      setEmail("");
    }, `Invitation sent to ${email}.`);
  }

  return (
    <>
      <PageHeader title="Users" subtitle="People in your organization and the roles that control their access." />
      <Alert>{error || directory.error}</Alert>
      <Alert kind="success">{message}</Alert>

      {manage && (
        <section className="card">
          <h2>Invite a user</h2>
          <form onSubmit={invite} className="narrow">
            <Field label="Work email" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
            <RolePicker legend="Roles" value={roles} onChange={setRoles} />
            <button type="submit" className="btn btn-primary" disabled={!roles.length}>Send invitation</button>
          </form>
        </section>
      )}

      <section className="card">
        <h2>Members ({users.length})</h2>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Name</th>
                <th scope="col">Roles</th>
                <th scope="col">Status</th>
                <th scope="col">Last sign-in</th>
                {manage && <th scope="col"><span className="sr-only">Actions</span></th>}
              </tr>
            </thead>
            <tbody>
              {users.map((user) => (
                <tr key={user.id}>
                  <td>
                    <div>{user.full_name ?? "—"}</div>
                    <div className="muted small">{user.email}</div>
                  </td>
                  <td>
                    {editing === user.id ? (
                      <RolePicker legend={`Roles for ${user.email}`} value={editRoles} onChange={setEditRoles} />
                    ) : (
                      user.roles.map(roleLabel).join(", ")
                    )}
                  </td>
                  <td>
                    <Badge tone={user.status === "active" ? "good" : "bad"}>{user.status}</Badge>
                    {user.mfa_enabled && <Badge>MFA</Badge>}
                  </td>
                  <td>{formatDate(user.last_login_at)}</td>
                  {manage && (
                    <td className="actions">
                      {editing === user.id ? (
                        <>
                          <button type="button" className="btn btn-small btn-primary" disabled={!editRoles.length}
                            onClick={() => run(async () => {
                              await api(`/api/v1/org/users/${user.id}`, { method: "PATCH", body: { roles: editRoles } });
                              setEditing(null);
                            }, "Roles updated.")}>
                            Save
                          </button>
                          <button type="button" className="btn btn-small btn-ghost" onClick={() => setEditing(null)}>
                            Cancel
                          </button>
                        </>
                      ) : user.id !== session?.user.id ? (
                        <>
                          <button type="button" className="btn btn-small btn-ghost"
                            onClick={() => { setEditing(user.id); setEditRoles(user.roles); }}>
                            Edit roles
                          </button>
                          {user.status === "active" ? (
                            <button type="button" className="btn btn-small btn-danger"
                              onClick={() => {
                                if (window.confirm(`Deactivate ${user.email}? They will be signed out immediately.`)) {
                                  void run(() => api(`/api/v1/org/users/${user.id}/deactivate`, { method: "POST" }),
                                    `${user.email} deactivated.`);
                                }
                              }}>
                              Deactivate
                            </button>
                          ) : (
                            <button type="button" className="btn btn-small btn-ghost"
                              onClick={() => run(() => api(`/api/v1/org/users/${user.id}/reactivate`, { method: "POST" }),
                                `${user.email} reactivated.`)}>
                              Reactivate
                            </button>
                          )}
                        </>
                      ) : (
                        <span className="muted small">You</span>
                      )}
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="card">
        <h2>Pending invitations ({invitations.length})</h2>
        {invitations.length === 0 ? (
          <p className="muted">No pending invitations.</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">Email</th>
                  <th scope="col">Roles</th>
                  <th scope="col">Expires</th>
                  {manage && <th scope="col"><span className="sr-only">Actions</span></th>}
                </tr>
              </thead>
              <tbody>
                {invitations.map((inv) => (
                  <tr key={inv.id}>
                    <td>{inv.email}</td>
                    <td>{inv.roles.map(roleLabel).join(", ")}</td>
                    <td>{formatDate(inv.expires_at)}</td>
                    {manage && (
                      <td className="actions">
                        <button type="button" className="btn btn-small btn-ghost"
                          onClick={() => run(() => api(`/api/v1/org/invitations/${inv.id}/resend`, { method: "POST" }),
                            `Invitation re-sent to ${inv.email}.`)}>
                          Resend
                        </button>
                        <button type="button" className="btn btn-small btn-danger"
                          onClick={() => run(() => api(`/api/v1/org/invitations/${inv.id}/revoke`, { method: "POST" }),
                            `Invitation for ${inv.email} revoked.`)}>
                          Revoke
                        </button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}

import { useState } from "react";
import type { FormEvent } from "react";
import { api } from "../api";
import type { TenantSummary } from "../api";
import { Alert, Badge, Field, PageHeader, formatDate } from "../components/ui";
import { useResource } from "../useResource";

const slugify = (value: string) =>
  value.toLowerCase().trim().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 63);

/** Super Admin tenant management (§6.1). Shows operational counts only, no tenant content. */
export function Tenants() {
  const resource = useResource<TenantSummary[]>("/api/v1/platform/tenants");
  const tenants = resource.data ?? [];
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [form, setForm] = useState({ name: "", slug: "", segment: "corporate", plan_code: "", admin_email: "" });
  const [slugTouched, setSlugTouched] = useState(false);

  async function run(action: () => Promise<unknown>, success: string) {
    setError("");
    setMessage("");
    try {
      await action();
      setMessage(success);
      resource.reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed");
    }
  }

  async function create(event: FormEvent) {
    event.preventDefault();
    await run(async () => {
      await api("/api/v1/platform/tenants", {
        method: "POST",
        body: { ...form, plan_code: form.plan_code || null },
      });
      setForm({ name: "", slug: "", segment: "corporate", plan_code: "", admin_email: "" });
      setSlugTouched(false);
    }, `Tenant created and an activation link was sent to ${form.admin_email}.`);
  }

  const active = tenants.filter((t) => t.status === "active").length;

  return (
    <>
      <PageHeader title="Tenants" subtitle="Customer organizations on the platform." />
      <div className="stats">
        <div className="stat"><span className="stat-value">{tenants.length}</span><span className="stat-label">Tenants</span></div>
        <div className="stat"><span className="stat-value">{active}</span><span className="stat-label">Active</span></div>
        <div className="stat"><span className="stat-value">{tenants.reduce((n, t) => n + t.active_users, 0)}</span><span className="stat-label">Active users</span></div>
      </div>
      <Alert>{error || resource.error}</Alert>
      <Alert kind="success">{message}</Alert>

      <section className="card">
        <h2>Create tenant</h2>
        <form onSubmit={create} className="grid-form">
          <Field label="Organization name" required value={form.name}
            onChange={(e) => setForm({ ...form, name: e.target.value, slug: slugTouched ? form.slug : slugify(e.target.value) })} />
          <Field label="Workspace slug" required pattern="[a-z0-9]([a-z0-9-]*[a-z0-9])?" hint="Lowercase letters, digits, hyphens"
            value={form.slug} onChange={(e) => { setSlugTouched(true); setForm({ ...form, slug: e.target.value }); }} />
          <div className="field">
            <label htmlFor="segment">Segment</label>
            <select id="segment" value={form.segment} onChange={(e) => setForm({ ...form, segment: e.target.value })}>
              <option value="corporate">Corporate employer</option>
              <option value="agency">Recruitment agency</option>
            </select>
          </div>
          <Field label="Plan code (optional)" value={form.plan_code} onChange={(e) => setForm({ ...form, plan_code: e.target.value })} />
          <Field label="First Organization Admin email" type="email" required value={form.admin_email}
            onChange={(e) => setForm({ ...form, admin_email: e.target.value })} />
          <div className="form-end"><button type="submit" className="btn btn-primary">Create tenant</button></div>
        </form>
      </section>

      <section className="card">
        <h2>All tenants</h2>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Organization</th>
                <th scope="col">Segment</th>
                <th scope="col">Status</th>
                <th scope="col">Active users</th>
                <th scope="col">Pending invites</th>
                <th scope="col">Created</th>
                <th scope="col"><span className="sr-only">Actions</span></th>
              </tr>
            </thead>
            <tbody>
              {tenants.map((t) => (
                <tr key={t.id}>
                  <td><div>{t.name}</div><div className="muted small">{t.slug}</div></td>
                  <td>{t.segment}</td>
                  <td><Badge tone={t.status === "active" ? "good" : "bad"}>{t.status}</Badge></td>
                  <td>{t.active_users}</td>
                  <td>{t.pending_invitations}</td>
                  <td>{formatDate(t.created_at)}</td>
                  <td className="actions">
                    {t.status === "active" ? (
                      <button type="button" className="btn btn-small btn-danger"
                        onClick={() => {
                          if (window.confirm(`Suspend ${t.name}? All of its users are signed out immediately.`)) {
                            void run(() => api(`/api/v1/platform/tenants/${t.id}/suspend`, { method: "POST" }), `${t.name} suspended.`);
                          }
                        }}>
                        Suspend
                      </button>
                    ) : (
                      <button type="button" className="btn btn-small btn-ghost"
                        onClick={() => run(() => api(`/api/v1/platform/tenants/${t.id}/reactivate`, { method: "POST" }), `${t.name} reactivated.`)}>
                        Reactivate
                      </button>
                    )}
                    <button type="button" className="btn btn-small btn-ghost"
                      onClick={() => {
                        const email = window.prompt(`Invite another Organization Admin to ${t.name}:`);
                        if (email) {
                          void run(() => api(`/api/v1/platform/tenants/${t.id}/admin-invitations`, { method: "POST", body: { email } }),
                            `Invitation sent to ${email}.`);
                        }
                      }}>
                      Invite admin
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}

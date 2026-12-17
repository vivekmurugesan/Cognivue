import { useState } from "react";
import type { FormEvent } from "react";
import { api } from "../api";
import type { OrgSettings, Tenant } from "../api";
import { useAuth } from "../auth";
import { Alert, Field, PageHeader } from "../components/ui";

const PROVIDERS = [
  { value: "openai", label: "OpenAI" },
  { value: "anthropic", label: "Anthropic Claude" },
];

export function Settings() {
  const { session, refresh } = useAuth();
  const tenant = session?.tenant;
  const [name, setName] = useState(tenant?.name ?? "");
  const [settings, setSettings] = useState<OrgSettings>(
    tenant?.settings ?? {
      branding: { primary_color: null, logo_url: null },
      retention: { candidate_data_days: 365 },
      ai: { permitted_providers: ["openai"] },
    },
  );
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  if (!tenant) return null;

  async function save(event: FormEvent) {
    event.preventDefault();
    setError("");
    setMessage("");
    try {
      await api<Tenant>("/api/v1/org", { method: "PATCH", body: { name, settings } });
      await refresh();
      setMessage("Settings saved.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save settings");
    }
  }

  const set = <K extends keyof OrgSettings>(key: K, value: OrgSettings[K]) =>
    setSettings((s) => ({ ...s, [key]: value }));

  return (
    <>
      <PageHeader title="Organization settings" subtitle={`Workspace: ${tenant.slug}`} />
      <form onSubmit={save} className="card narrow">
        <Alert>{error}</Alert>
        <Alert kind="success">{message}</Alert>
        <h2>Profile</h2>
        <Field label="Organization name" required minLength={2} value={name} onChange={(e) => setName(e.target.value)} />

        <h2>Branding</h2>
        <Field label="Primary colour" hint="Hex colour, e.g. #1f4e79" value={settings.branding.primary_color ?? ""}
          onChange={(e) => set("branding", { ...settings.branding, primary_color: e.target.value || null })} />
        <Field label="Logo URL" type="url" hint="Must start with https://" value={settings.branding.logo_url ?? ""}
          onChange={(e) => set("branding", { ...settings.branding, logo_url: e.target.value || null })} />

        <h2>Data retention</h2>
        <Field label="Keep candidate data for (days)" type="number" min={30} max={3650}
          hint="Applied to candidate records and transcripts once assessments are live. Changes are audited."
          value={settings.retention.candidate_data_days}
          onChange={(e) => set("retention", { candidate_data_days: Number(e.target.value) })} />

        <h2>Permitted AI providers</h2>
        <fieldset className="roles">
          <legend className="sr-only">Permitted AI providers</legend>
          {PROVIDERS.map((p) => (
            <label key={p.value} className="checkbox">
              <input type="checkbox" checked={settings.ai.permitted_providers.includes(p.value)}
                onChange={(e) =>
                  set("ai", {
                    permitted_providers: e.target.checked
                      ? [...settings.ai.permitted_providers, p.value]
                      : settings.ai.permitted_providers.filter((x) => x !== p.value),
                  })
                } />
              <span>{p.label}</span>
            </label>
          ))}
        </fieldset>
        <button type="submit" className="btn btn-primary">Save settings</button>
      </form>
    </>
  );
}

import { useState } from "react";
import { api } from "../api";
import type { AuditEvent, AuditPage } from "../api";
import { useResource } from "../useResource";
import { Alert, Badge, formatDate } from "./ui";

/** Paged view of an audit chain. `endpoint` is the org or platform audit API. */
export function AuditTable({ endpoint, filterable = false }: { endpoint: string; filterable?: boolean }) {
  const [filter, setFilter] = useState("");
  const [applied, setApplied] = useState("");
  const params = new URLSearchParams({ limit: "50" });
  if (applied) params.set("action", applied);
  const first = useResource<AuditPage>(`${endpoint}?${params}`);
  // Older pages loaded with "Load older events", keyed by the first page they extend.
  const [older, setOlder] = useState<{ key: AuditPage | null; events: AuditEvent[]; next: number | null }>({
    key: null,
    events: [],
    next: null,
  });
  const [error, setError] = useState("");

  const extra = older.key === first.data ? older : { key: first.data, events: [], next: first.data?.next_before_id ?? null };
  const events = [...(first.data?.events ?? []), ...extra.events];

  async function loadOlder() {
    if (!extra.next) return;
    const more = new URLSearchParams(params);
    more.set("before_id", String(extra.next));
    try {
      const page = await api<AuditPage>(`${endpoint}?${more}`);
      setOlder({ key: first.data, events: [...extra.events, ...page.events], next: page.next_before_id });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load audit events");
    }
  }

  return (
    <section className="card">
      <Alert>{error || first.error}</Alert>
      {filterable && (
        <form className="inline-form" onSubmit={(e) => { e.preventDefault(); setApplied(filter.trim()); }}>
          <label htmlFor="audit-filter">Action starts with</label>
          <input id="audit-filter" placeholder="e.g. auth. or user." value={filter} onChange={(e) => setFilter(e.target.value)} />
          <button type="submit" className="btn btn-small">Filter</button>
        </form>
      )}
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">#</th>
              <th scope="col">Time</th>
              <th scope="col">Action</th>
              <th scope="col">Outcome</th>
              <th scope="col">Actor</th>
              <th scope="col">Target</th>
              <th scope="col">Details</th>
            </tr>
          </thead>
          <tbody>
            {events.map((e) => (
              <tr key={e.id}>
                <td className="muted">{e.seq}</td>
                <td>{formatDate(e.occurred_at)}</td>
                <td><code>{e.action}</code></td>
                <td><Badge tone={e.outcome === "success" ? "good" : "bad"}>{e.outcome}</Badge></td>
                <td className="small">{e.actor_type}{e.actor_id ? ` ${e.actor_id.slice(0, 8)}` : ""}{e.ip ? ` · ${e.ip}` : ""}</td>
                <td className="small">{e.target_type ? `${e.target_type} ${e.target_id?.slice(0, 8) ?? ""}` : "—"}</td>
                <td className="small details-cell">
                  {Object.keys(e.details).length ? <code>{JSON.stringify(e.details)}</code> : "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {first.data && events.length === 0 && <p className="muted">No events.</p>}
      {extra.next && (
        <button type="button" className="btn btn-ghost" onClick={loadOlder}>Load older events</button>
      )}
    </section>
  );
}

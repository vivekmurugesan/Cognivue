import { AuditTable } from "../components/AuditTable";
import { PageHeader } from "../components/ui";

export function Audit() {
  return (
    <>
      <PageHeader
        title="Audit log"
        subtitle="Append-only and hash-chained. Viewing this log is itself recorded."
      />
      <AuditTable endpoint="/api/v1/org/audit" filterable />
    </>
  );
}

export function PlatformAudit() {
  return (
    <>
      <PageHeader title="Platform audit" subtitle="Tenant lifecycle and platform sign-in events." />
      <AuditTable endpoint="/api/v1/platform/audit" />
    </>
  );
}

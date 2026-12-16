import { Link } from "react-router-dom";
import { roleLabel } from "../api";
import { useAuth } from "../auth";
import { PageHeader } from "../components/ui";

/** Organization home. Assessment, candidate and credit widgets arrive in later phases. */
export function Dashboard() {
  const { session, can } = useAuth();
  if (!session?.tenant) return null;
  return (
    <>
      <PageHeader
        title={`Welcome, ${session.user.full_name ?? session.user.email}`}
        subtitle={`${session.tenant.name} · ${session.user.roles.map(roleLabel).join(", ")}`}
      />
      <div className="tiles">
        {can("users.read") && (
          <Link to="/users" className="tile">
            <h2>Users</h2>
            <p>Invite colleagues and manage their roles.</p>
          </Link>
        )}
        {can("org.profile.manage") && (
          <Link to="/settings" className="tile">
            <h2>Organization settings</h2>
            <p>Branding, data retention and permitted AI providers.</p>
          </Link>
        )}
        {can("audit.read") && (
          <Link to="/audit" className="tile">
            <h2>Audit log</h2>
            <p>Tamper-evident record of sign-ins and access changes.</p>
          </Link>
        )}
        <div className="tile tile-muted">
          <h2>Assessments</h2>
          <p>Assessment templates, candidate invitations and reports arrive in the next release phases.</p>
        </div>
      </div>
    </>
  );
}

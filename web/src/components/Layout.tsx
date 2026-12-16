import type { CSSProperties } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { roleLabel } from "../api";
import { useAuth } from "../auth";

interface NavItem {
  to: string;
  label: string;
  permission?: string;
}

const ORG_NAV: NavItem[] = [
  { to: "/", label: "Dashboard" },
  { to: "/users", label: "Users", permission: "users.read" },
  { to: "/settings", label: "Organization settings", permission: "org.profile.manage" },
  { to: "/audit", label: "Audit log", permission: "audit.read" },
];

const PLATFORM_NAV: NavItem[] = [
  { to: "/", label: "Tenants", permission: "platform.tenants.read" },
  { to: "/platform/audit", label: "Platform audit", permission: "platform.audit.read" },
];

export function Layout() {
  const { session, can, logout } = useAuth();
  const navigate = useNavigate();
  if (!session) return null;
  const nav = (session.tenant ? ORG_NAV : PLATFORM_NAV).filter(
    (item) => !item.permission || can(item.permission),
  );
  const accent = session.tenant?.settings?.branding?.primary_color ?? undefined;

  return (
    <div className="app" style={accent ? ({ "--accent": accent } as CSSProperties) : undefined}>
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <aside className="sidebar">
        <div className="brand">
          <img src="/favicon.svg" alt="" width={28} height={28} />
          <span>Cognivue</span>
        </div>
        <p className="org-name">{session.tenant ? session.tenant.name : "Platform administration"}</p>
        <nav aria-label="Main">
          <ul>
            {nav.map((item) => (
              <li key={item.to}>
                <NavLink to={item.to} end>
                  {item.label}
                </NavLink>
              </li>
            ))}
            <li>
              <NavLink to="/account">My account</NavLink>
            </li>
          </ul>
        </nav>
        <div className="sidebar-footer">
          <p className="user-name">{session.user.full_name ?? session.user.email}</p>
          <p className="muted small">{session.user.roles.map(roleLabel).join(", ")}</p>
          <button
            type="button"
            className="btn btn-ghost"
            onClick={async () => {
              await logout();
              navigate("/login");
            }}
          >
            Sign out
          </button>
        </div>
      </aside>
      <main id="main" className="content" tabIndex={-1}>
        <Outlet />
      </main>
    </div>
  );
}

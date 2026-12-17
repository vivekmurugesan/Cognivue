import type { ReactNode } from "react";

/** Centered card used by sign-in, invitation and password pages. */
export function AuthShell({ title, children }: { title: string; children: ReactNode }) {
  return (
    <main className="auth-shell">
      <div className="auth-card">
        <div className="brand brand-lg">
          <img src="/favicon.svg" alt="" width={32} height={32} />
          <span>Cognivue</span>
        </div>
        <h1>{title}</h1>
        {children}
      </div>
    </main>
  );
}

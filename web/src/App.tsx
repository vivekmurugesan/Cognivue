import { BrowserRouter, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "./auth";
import { Layout } from "./components/Layout";
import { RequireAuth, RequirePermission } from "./components/guards";
import { AcceptInvitation } from "./pages/AcceptInvitation";
import { Account } from "./pages/Account";
import { Audit, PlatformAudit } from "./pages/Audit";
import { Dashboard } from "./pages/Dashboard";
import { Login } from "./pages/Login";
import { MfaSetupPage } from "./pages/Mfa";
import { ForgotPassword, ResetPassword } from "./pages/PasswordReset";
import { Settings } from "./pages/Settings";
import { Tenants } from "./pages/Tenants";
import { Users } from "./pages/Users";

function Home() {
  const { session } = useAuth();
  if (session?.tenant) return <Dashboard />;
  return (
    <RequirePermission permission="platform.tenants.read">
      <Tenants />
    </RequirePermission>
  );
}

function NotFound() {
  return (
    <section>
      <h1>Page not found</h1>
      <p>The page you asked for does not exist.</p>
    </section>
  );
}

export function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route path="/forgot-password" element={<ForgotPassword />} />
          <Route path="/reset-password" element={<ResetPassword />} />
          <Route path="/accept-invitation" element={<AcceptInvitation />} />
          <Route path="/mfa-setup" element={<MfaSetupPage />} />
          <Route element={<RequireAuth><Layout /></RequireAuth>}>
            <Route index element={<Home />} />
            <Route path="users" element={<RequirePermission permission="users.read"><Users /></RequirePermission>} />
            <Route path="settings" element={<RequirePermission permission="org.profile.manage"><Settings /></RequirePermission>} />
            <Route path="audit" element={<RequirePermission permission="audit.read"><Audit /></RequirePermission>} />
            <Route path="platform/audit" element={<RequirePermission permission="platform.audit.read"><PlatformAudit /></RequirePermission>} />
            <Route path="account" element={<Account />} />
            <Route path="*" element={<NotFound />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}

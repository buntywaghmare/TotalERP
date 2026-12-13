import React, { useEffect, useState } from "react";
import {
  apiLogin,
  apiLogout,
  apiMe,
  apiRefresh,
  apiRlsContext,
  getCookie,
  type RlsContextResponse,
  type UserContext,
} from "./api";

type NavKey = "dashboard" | "accounting" | "inventory" | "sales" | "purchasing" | "admin";

const MODULE_PLACEHOLDERS: Record<Exclude<NavKey, "dashboard">, { title: string; summary: string }> =
  {
    accounting: {
      title: "General Ledger & Accounting",
      summary: "Planned double-entry accounting module (not yet implemented in Milestone 1).",
    },
    inventory: {
      title: "Inventory & Warehousing",
      summary: "Planned inventory ledger module (not yet implemented in Milestone 1).",
    },
    sales: {
      title: "Sales & Order-to-Cash",
      summary: "Planned quotes, orders, and invoicing module (not yet implemented in Milestone 1).",
    },
    purchasing: {
      title: "Purchasing & Procure-to-Pay",
      summary: "Planned suppliers and PO workflow module (not yet implemented in Milestone 1).",
    },
    admin: {
      title: "Tenant & Role Administration",
      summary:
        "Tenant isolation, RBAC, and invitation security foundation is implemented in PostgreSQL 18.7; UI workflows are scheduled in upcoming milestones.",
    },
  };

export function App(): React.ReactElement {
  const [booting, setBooting] = useState(true);
  const [accessToken, setAccessToken] = useState<string | null>(null);
  const [csrfToken, setCsrfToken] = useState<string>("");
  const [user, setUser] = useState<UserContext | null>(null);
  const [rls, setRls] = useState<RlsContextResponse | null>(null);
  const [activeNav, setActiveNav] = useState<NavKey>("dashboard");
  const [sidebarOpen, setSidebarOpen] = useState(false);

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function restore() {
      try {
        const cookieCsrf = getCookie("csrf_token");
        if (!cookieCsrf) return;
        const freshAccess = await apiRefresh(cookieCsrf);
        if (!freshAccess || !active) return;
        const [me, rlsCtx] = await Promise.all([apiMe(freshAccess), apiRlsContext(freshAccess)]);
        if (!active) return;
        setAccessToken(freshAccess);
        setCsrfToken(cookieCsrf);
        setUser(me);
        setRls(rlsCtx);
      } catch {
        // No valid existing session.
      } finally {
        if (active) setBooting(false);
      }
    }
    void restore();
    return () => {
      active = false;
    };
  }, []);

  async function handleLogin(ev: React.FormEvent) {
    ev.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const loginRes = await apiLogin(email.trim(), password);
      const rlsCtx = await apiRlsContext(loginRes.access_token);
      setAccessToken(loginRes.access_token);
      setCsrfToken(loginRes.csrf_token || getCookie("csrf_token"));
      setUser(loginRes.user);
      setRls(rlsCtx);
      setPassword("");
      setActiveNav("dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleLogout() {
    try {
      await apiLogout(csrfToken || getCookie("csrf_token"));
    } finally {
      setAccessToken(null);
      setCsrfToken("");
      setUser(null);
      setRls(null);
      setSidebarOpen(false);
    }
  }

  if (booting) {
    return (
      <div className="login-shell">
        <div className="login-card">
          <div className="brand-mark">
            <span className="brand-dot" /> Global ERP SaaS
          </div>
          <p className="subtitle">Checking authenticated session…</p>
        </div>
      </div>
    );
  }

  if (!user || !accessToken) {
    return (
      <div className="login-shell">
        <div className="login-card">
          <div className="brand-mark">
            <span className="brand-dot" /> Global ERP SaaS
          </div>
          <p className="subtitle">
            Sign in with your provisioned tenant account (Argon2id + EdDSA JWT + PostgreSQL 18 RLS).
          </p>
          {error ? <div className="alert-error">{error}</div> : null}
          <form onSubmit={handleLogin}>
            <div className="field">
              <label htmlFor="email">Work Email</label>
              <input
                id="email"
                type="email"
                required
                autoComplete="username"
                placeholder="admin@acme-erp.local"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </div>
            <div className="field">
              <label htmlFor="password">Password</label>
              <input
                id="password"
                type="password"
                required
                autoComplete="current-password"
                placeholder="••••••••••••"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </div>
            <button type="submit" className="btn btn-primary" disabled={submitting}>
              {submitting ? "Signing in…" : "Sign In"}
            </button>
          </form>
        </div>
      </div>
    );
  }

  const navItems: Array<{ key: NavKey; label: string; tag?: string }> = [
    { key: "dashboard", label: "Dashboard" },
    { key: "accounting", label: "Accounting", tag: "Soon" },
    { key: "inventory", label: "Inventory", tag: "Soon" },
    { key: "sales", label: "Sales", tag: "Soon" },
    { key: "purchasing", label: "Purchasing", tag: "Soon" },
    { key: "admin", label: "Security & Admin", tag: "RLS" },
  ];

  return (
    <div className="app-shell">
      <aside className={`sidebar${sidebarOpen ? " open" : ""}`}>
        <div className="brand-mark">
          <span className="brand-dot" /> Global ERP SaaS
        </div>
        <div className="nav-section">Workspace</div>
        {navItems.map((item) => (
          <button
            key={item.key}
            type="button"
            className={`nav-item${activeNav === item.key ? " active" : ""}`}
            onClick={() => {
              setActiveNav(item.key);
              setSidebarOpen(false);
            }}
          >
            <span>{item.label}</span>
            {item.tag ? <span className="nav-tag">{item.tag}</span> : null}
          </button>
        ))}
      </aside>

      <div className="main-column">
        <header className="topbar">
          <div className="topbar-left">
            <button
              type="button"
              className="btn btn-secondary mobile-toggle"
              onClick={() => setSidebarOpen((v) => !v)}
            >
              Menu
            </button>
            <strong>{activeNav === "dashboard" ? "Global ERP SaaS Dashboard" : MODULE_PLACEHOLDERS[activeNav].title}</strong>
          </div>
          <div className="topbar-right">
            <div className="user-pill">
              <strong>{user.full_name}</strong>
              <span>
                {user.email} · {user.tenant_name}
              </span>
            </div>
            <button type="button" className="btn btn-secondary" onClick={() => void handleLogout()}>
              Sign Out
            </button>
          </div>
        </header>

        <main className="content">
          {activeNav === "dashboard" ? (
            <>
              <div className="grid-cards">
                <div className="card">
                  <div className="card-label">Active Tenant</div>
                  <div className="card-value">{user.tenant_name}</div>
                </div>
                <div className="card">
                  <div className="card-label">Active Organization</div>
                  <div className="card-value">{user.org_name ?? "Tenant-Wide"}</div>
                </div>
                <div className="card">
                  <div className="card-label">Assigned Roles</div>
                  <div className="card-value">{user.roles.join(", ") || "None"}</div>
                </div>
                <div className="card">
                  <div className="card-label">Session Security</div>
                  <div className="card-value">
                    <span className="badge-ok">RLS Active · v{user.auth_version}</span>
                  </div>
                </div>
              </div>

              <div className="card" style={{ marginBottom: 24 }}>
                <h2 className="section-title">Live PostgreSQL 18.7 RLS-Scoped Organizations</h2>
                <p style={{ marginTop: 0, color: "var(--muted)", fontSize: "0.88rem" }}>
                  Queried as low-privilege <code>erp_app</code> under transaction-local{" "}
                  <code>app.tenant_id = {rls?.app_tenant_id ?? "unset"}</code>.
                </p>
                <table>
                  <thead>
                    <tr>
                      <th>Code</th>
                      <th>Organization Name</th>
                      <th>Scope</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(rls?.organizations ?? []).map((org) => (
                      <tr key={org.id}>
                        <td>
                          <code>{org.code}</code>
                        </td>
                        <td>{org.name}</td>
                        <td>{org.is_root ? "Root" : "Subsidiary"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <h2 className="section-title">ERP Modules Roadmap</h2>
              <div className="grid-cards">
                {(Object.keys(MODULE_PLACEHOLDERS) as Array<Exclude<NavKey, "dashboard">>).map(
                  (key) => (
                    <div className="card" key={key}>
                      <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                        <strong>{MODULE_PLACEHOLDERS[key].title}</strong>
                        <span className="badge-pending">Placeholder</span>
                      </div>
                      <p style={{ marginBottom: 0, color: "var(--muted)", fontSize: "0.88rem" }}>
                        {MODULE_PLACEHOLDERS[key].summary}
                      </p>
                    </div>
                  ),
                )}
              </div>
            </>
          ) : (
            <div className="card">
              <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                <h2 className="section-title" style={{ marginBottom: 0 }}>
                  {MODULE_PLACEHOLDERS[activeNav].title}
                </h2>
                <span className="badge-pending">Placeholder</span>
              </div>
              <p style={{ color: "var(--muted)" }}>{MODULE_PLACEHOLDERS[activeNav].summary}</p>
            </div>
          )}
        </main>
      </div>
    </div>
  );
}

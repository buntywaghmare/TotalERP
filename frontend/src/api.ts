export interface UserContext {
  user_id: string;
  email: string;
  full_name: string;
  tenant_id: string;
  tenant_slug: string;
  tenant_name: string;
  org_id: string | null;
  org_code: string | null;
  org_name: string | null;
  session_id: string;
  auth_version: number;
  roles: string[];
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  csrf_token: string;
  user: UserContext;
}

export interface RlsContextResponse {
  app_tenant_id: string | null;
  app_user_id: string | null;
  organizations: Array<{
    id: string;
    code: string;
    name: string;
    is_root: boolean;
  }>;
}

export function getCookie(name: string): string {
  const prefix = `${name}=`;
  const parts = document.cookie.split(";");
  for (const part of parts) {
    const trimmed = part.trim();
    if (trimmed.startsWith(prefix)) {
      return decodeURIComponent(trimmed.slice(prefix.length));
    }
  }
  return "";
}

export async function apiLogin(email: string, password: string): Promise<LoginResponse> {
  const res = await fetch("/api/v1/auth/login", {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  if (!res.ok) {
    const err = (await res.json().catch(() => ({}))) as { detail?: string };
    throw new Error(err.detail ?? "Sign-in failed.");
  }
  return (await res.json()) as LoginResponse;
}

export async function apiRefresh(csrfToken: string): Promise<string | null> {
  if (!csrfToken) return null;
  const res = await fetch("/api/v1/auth/refresh", {
    method: "POST",
    credentials: "include",
    headers: { "X-CSRF-Token": csrfToken },
  });
  if (!res.ok) return null;
  const data = (await res.json()) as { access_token: string };
  return data.access_token;
}

export async function apiMe(accessToken: string): Promise<UserContext> {
  const res = await fetch("/api/v1/auth/me", {
    method: "GET",
    credentials: "include",
    headers: { Authorization: `Bearer ${accessToken}` },
  });
  if (!res.ok) throw new Error("Session expired or unauthorized.");
  return (await res.json()) as UserContext;
}

export async function apiRlsContext(accessToken: string): Promise<RlsContextResponse> {
  const res = await fetch("/api/v1/auth/rls-context", {
    method: "GET",
    credentials: "include",
    headers: { Authorization: `Bearer ${accessToken}` },
  });
  if (!res.ok) throw new Error("Unable to load RLS context.");
  return (await res.json()) as RlsContextResponse;
}

export async function apiLogout(csrfToken: string): Promise<void> {
  await fetch("/api/v1/auth/logout", {
    method: "POST",
    credentials: "include",
    headers: { "X-CSRF-Token": csrfToken },
  });
}

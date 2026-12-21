"use client";
export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}
export async function api<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const headers: Record<string, string> = {};
  if (method !== "GET") {
    const session = await fetch("/api/auth/session", { cache: "no-store" });
    if (session.status === 401) { window.location.assign("/signin?error=expired"); throw new ApiError(401, "Your session has expired"); }
    if (!session.ok) throw new ApiError(session.status, "Could not verify your session. Please retry.");
    headers["X-CSRF-Token"] = (await session.json()).csrfToken;
    headers["Content-Type"] = "application/json";
  }
  const response = await fetch(path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body), cache: "no-store" });
  if (response.status === 401) window.location.assign("/signin?error=expired");
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new ApiError(response.status, typeof data.detail === "string" ? data.detail : "Check the form fields and try again.");
  }
  return response.json();
}
export type WorkspaceInfo = { id: string; name: string; description: string; role: string | null; canEnter: boolean; canManage: boolean; canViewAudit: boolean; createdAt: string };
export type Permissions = { platformAdmin: boolean; canCreateWorkspace: boolean; workspaceRoles: string[] };
export const roles = ["Workspace admin", "Agent developer", "Approver", "Viewer"];

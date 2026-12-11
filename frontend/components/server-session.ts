import "server-only";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
export async function requireSession() {
  let response: Response;
  try {
    response = await fetch(`${process.env.BACKEND_URL || "http://127.0.0.1:8000"}/api/auth/session`, {
      headers: { cookie: (await cookies()).toString() }, cache: "no-store",
    });
  } catch { redirect("/signin?error=unavailable"); }
  if (response.status === 401) redirect("/signin?error=expired");
  if (!response.ok) redirect("/signin?error=unavailable");
  return response.json() as Promise<{ user: { id: string; name: string; email: string | null; onboarded: boolean }; csrfToken: string; expiresAt: string }>;
}

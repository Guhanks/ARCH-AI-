import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { Token, User } from "./types";

interface Session {
  token: string | null;
  user: User | null;
  enter: (t: Token) => void;
  leave: () => void;
}

export const useSession = create<Session>()(
  persist(
    (set) => ({
      token: null,
      user: null,
      enter: (t) => set({ token: t.access_token, user: t.user }),
      leave: () => set({ token: null, user: null }),
    }),
    { name: "aiea-session" },
  ),
);

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly details: unknown,
  ) {
    super(message);
  }
}

async function send(method: string, path: string, body?: unknown): Promise<Response> {
  const token = useSession.getState().token;
  const headers: Record<string, string> = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  const form = body instanceof FormData;
  if (body !== undefined && !form) headers["Content-Type"] = "application/json";
  let r: Response;
  try {
    r = await fetch(`/api/v1${path}`, { method, headers, body: form ? body : body === undefined ? undefined : JSON.stringify(body) });
  } catch {
    throw new ApiError(0, "OFFLINE", "The server cannot be reached. Check your connection and try again.", null);
  }
  if (r.ok) return r;
  const answer = await r.json().catch(() => null);
  if (r.status === 401 && token) useSession.getState().leave();
  const e = answer?.error;
  throw new ApiError(r.status, e?.code ?? "ERROR", e?.message ?? "The server did not answer as expected. Try again.", e?.details ?? null);
}

const json = async <T>(method: string, path: string, body?: unknown) => (await send(method, path, body)).json() as Promise<T>;

export const api = {
  get: <T>(path: string) => json<T>("GET", path),
  post: <T>(path: string, body: unknown = {}) => json<T>("POST", path, body),
  put: <T>(path: string, body: unknown) => json<T>("PUT", path, body),
  patch: <T>(path: string, body: unknown) => json<T>("PATCH", path, body),
  delete: <T>(path: string) => json<T>("DELETE", path),
  blob: async (path: string) => (await send("GET", path)).blob(),
  download: async (path: string, fallback: string) => {
    const r = await send("GET", path);
    const name = /filename="([^"]+)"/.exec(r.headers.get("content-disposition") ?? "")?.[1] ?? fallback;
    save(await r.blob(), name);
  },
};

export function save(blob: Blob, name: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 10_000);
}

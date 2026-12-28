"use client";
import { useEffect, useState, useCallback } from "react";
export type Row = Record<string, any>;
export type PageProps = {
  user: Row;
  page: string;
  params: Row;
  go: (page: string, params?: Row) => void;
  notify: (text: string, kind?: "success" | "error" | "info") => void;
  refresh: () => void;
};
const sessionKey = "rc.account";
export function token() {
  return typeof window === "undefined"
    ? null
    : sessionStorage.getItem(sessionKey);
}
export function setToken(v?: string) {
  if (v) sessionStorage.setItem(sessionKey, v);
  else sessionStorage.removeItem(sessionKey);
}
type Runtime = {
  apiPort: number;
  demo: boolean;
  showcase?: boolean;
  publicDemo?: boolean;
};
let config: Promise<Runtime> | undefined;
export async function runtime(): Promise<Runtime> {
  if (process.env.NEXT_PUBLIC_FICTIONAL_DEMO === "true")
    return { apiPort: 0, demo: true, showcase: true, publicDemo: true };
  if (process.env.NODE_ENV === "development")
    return { apiPort: 8000, demo: false };
  return (config ??= fetch("/runtime-config.json", { cache: "no-store" })
    .then(async (r) => {
      if (!r.ok)
        throw new Error("The local launcher settings are unavailable.");
      const { apiPort, demo, sameOrigin, showcase, publicDemo } =
        await r.json();
      if (sameOrigin === true || showcase === true)
        return {
          apiPort: 0,
          demo: demo === true,
          showcase: showcase === true,
          publicDemo: publicDemo === true,
        };
      if (!Number.isInteger(apiPort) || apiPort < 1 || apiPort > 65535)
        throw new Error("Invalid API settings");
      return { apiPort, demo: demo === true };
    })
    .catch((e) => {
      config = undefined;
      throw e;
    }));
}
async function apiRoot() {
  const { apiPort } = await runtime();
  return apiPort ? "http://127.0.0.1:" + apiPort : "";
}
export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
  }
}
async function request(path: string, method: string, body?: any) {
  if ((await runtime()).showcase) {
    const { sampleRequest } = await import("./sample");
    return sampleRequest(path, method, body);
  }
  const current = token(),
    headers: Record<string, string> = {};
  if (current) headers.Authorization = "Bearer " + current;
  const form = body instanceof FormData;
  if (body !== undefined && !form) headers["Content-Type"] = "application/json";
  let res: Response;
  const ctrl = new AbortController(),
    timer = setTimeout(() => ctrl.abort(), method === "GET" ? 45000 : 180000);
  try {
    res = await fetch((await apiRoot()) + path, {
      method,
      headers,
      body: form ? body : JSON.stringify(body),
      cache: "no-store",
      signal: ctrl.signal,
      redirect: "error",
    });
  } catch {
    throw new ApiError(
      ctrl.signal.aborted
        ? "This request took too long. Refresh to check the latest saved state."
        : "Cannot reach Recruitment Copilot. Check the launcher window and try again.",
      0,
    );
  } finally {
    clearTimeout(timer);
  }
  if (!res.ok) {
    const detail = (await res.json().catch(() => ({}))).detail;
    if (
      res.status === 401 &&
      current &&
      token() === current &&
      !path.startsWith("/api/auth/login")
    ) {
      setToken();
      window.dispatchEvent(new Event("rc:expired"));
    }
    const message = Array.isArray(detail)
      ? detail
          .map((x) =>
            [x.loc?.slice(-1)?.[0]?.replace?.(/_/g, " "), x.msg]
              .filter(Boolean)
              .join(" — "),
          )
          .join(". ")
      : typeof detail === "string"
        ? detail
        : detail?.message;
    throw new ApiError(
      message || "Could not complete this request (" + res.status + ").",
      res.status,
    );
  }
  return res;
}
export async function api<T = any>(
  path: string,
  method = "GET",
  body?: any,
): Promise<T> {
  const r = await request(path, method, body);
  return r.status === 204 ? (undefined as T) : r.json();
}
export async function blob(path: string): Promise<Blob> {
  return (await request(path, "GET")).blob();
}
export async function download(path: string, filename: string) {
  const url = URL.createObjectURL(await blob(path));
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}
export function useApi<T = any>(path: string | null) {
  const [result, setResult] = useState<{
    path: string | null;
    data?: T;
    error?: string;
  }>({
    path: null,
  });
  const [seq, bump] = useState(0);
  const reload = useCallback(() => bump((n) => n + 1), []);
  useEffect(() => {
    let active = true;
    if (path)
      api<T>(path)
        .then((data) => {
          if (active) setResult({ path, data });
        })
        .catch((e) => {
          if (active) setResult({ path, error: e.message });
        });
    else setResult({ path: null });
    return () => {
      active = false;
    };
  }, [path, seq]);
  const current = result.path === path;
  return {
    data: current ? result.data : undefined,
    loading: !!path && !current,
    error: current ? result.error || "" : "",
    reload,
  };
}

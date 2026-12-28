"use client";

import { useState, type ReactNode } from "react";
import { ArrowLeft, ArrowRight, CircleCheck, Cpu, LoaderCircle } from "lucide-react";
import { api, type Row, type PageProps } from "./api";
import { Badge } from "./ui";

export const base = "/api/studio";
export type Context = {
  staff: boolean;
  user: Row;
  candidates: Row[];
  sessions: Row[];
  reports: Row[];
  exports: Row[];
  notify: PageProps["notify"];
  refresh: () => void;
  openSession: (id: string) => void;
  openReport: (id: string) => void;
  openPerson: (id: number) => void;
  assign: (id?: number) => void;
};
export function label(value: unknown) {
  const text = String(value || "").replaceAll("_", " ");
  return text ? text.charAt(0).toUpperCase() + text.slice(1) : "—";
}
export function date(value?: string) {
  if (!value) return "—";
  const time = new Date(/[zZ]|[+-]\d\d:\d\d$/.test(value) ? value : value + "Z");
  return isNaN(+time)
    ? "—"
    : time.toLocaleString(undefined, {
        day: "numeric",
        month: "short",
        year: "numeric",
        hour: "numeric",
        minute: "2-digit",
      });
}
export function roles(person: Row) {
  const all: string[] = [person.role, ...(person.applications || []).map((a: Row) => a.role)].filter(
    Boolean,
  );
  return [...new Set(all)];
}
export async function everyPage(path: string) {
  const rows: Row[] = [];
  while (true) {
    const batch = await api<{ items: Row[]; total: number }>(
      base + path + "?limit=200&offset=" + rows.length,
    );
    rows.push(...batch.items);
    if (rows.length >= batch.total) return rows;
    if (!batch.items.length) throw new Error("Records changed while loading. Refresh the studio.");
  }
}
export function message(error: unknown) {
  return error instanceof Error ? error.message : "The operation could not finish. Please retry.";
}
export function useTask() {
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  async function run(key: string, action: () => Promise<void>) {
    if (busy) return;
    setError("");
    setBusy(key);
    try {
      await action();
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy("");
    }
  }
  return { busy, error, run };
}
export function Mode({ value }: { value: string }) {
  return value === "local" ? (
    <Badge tone="green">
      <Cpu size={14} /> Local AI
    </Badge>
  ) : (
    <Badge tone={value === "live" ? "gold" : "blue"}>
      {value === "live" ? "Live AI" : "Simulated evaluation"}
    </Badge>
  );
}
export function State({ value }: { value: string }) {
  const v = value?.toLowerCase();
  const tone = ["completed", "delivered", "ready", "selected", "advance"].includes(v)
    ? "green"
    : ["error", "blocked", "failed", "decline"].includes(v)
      ? "red"
      : ["pending", "uncertain", "hold", "awaiting_approval", "rejected"].includes(v)
        ? "gold"
        : ["in_progress", "evaluating", "processing"].includes(v)
          ? "blue"
          : "gray";
  return <Badge tone={tone}>{label(value)}</Badge>;
}
export function Initials({ name }: { name?: string }) {
  return (
    <span className="is-avatar" aria-hidden>
      {(name || "?")
        .trim()
        .split(/\s+/)
        .slice(0, 2)
        .map((p) => p[0])
        .join("")
        .toUpperCase()}
    </span>
  );
}
export function Pending({ children }: { children: ReactNode }) {
  return (
    <div className="is-wait" role="status">
      <div className="is-orb" aria-hidden />
      <span>{children}</span>
    </div>
  );
}
export function Spin() {
  return <LoaderCircle className="is-spin" size={16} aria-hidden />;
}
export function Back({ onClick, children }: { onClick: () => void; children: ReactNode }) {
  return (
    <button className="btn ghost sm is-back" onClick={onClick}>
      <ArrowLeft size={15} />
      {children}
    </button>
  );
}
export function Pager({
  total,
  index,
  size,
  onChange,
}: {
  total: number;
  index: number;
  size: number;
  onChange: (i: number) => void;
}) {
  if (total <= size) return null;
  return (
    <div className="between">
      <button className="btn sm" disabled={!index} onClick={() => onChange(index - 1)}>
        <ArrowLeft size={15} /> Previous
      </button>
      <span className="small muted">
        {index * size + 1}–{Math.min((index + 1) * size, total)} of {total}
      </span>
      <button
        className="btn sm"
        disabled={(index + 1) * size >= total}
        onClick={() => onChange(index + 1)}
      >
        Next <ArrowRight size={15} />
      </button>
    </div>
  );
}
export function Saved({ children }: { children: ReactNode }) {
  return (
    <span role="status" className="is-saved">
      <CircleCheck size={15} />
      {children}
    </span>
  );
}

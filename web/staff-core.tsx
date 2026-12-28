"use client";

import { useState, type ReactNode } from "react";
import { AlertTriangle, Check, Search } from "lucide-react";
import { type PageProps, type Row } from "./api";
import { Badge, ErrorBox, Loading } from "./ui";

export function text(value: string = "") {
  const name = value.replace(/_/g, " ");
  return name.charAt(0).toUpperCase() + name.slice(1);
}
export function date(value: string) {
  if (!value) return "Date unavailable";
  return new Date(value).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}
export function matches(query: string, ...terms: unknown[]) {
  const content = terms.join(" ").toLowerCase();
  return query
    .trim()
    .toLowerCase()
    .split(/\s+/)
    .every((word) => content.includes(word));
}
export function useAction(p: PageProps) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function run(action: () => Promise<string | void>) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const message = await action();
      if (message) p.notify(message);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unable to complete this request.");
    } finally {
      setBusy(false);
    }
  }
  return { busy, run, alert: error ? <ErrorBox message={error} /> : null };
}
export function State({
  sources,
  children,
}: {
  sources: { error: string; loading: boolean }[];
  children: ReactNode;
}) {
  const failed = sources.find((r) => r.error);
  if (failed) return <ErrorBox message={failed.error} />;
  if (sources.some((r) => r.loading)) return <Loading />;
  return <>{children}</>;
}
export function Find({ query, set, label }: { query: string; set: (s: string) => void; label: string }) {
  return (
    <div className="sf-find">
      <Search size={17} />
      <input
        type="search"
        aria-label={label}
        value={query}
        onChange={(e) => set(e.target.value)}
        placeholder={label}
      />
    </div>
  );
}
export function Status({ value }: { value: string }) {
  const tone = ["approved", "active", "hired", "reviewed"].includes(value)
    ? "green"
    : ["declined", "rejected"].includes(value)
      ? "red"
      : ["needs_changes", "pending_review", "pending", "offered"].includes(value)
        ? "gold"
        : value === "withdrawn"
          ? "gray"
          : "blue";
  return <Badge tone={tone}>{text(value)}</Badge>;
}
export function Avatar({ name }: { name?: string }) {
  return (
    <span className="sf-avatar" aria-hidden>
      {(name || "?")
        .trim()
        .split(/\s+/)
        .slice(0, 2)
        .map((word) => word.charAt(0))
        .join("")
        .toUpperCase()}
    </span>
  );
}
export function Skills({ items = [], gap = false }: { items?: string[]; gap?: boolean }) {
  return (
    <div className="chips">
      {items.length ? (
        items.map((skill, i) => (
          <Badge key={i} tone={gap ? "gold" : "blue"}>
            {skill}
          </Badge>
        ))
      ) : (
        <span className="muted small">None identified</span>
      )}
    </div>
  );
}
export function Profile({ person: c }: { person: Row }) {
  const report = c.extraction_report;
  return (
    <div className="stack">
      <div className="row">
        <Avatar name={c.name} />
        <div>
          <h3>
            {c.name || "Candidate"} · #{c.candidate_id}
          </h3>
          <div className="muted small">{[c.email, c.phone].filter(Boolean).join(" · ")}</div>
        </div>
      </div>
      <Skills items={c.skills} />
      {Object.entries({
        Education: c.education,
        Experience: [c.experience_years != null ? c.experience_years + " years" : "", c.experience]
          .filter(Boolean)
          .join(" · "),
        Projects: c.projects?.join("\n"),
        Certifications: c.certifications?.join("\n"),
      }).map(([label, content]) =>
        content ? (
          <div key={label}>
            <h4>{label}</h4>
            <p className="sf-text small">{content}</p>
          </div>
        ) : null,
      )}
      {c.review_notes && <div className="notice">Reviewer note · {c.review_notes}</div>}
      {report?.fields_checked > 0 && (
        <details className="sf-details">
          <summary>
            Resume checks · {report.fields_found} of {report.fields_checked} fields found
          </summary>
          <div className="stack small">
            <div className="chips">
              {Object.entries(report.checks || {}).map(([key, value]) => (
                <Badge key={key} tone={value ? "green" : "gold"}>
                  {value ? <Check size={13} /> : <AlertTriangle size={13} />} {text(key)}
                </Badge>
              ))}
            </div>
            {report.warnings?.map((warning: string) => (
              <p key={warning}>{warning}</p>
            ))}
            <div className="muted">{report.metric_note || "These checks measure field presence."}</div>
          </div>
        </details>
      )}
    </div>
  );
}

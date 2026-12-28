"use client";

import { useState } from "react";
import { ArrowUpRight, LayoutGrid, List, Pencil, Plus, Search, Sparkles, UserPlus } from "lucide-react";
import { api, type Row } from "./api";
import { Badge, Empty, ErrorBox, Modal } from "./ui";
import {
  Back,
  base,
  date,
  Initials,
  label,
  Mode,
  Pager,
  Pending,
  roles,
  Spin,
  State,
  useTask,
  type Context,
} from "./studio-core";
import { SessionList } from "./studio-session";

export function PersonForm({ ctx, person, close }: { ctx: Context; person?: Row; close: () => void }) {
  const task = useTask();
  const [name, setName] = useState(person?.name || "");
  const [email, setEmail] = useState(person?.email || "");
  const [role, setRole] = useState(person?.role || "");
  return (
    <Modal title={person ? "Edit candidate" : "Add a candidate"} onClose={task.busy ? () => {} : close}>
      <form
        className="stack"
        onSubmit={(e) => {
          e.preventDefault();
          task.run("save", async () => {
            const saved = await api(
              base + "/candidates" + (person ? "/" + person.candidate_id : ""),
              person ? "PATCH" : "POST",
              { name: name.trim(), email: email.trim(), role: role.trim() },
            );
            close();
            ctx.notify(
              person ? "Candidate updated." : "Candidate created. You can now assign an interview.",
            );
            ctx.refresh();
            ctx.openPerson(saved.candidate_id);
          });
        }}
      >
        <label className="field">
          Full name
          <input
            required
            value={name}
            maxLength={200}
            onChange={(e) => setName(e.target.value)}
            autoComplete="off"
          />
        </label>
        <label className="field">
          Candidate email
          <input
            type="email"
            required
            maxLength={254}
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            autoComplete="off"
          />
        </label>
        <label className="field">
          Target role
          <input
            required
            maxLength={240}
            value={role}
            onChange={(e) => setRole(e.target.value)}
            placeholder="For example, QA engineer"
          />
        </label>
        <p className="muted small">
          Use the email the candidate signs in with. After assigning an interview you can create a
          private invitation code.
        </p>
        {task.error && <ErrorBox message={task.error} />}
        <button className="btn primary" disabled={!!task.busy || !name.trim() || !role.trim()}>
          {task.busy ? <Spin /> : <UserPlus size={16} />}
          {person ? "Save changes" : "Create candidate"}
        </button>
      </form>
    </Modal>
  );
}

export function Assign({
  ctx,
  id,
  close,
  add,
}: {
  ctx: Context;
  id: number;
  close: () => void;
  add: () => void;
}) {
  const task = useTask();
  const [candidateId, setCandidate] = useState(
    ctx.candidates.some((p) => p.candidate_id === id) ? id : 0,
  );
  const [target, setTarget] = useState("");
  const person = ctx.candidates.find((p) => p.candidate_id === candidateId);
  const [role, setRole] = useState(person?.role || "");
  const application: Row | undefined = person?.applications.find((a: Row) => String(a.id) === target);
  const job = application ? application.role || "" : role;
  const mode = ctx.user.studio_evaluation_mode || ctx.user.studio_mode;
  return (
    <Modal title="Assign an interview" onClose={task.busy ? () => {} : close}>
      {!ctx.candidates.length ? (
        <Empty
          title="Add your first candidate"
          text="Add a candidate here or import applications in Integrations."
          action={
            <button className="btn primary" onClick={add}>
              Add candidate
            </button>
          }
        />
      ) : (
        <form
          className="stack"
          onSubmit={(e) => {
            e.preventDefault();
            task.run("start", async () => {
              const record = await api("/start-interview", "POST", {
                candidate_id: candidateId,
                role: job.trim(),
                ats_application_id: application?.id ?? null,
              });
              close();
              ctx.notify("Interview assigned. Your questions are ready.");
              ctx.refresh();
              ctx.openPerson(record.candidate_id);
            });
          }}
        >
          <div className="row">
            <Mode value={mode} />
            <span className="muted small">
              {mode === "local"
                ? "Generated on this computer"
                : mode === "live"
                  ? "Role and answers are sent to an AI provider."
                  : "Template questions and simulated scoring"}
            </span>
          </div>
          <label className="field">
            Candidate
            <select
              required
              disabled={!!task.busy || (!!id && candidateId === id)}
              value={candidateId || ""}
              onChange={(e) => {
                const next = Number(e.target.value);
                setCandidate(next);
                setTarget("");
                setRole(ctx.candidates.find((p) => p.candidate_id === next)?.role || "");
              }}
            >
              <option value="">Choose a profile</option>
              {ctx.candidates.map((p) => (
                <option key={p.candidate_id} value={p.candidate_id}>
                  {p.name || "Unnamed profile"} · #{p.candidate_id} · {p.email || "No email"}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            Application
            <select
              disabled={!!task.busy || !person}
              value={target}
              onChange={(e) => setTarget(e.target.value)}
            >
              <option value="">Local interview · no ATS export</option>
              {(person?.applications || []).map((a: Row) => {
                const length = (a.role || "").trim().length;
                const reason =
                  a.mode !== ctx.user.studio_mode
                    ? "different ATS mode"
                    : length < 2 || length > 240
                      ? "invalid ATS role"
                      : "";
                return (
                  <option key={a.id} value={a.id} disabled={!!reason}>
                    {a.role || "No role"} · {label(a.provider)} · {a.external_id} ({a.mode})
                    {reason && " — " + reason}
                  </option>
                );
              })}
            </select>
          </label>
          {application && (
            <p className="notice">
              {application.mode === "live"
                ? "An authorized reviewer must approve any live change."
                : "Only a simulated delivery will be recorded."}{" "}
              Target application {application.external_id}.
            </p>
          )}
          <label className="field">
            Interview role
            <input
              value={job}
              disabled={!!task.busy || !!application}
              required
              minLength={2}
              maxLength={240}
              onChange={(e) => setRole(e.target.value)}
              placeholder="Enter the role to interview for"
            />
          </label>
          {task.error && <ErrorBox message={task.error} />}
          {task.busy ? (
            <Pending>Preparing questions and saving the interview…</Pending>
          ) : (
            <button
              className="btn primary"
              disabled={!person || job.trim().length < 2 || (!!target && !application)}
            >
              <Sparkles size={16} />
              Start interview
            </button>
          )}
        </form>
      )}
    </Modal>
  );
}

export function People({ ctx, add }: { ctx: Context; add: () => void }) {
  const [filter, setFilter] = useState({ text: "", role: "", source: "", state: "", order: "recent" });
  const [index, setIndex] = useState(0);
  const [size, setSize] = useState(6);
  const [table, setTable] = useState(false);
  function update(key: string, value: string) {
    setFilter((f) => ({ ...f, [key]: value }));
    setIndex(0);
  }
  const latest = (list: Row[]) => {
    const lookup = new Map<number, Row>();
    list.forEach((s) => {
      if (!lookup.has(s.candidate_id)) lookup.set(s.candidate_id, s);
    });
    return lookup;
  };
  const sessions = latest(ctx.sessions),
    reports = latest(ctx.reports);
  const deliveries = new Map(ctx.exports.map((j) => [j.report_id, j.state]));
  const entries = ctx.candidates
    .map((p) => ({
      ...p,
      name: p.name || "Unnamed profile",
      candidate_id: p.candidate_id,
      email: p.email,
      updated_at: p.updated_at,
      roles: roles(p),
      source: p.ats_source || "local",
      session: sessions.get(p.candidate_id),
      report: reports.get(p.candidate_id),
    }))
    .filter(
      (p) =>
        (!filter.role || p.roles.includes(filter.role)) &&
        (!filter.source || p.source === filter.source) &&
        (!filter.state || (p.session?.status || "unassigned") === filter.state) &&
        [p.name, p.email, ...p.roles].join(" ").toLowerCase().includes(filter.text.trim().toLowerCase()),
    )
    .sort((a, b) =>
      filter.order === "name"
        ? a.name.localeCompare(b.name)
        : filter.order === "score"
          ? (b.report?.final_score ?? -1) - (a.report?.final_score ?? -1)
          : String(b.updated_at || "").localeCompare(String(a.updated_at || "")),
    );
  const page = Math.max(0, Math.min(index, Math.ceil(entries.length / size) - 1));
  const pageRows = entries.slice(page * size, (page + 1) * size);
  const allRoles = [...new Set(ctx.candidates.flatMap(roles))].sort();
  const sources = [...new Set(ctx.candidates.map((p) => p.ats_source || "local"))].sort();
  return (
    <div className="stack">
      <div className="between">
        <h3>Candidates ({entries.length})</h3>
        <button className="btn primary" onClick={add}>
          <UserPlus size={16} />
          Add candidate
        </button>
      </div>
      <div className="is-filters">
        <label className="is-search">
          <Search size={16} />
          <input
            type="search"
            aria-label="Search candidates"
            value={filter.text}
            placeholder="Name, email or role"
            onChange={(e) => update("text", e.target.value)}
          />
        </label>
        <select aria-label="Role" value={filter.role} onChange={(e) => update("role", e.target.value)}>
          <option value="">All roles</option>
          {allRoles.map((r) => (
            <option key={r}>{r}</option>
          ))}
        </select>
        <select
          aria-label="ATS source"
          value={filter.source}
          onChange={(e) => update("source", e.target.value)}
        >
          <option value="">All sources</option>
          {sources.map((s) => (
            <option key={s} value={s}>
              {label(s)}
            </option>
          ))}
        </select>
        <select
          aria-label="Interview state"
          value={filter.state}
          onChange={(e) => update("state", e.target.value)}
        >
          <option value="">All states</option>
          {["unassigned", "not_started", "in_progress", "evaluating", "failed", "completed"].map((s) => (
            <option value={s} key={s}>
              {label(s)}
            </option>
          ))}
        </select>
      </div>
      <div className="between">
        <div className="row is-compact">
          <select
            aria-label="Sort by"
            value={filter.order}
            onChange={(e) => update("order", e.target.value)}
          >
            <option value="recent">Recently updated</option>
            <option value="name">Name A–Z</option>
            <option value="score">Latest score</option>
          </select>
          <select
            aria-label="Profiles per page"
            value={size}
            onChange={(e) => {
              setSize(Number(e.target.value));
              setIndex(0);
            }}
          >
            {[6, 12, 24].map((n) => (
              <option key={n} value={n}>
                {n} per page
              </option>
            ))}
          </select>
        </div>
        <button className="btn sm" onClick={() => setTable(!table)}>
          {table ? <LayoutGrid size={16} /> : <List size={16} />}
          {table ? "Show cards" : "Show table"}
        </button>
      </div>
      {!entries.length ? (
        <Empty
          title={ctx.candidates.length ? "No matching profiles" : "No candidates yet"}
          text={
            ctx.candidates.length
              ? "Try changing the search or filters."
              : "Create a profile or sync an application from Integrations."
          }
        />
      ) : table ? (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                {["Candidate", "Role", "Source", "Progress", "Last score", "Delivery", ""].map((v) => (
                  <th key={v}>{v}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {pageRows.map((p) => (
                <tr key={p.candidate_id}>
                  <td>
                    {p.name}
                    <p className="small muted">
                      {p.email} · #{p.candidate_id}
                    </p>
                  </td>
                  <td>{p.roles.join(", ") || "—"}</td>
                  <td>{label(p.source)}</td>
                  <td>
                    {p.session
                      ? p.session.answered_questions + " / " + p.session.total_questions
                      : "Unassigned"}
                  </td>
                  <td>{p.report?.final_score?.toFixed(1) ?? "—"}</td>
                  <td>{label(deliveries.get(p.report?.report_id))}</td>
                  <td>
                    <button className="btn sm" onClick={() => ctx.openPerson(p.candidate_id)}>
                      Open
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="is-cards">
          {pageRows.map((p) => (
            <article className="card stack lift" key={p.candidate_id}>
              <div className="between">
                <Initials name={p.name} />
                <State value={p.session?.status || "unassigned"} />
              </div>
              <div className="is-details">
                <h3>{p.name}</h3>
                <p className="small muted">
                  {p.email} · #{p.candidate_id}
                </p>
                <p>{p.roles.join(" · ") || "Choose a role when assigning"}</p>
              </div>
              <div className="is-bottom">
                <p className="muted small">
                  {label(p.source)} ·{" "}
                  {p.session
                    ? p.session.answered_questions + " of " + p.session.total_questions + " answered"
                    : "No interviews"}
                </p>
                {p.report && (
                  <p className="small">
                    Latest score {p.report.final_score.toFixed(1)} / 10 ·{" "}
                    {label(deliveries.get(p.report.report_id) || "no export")}
                  </p>
                )}
              </div>
              <button className="btn" onClick={() => ctx.openPerson(p.candidate_id)}>
                View candidate <ArrowUpRight size={15} />
              </button>
            </article>
          ))}
        </div>
      )}
      <Pager total={entries.length} index={page} size={size} onChange={setIndex} />
    </div>
  );
}

export function Person({ ctx, id, back }: { ctx: Context; id: number; back: () => void }) {
  const [editing, setEditing] = useState(false);
  const person = ctx.candidates.find((p) => p.candidate_id === id);
  const sessions = ctx.sessions.filter((s) => s.candidate_id === id);
  const reports = ctx.reports.filter((r) => r.candidate_id === id);
  const events = [
    ...sessions.map((s) => ({ at: s.created_at, title: "Assigned · " + s.role })),
    ...reports.map((r) => ({ at: r.generated_at, title: "Report saved · " + r.role })),
    ...ctx.exports
      .filter((j) => reports.some((r) => r.report_id === j.report_id))
      .map((j) => ({ at: j.updated_at, title: label(j.provider) + " delivery · " + label(j.state) })),
  ].sort((a, b) => String(b.at).localeCompare(String(a.at)));
  return (
    <div className="stack">
      <Back onClick={back}>All candidates</Back>
      {!person ? (
        <p className="notice">Profile unavailable. Refresh the studio or return to candidates.</p>
      ) : (
        <>
          <div className="card stack">
            <div className="between">
              <div className="row">
                <Initials name={person.name} />
                <div className="is-details">
                  <h2>{person.name || "Unnamed profile"}</h2>
                  <p className="muted small">
                    {person.email || "No email"} · #{id}
                  </p>
                </div>
              </div>
              <div className="row">
                {person.ats_source === "local" && !person.linked && (
                  <button className="btn" onClick={() => setEditing(true)}>
                    <Pencil size={15} />
                    Edit
                  </button>
                )}
                <button className="btn primary" onClick={() => ctx.assign(id)}>
                  <Plus size={16} />
                  Assign an interview
                </button>
              </div>
            </div>
            {person.applications.length ? (
              person.applications.map((a: Row) => (
                <div key={a.id} className="between is-minirow">
                  <div>
                    <h4>{a.role}</h4>
                    <p className="small muted">
                      {label(a.provider)} · {a.external_id} · {label(a.mode)}
                    </p>
                  </div>
                  <Badge tone="gray">{a.status || "Unspecified status"}</Badge>
                </div>
              ))
            ) : (
              <p className="small muted">
                {person.role && person.role + " · "}Local profile without an ATS application
              </p>
            )}
          </div>
          <div className="card stack">
            <h3>Interview history</h3>
            <SessionList ctx={ctx} items={sessions} />
          </div>
          {events.length > 0 && (
            <details className="card is-evidence">
              <summary>Activity</summary>
              {events.slice(0, 20).map((e, i) => (
                <div className="between is-minirow" key={i}>
                  {e.title}
                  <span className="small muted">{date(e.at)}</span>
                </div>
              ))}
            </details>
          )}
          {editing && <PersonForm person={person} ctx={ctx} close={() => setEditing(false)} />}
        </>
      )}
    </div>
  );
}

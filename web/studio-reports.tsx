"use client";

import { useState, useEffect, useRef } from "react";
import { animate, useReducedMotion } from "motion/react";
import {
  ArrowUpRight,
  Check,
  Download,
  FileJson,
  FileText,
  RefreshCw,
  Search,
  ShieldCheck,
} from "lucide-react";
import { api, download, useApi, type Row } from "./api";
import { Empty, ErrorBox, Loading } from "./ui";
import {
  Back,
  base,
  date,
  Initials,
  label,
  Mode,
  Pager,
  Spin,
  State,
  useTask,
  type Context,
} from "./studio-core";

export function Reports({ ctx }: { ctx: Context }) {
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("");
  const [index, setIndex] = useState(0);
  const filtered = ctx.reports.filter(
    (r) =>
      (!filter || r.recommendation === filter) &&
      [r.candidate, r.role].join(" ").toLowerCase().includes(query.trim().toLowerCase()),
  );
  const page = Math.max(0, Math.min(index, Math.ceil(filtered.length / 8) - 1));
  return (
    <section className="card stack">
      <div className="between">
        <h3>Interview reports ({filtered.length})</h3>
        <div className="row is-compact">
          <label className="is-search">
            <Search size={16} />
            <input
              type="search"
              aria-label="Search reports"
              placeholder="Candidate or role"
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setIndex(0);
              }}
            />
          </label>
          <select
            aria-label="AI recommendation"
            value={filter}
            onChange={(e) => {
              setFilter(e.target.value);
              setIndex(0);
            }}
          >
            <option value="">All recommendations</option>
            <option>Selected</option>
            <option>Rejected</option>
          </select>
        </div>
      </div>
      {!filtered.length ? (
        <Empty
          title="No reports in this view"
          text="A report appears once all interview answers are evaluated."
        />
      ) : (
        <div className="is-list">
          {filtered.slice(page * 8, page * 8 + 8).map((r) => (
            <div key={r.report_id} className="is-minirow between">
              <div className="row">
                <Initials name={r.candidate} />
                <div className="is-details">
                  <h4>
                    {r.candidate} · {r.role}
                  </h4>
                  <p className="small muted">
                    {date(r.generated_at)} · {r.questions_answered} questions
                  </p>
                </div>
              </div>
              <div className="row">
                <Mode value={r.evaluation_mode || r.mode} />
                <b>{r.final_score.toFixed(1)} / 10</b>
                <State value={r.recommendation} />
                <button className="btn sm" onClick={() => ctx.openReport(r.report_id)}>
                  Read report <ArrowUpRight size={14} />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
      <Pager total={filtered.length} index={page} size={8} onChange={setIndex} />
    </section>
  );
}

function Score({ value }: { value: number }) {
  const [n, setN] = useState(0);
  const reduced = useReducedMotion();
  useEffect(() => {
    if (reduced) {
      setN(value);
      return;
    }
    const animation = animate(0, value, { duration: 0.95, ease: "easeOut", onUpdate: setN });
    return () => animation.stop();
  }, [value, reduced]);
  return (
    <div className="is-score" role="img" aria-label={"Final score " + value.toFixed(1) + " out of 10"}>
      <svg viewBox="0 0 110 110" aria-hidden>
        <circle cx="55" cy="55" r="49" />
        <circle cx="55" cy="55" r="49" pathLength="100" strokeDasharray={n * 10 + " 100"} />
      </svg>
      <div>
        <strong>{n.toFixed(1)}</strong>
        <span className="small">out of 10</span>
      </div>
    </div>
  );
}

export function Delivery({
  job,
  ctx,
  report,
  review,
}: {
  job: Row;
  ctx: Context;
  report?: Row;
  review?: Row | null;
}) {
  const task = useTask();
  const [checked, setChecked] = useState(false);
  const action =
    job.state === "awaiting_approval"
      ? "approve"
      : job.state === "failed" || job.state === "uncertain"
        ? "retry"
        : job.state === "pending"
          ? "run"
          : "";
  const live = job.mode === "live";
  const wrongMode = job.mode !== ctx.user.studio_mode;
  const target = job.external_application_id || job.application_id;
  const canSend =
    !live ||
    !!(
      report &&
      review &&
      review.decision === (report.recommendation === "Selected" ? "advance" : "decline")
    );
  async function send() {
    if (!action || !canSend || (live && !checked)) return;
    if (
      live &&
      !window.confirm(
        "Confirm " +
          report?.recommendation +
          " for " +
          label(job.provider) +
          " application " +
          target +
          "? This can change the external application and trigger notifications.",
      )
    )
      return;
    await task.run("update", async () => {
      const saved = await api(base + "/exports/" + job.id + "/" + action, "POST");
      setChecked(false);
      ctx.notify("Delivery status · " + label(saved.state), "info");
      ctx.refresh();
    });
  }
  return (
    <div className="stack is-delivery">
      <div className="between">
        <h4>
          {label(job.provider)} · {live ? "Live" : "Simulated"}
        </h4>
        <State value={job.state} />
      </div>
      <p className="muted small">
        Application {target} · {job.attempts} attempts
        <br />
        Updated {date(job.updated_at)}
      </p>
      {job.last_error && <ErrorBox message={job.last_error} />}
      {job.state === "blocked" && (
        <p className="small">Check for a changed role or profile before assigning another interview.</p>
      )}
      {job.state === "uncertain" && (
        <p className="small">
          Check the external application first. A retry asks the server to reconcile this delivery.
        </p>
      )}
      {!report && (
        <button className="btn sm" onClick={() => ctx.openReport(job.report_id)}>
          Open report <FileText size={15} />
        </button>
      )}
      {action && wrongMode && (
        <p className="small muted">
          Delivery requires the original {live ? "live" : "simulated"} ATS connection.
        </p>
      )}
      {action && !wrongMode && (!live || report) && (
        <>
          {live &&
            (!canSend ? (
              <p className="notice">
                The ATS would receive {report?.recommendation}. Save a matching human review before
                approving delivery. If you disagree, leave it unapproved.
              </p>
            ) : (
              <label className="is-consent">
                <input
                  type="checkbox"
                  checked={checked}
                  onChange={(e) => setChecked(e.target.checked)}
                />
                I reviewed this report and application and approve sending {report?.recommendation}.
              </label>
            ))}
          <button
            className="btn sm"
            disabled={!!task.busy || !canSend || (live && !checked)}
            onClick={send}
          >
            {task.busy ? <Spin /> : <RefreshCw size={15} />}
            {action === "approve"
              ? "Approve ATS update"
              : action === "retry"
                ? "Retry delivery"
                : "Send pending update"}
          </button>
        </>
      )}
      {task.error && <ErrorBox message={task.error} />}
    </div>
  );
}

function Review({
  ctx,
  path,
  review,
  reload,
}: {
  ctx: Context;
  path: string;
  review: Row | null;
  reload: () => void;
}) {
  const [decision, setDecision] = useState(review?.decision || "hold");
  const [note, setNote] = useState("");
  const task = useTask();
  return (
    <form
      className="card stack"
      onSubmit={(e) => {
        e.preventDefault();
        task.run("review", async () => {
          await api(path, "POST", { decision, note: note.trim() });
          reload();
          setNote("");
          ctx.notify("Human review saved. The AI report stays unchanged.");
        });
      }}
    >
      <h3 className="row">
        <ShieldCheck size={19} />
        Human review
      </h3>
      {review ? (
        <div className="is-review">
          <State value={review.decision} />
          <p className="is-answer">{review.note}</p>
          <p className="muted small">
            {review.reviewer_name} · {date(review.reviewed_at)}
          </p>
        </div>
      ) : (
        <p className="small muted">Awaiting a reviewer’s decision.</p>
      )}
      <label className="field">
        Reviewer decision
        <select value={decision} onChange={(e) => setDecision(e.target.value)}>
          <option value="hold">Hold</option>
          <option value="advance">Advance</option>
          <option value="decline">Decline</option>
        </select>
      </label>
      <label className="field">
        Review note
        <textarea
          value={note}
          maxLength={5000}
          rows={3}
          required
          minLength={5}
          placeholder="Explain your decision"
          onChange={(e) => setNote(e.target.value)}
        />
      </label>
      <p className="muted small">
        Saving a review leaves the AI score unchanged and sends no ATS update.
      </p>
      {task.error && <ErrorBox message={task.error} />}
      <button className="btn primary" disabled={note.trim().length < 5 || !!task.busy}>
        {task.busy ? <Spin /> : <Check size={16} />}Save human review
      </button>
    </form>
  );
}

export function Report({
  ctx,
  id,
  version,
  back,
}: {
  ctx: Context;
  id: string;
  version: number;
  back: () => void;
}) {
  const path = base + "/reports/" + id;
  const { data: r, error, reload } = useApi<Row>(path);
  const review = useApi<Row | null>(path + "/review");
  // Refresh the saved review as well as the delivery queue without discarding a draft.
  const lastVersion = useRef(version);
  useEffect(() => {
    if (lastVersion.current === version) return;
    lastVersion.current = version;
    reload();
    review.reload();
  }, [version, reload, review.reload]);
  const task = useTask();
  const jobs = ctx.exports.filter((e) => e.report_id === id);
  const save = (kind: string) =>
    task.run(kind, () => download(path + "/" + kind, "interview-" + id + "." + kind));
  return (
    <div className="stack">
      <Back onClick={back}>All reports</Back>
      {error ? (
        <ErrorBox message={error} />
      ) : !r ? (
        <Loading />
      ) : (
        <>
          <section className="card is-report between">
            <div className="is-report-info">
              <div className="row">
                <Mode value={r.evaluation_mode || (r.model?.startsWith("local:") ? "local" : r.mode)} />
                <span className="small muted">{date(r.generated_at)}</span>
              </div>
              <h2>{r.candidate}</h2>
              <p>
                {r.role} · {r.questions_answered} of {r.total_questions} questions
              </p>
              <div className="row">
                <button className="btn primary sm" disabled={!!task.busy} onClick={() => save("pdf")}>
                  {task.busy === "pdf" ? <Spin /> : <Download size={15} />}Download PDF
                </button>
                <button className="btn sm" disabled={!!task.busy} onClick={() => save("json")}>
                  {task.busy === "json" ? <Spin /> : <FileJson size={15} />}Download JSON
                </button>
              </div>
              {task.error && <ErrorBox message={task.error} />}
            </div>
            <div className="row">
              <Score value={r.final_score} />
              <div>
                <p className="small muted">AI recommendation</p>
                <State value={r.recommendation} />
              </div>
            </div>
          </section>
          <div className="is-review-grid">
            <section className="stack">
              <div className="is-details">
                <h3>Recorded evidence</h3>
                <p className="muted small">
                  Check the feedback against the actual answers before making a decision.
                </p>
              </div>
              {r.questions.map((q: Row, index: number) => {
                const evidence = Array.isArray(q.evidence)
                  ? q.evidence
                  : Object.values(q.evidence || {});
                return (
                  <details key={q.question_id || index} className="card is-evidence" open={index === 0}>
                    <summary>
                      Question {q.position} · {q.score.toFixed(1)} / 10
                    </summary>
                    <div className="stack">
                      <h4>{q.question}</h4>
                      <div className="is-details">
                        <div className="eyebrow">Answer</div>
                        <p className="is-answer">{q.answer}</p>
                      </div>
                      <div className="is-details">
                        <div className="eyebrow">Feedback</div>
                        <p className="is-answer">{q.feedback}</p>
                      </div>
                      {evidence.map((item: unknown, i: number) => (
                        <blockquote key={i}>
                          {typeof item === "string" ? item : JSON.stringify(item)}
                        </blockquote>
                      ))}
                    </div>
                  </details>
                );
              })}
            </section>
            <aside className="stack">
              {review.error ? (
                <ErrorBox message={review.error} />
              ) : (
                review.data !== undefined && (
                  <Review
                    ctx={ctx}
                    path={path + "/review"}
                    review={review.data}
                    reload={review.reload}
                  />
                )
              )}
              <div className="card stack">
                <h3>ATS delivery</h3>
                {jobs.length ? (
                  jobs.map((j) => (
                    <Delivery
                      key={j.id + "-" + review.data?.review_id}
                      job={j}
                      ctx={ctx}
                      report={r}
                      review={review.data}
                    />
                  ))
                ) : (
                  <p className="small muted">No external application is linked to this report.</p>
                )}
              </div>
              <div className="card stack">
                <h3>Scoring details</h3>
                <p className="small">
                  The mean score, rounded to one decimal place, must exceed {r.threshold.toFixed(1)} for
                  a Selected recommendation.
                </p>
                <p className="small muted">
                  Rubric · {r.rubric_version}
                  <br />
                  Model · {r.model}
                  <br />
                  Report · {id}
                </p>
              </div>
            </aside>
          </div>
        </>
      )}
    </div>
  );
}

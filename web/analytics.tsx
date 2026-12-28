"use client";

import { useState } from "react";
import {
  ArrowUpRight,
  ChevronRight,
  Download,
  RefreshCw,
  Search,
  SlidersHorizontal,
} from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { type PageProps, type Row, download, useApi } from "./api";
import { Badge, Empty, ErrorBox, Loading, Meter, Modal, PageTitle } from "./ui";

type Series = { label: string; count: number }[];
const colors = ["#3574bd", "#0e9c84", "#e6ac49", "#9666c8", "#d57462", "#91a1b9"];
const pct = (value: number | null) => (value == null ? "—" : value + "%");

function Sources({ rows, total }: { rows: Series; total: number }) {
  let angle = 0;
  const stops = rows.map((s, i) => {
    const start = angle;
    angle += (360 * s.count) / total;
    return colors[i % colors.length] + " " + start + "deg " + angle + "deg";
  });
  return (
    <section className="card stack">
      <div>
        <h2>Application sources</h2>
        <p className="small muted">Where applicants found the opening</p>
      </div>
      {total ? (
        <div className="ins-source">
          <div
            className="ins-ring"
            style={{ background: "conic-gradient(" + stops.join(",") + ")" }}
            aria-hidden="true"
          >
            <span>
              <strong>{total.toLocaleString()}</strong>Total
            </span>
          </div>
          <div className="ins-legend">
            {rows.map((s, i) => (
              <div key={s.label}>
                <i style={{ background: colors[i % colors.length] }} />
                <span>{s.label}</span>
                <b>{s.count}</b>
                <small>{((s.count * 100) / total).toFixed(0)}%</small>
              </div>
            ))}
          </div>
        </div>
      ) : (
        <Empty title="No sources yet" text="Sources appear when candidates apply." />
      )}
    </section>
  );
}

function Bars({ rows, max, funnel = false }: { rows: Series; max: number; funnel?: boolean }) {
  const reduced = useReducedMotion();
  return (
    <div className={"ins-bars" + (funnel ? " ins-funnel" : "")}>
      {rows.map(({ label, count }, i) => (
        <div key={label} className="ins-bar">
          <span>{label}</span>
          <div aria-hidden="true">
            <motion.i
              style={{
                width: (100 * count) / max + "%",
                backgroundColor: funnel ? colors[i] : undefined,
              }}
              initial={reduced ? false : { scaleX: 0 }}
              animate={{ scaleX: 1 }}
              transition={{ duration: 0.38, delay: i * 0.05 }}
            />
          </div>
          <strong>{count}</strong>
        </div>
      ))}
    </div>
  );
}

function Breakdown({ person, close, go }: { person: Row; close: () => void; go: PageProps["go"] }) {
  return (
    <Modal title={person.candidate_name} onClose={close}>
      <div className="stack">
        <div className="between">
          <div>
            <h3>{person.job_title}</h3>
            <span className="small muted">
              Application #{person.application_id} · {person.source}
            </span>
          </div>
          <Badge tone={person.coverage === 100 ? "green" : "gold"}>
            {person.coverage === 100 ? "Full score" : "Provisional"} · {person.final_score ?? "—"} pts
          </Badge>
        </div>
        {person.components.map((c: Row) => (
          <div key={c.label} className="ins-detail">
            <div className="between">
              <b>
                {c.label} · {c.weight}% weight
              </b>
              <span>{c.score == null ? "Needs evidence" : pct(c.score)}</span>
            </div>
            {c.score != null && <Meter value={c.score} />}
            <p className="muted small">{c.note}</p>
          </div>
        ))}
        <p className="small notice">
          Review the underlying application before making any decision. Practice scores and simulated
          interviews are excluded.
        </p>
        <button
          className="btn primary"
          onClick={() =>
            go("applications", { job_id: person.job_id, application_id: person.application_id })
          }
        >
          Open application <ArrowUpRight />
        </button>
      </div>
    </Modal>
  );
}

function Rankings({ rows, go }: { rows: Row[]; go: PageProps["go"] }) {
  const [search, setSearch] = useState("");
  const [complete, setComplete] = useState(false);
  const [limit, setLimit] = useState(12);
  const [person, setPerson] = useState<Row | null>(null);
  const term = search.trim().toLocaleLowerCase();
  const shown = rows.filter(
    (r) =>
      (!complete || r.coverage === 100) &&
      (r.candidate_name + " #" + r.candidate_id + " " + r.job_title).toLocaleLowerCase().includes(term),
  );
  return (
    <section className="card stack">
      <div className="between">
        <div>
          <h2>Candidate rankings</h2>
          <p className="small muted">
            Weighted points by application · {shown.length} of {rows.length} shown
          </p>
        </div>
        <label className="ins-search">
          <Search size={17} />
          <input
            type="search"
            aria-label="Search candidates by name or role"
            placeholder="Search name, profile or role"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </label>
      </div>
      <div className="between small">
        <span className="muted">Skills 40% · Experience 30% · Education 20% · Interview 10%</span>
        <label className="ins-check">
          <input type="checkbox" checked={complete} onChange={(e) => setComplete(e.target.checked)} />{" "}
          Complete scores only
        </label>
      </div>
      <details className="ins-method">
        <summary>How to read these scores</summary>
        <p>
          Compare applicants for one role at a time. Skills reflect the share of required skills found.
          Experience is capped at the stated minimum. Education compares the detected qualification with
          the minimum level. Where there is no minimum for experience or education, every applicant meets
          that criterion.
        </p>
        <p>
          Interview points use a moderator’s latest reviewed screening for the job. Otherwise the latest
          eligible local or live Studio score must match the profile, recruiter and an unambiguous role
          title.
        </p>
        <p>
          Provisional totals only include assessed points. Missing evidence is unresolved. Use the
          complete scores filter for comparisons and verify every result before deciding. Withdrawn and
          rejected applications are excluded.
        </p>
      </details>
      {shown.length ? (
        <div>
          <div className="ins-rank-row ins-rank-head" aria-hidden="true">
            <span>Applicant</span>
            <span>Role</span>
            <span>Stage</span>
            <span>Weighted points</span>
            <span />
          </div>
          {shown.slice(0, limit).map((r) => (
            <button key={r.application_id} className="ins-rank-row" onClick={() => setPerson(r)}>
              <span>
                <strong>{r.candidate_name}</strong>
                <small>Profile #{r.candidate_id}</small>
              </span>
              <span>
                {r.job_title}
                <small>Posting #{r.job_id}</small>
              </span>
              <span className="ins-stage">{r.status}</span>
              <span>
                <b>{r.final_score ?? "—"} pts</b>
                <small>{r.coverage === 100 ? "All criteria" : r.coverage + "% assessed"}</small>
              </span>
              <ChevronRight size={17} />
            </button>
          ))}
          {shown.length > limit && (
            <button className="btn sm" onClick={() => setLimit(limit + 12)}>
              Show more applicants
            </button>
          )}
        </div>
      ) : (
        <Empty
          title={rows.length ? "No applicants match the filters" : "No applications to rank"}
          text={
            rows.length
              ? "Try another name or include provisional scores."
              : "Candidates appear here once they apply."
          }
        />
      )}
      {person && <Breakdown person={person} close={() => setPerson(null)} go={go} />}
    </section>
  );
}

export default function Analytics({ go, notify, params, user }: PageProps) {
  const [job, setJob] = useState(Number(params.job_id) || 0);
  const [exporting, setExporting] = useState(false);
  const [allSkills, setAllSkills] = useState(false);
  const query = job ? "?job_id=" + job : "";
  const { data, loading, error, reload } = useApi<Row>("/api/analytics" + query);
  const k = data?.kpis;
  async function save() {
    setExporting(true);
    try {
      await download("/api/analytics/rankings.csv" + query, "rankings-" + (job || "all-jobs") + ".csv");
      notify("Downloaded all rankings for the selected job scope.");
    } catch (e) {
      notify((e as Error).message, "error");
    } finally {
      setExporting(false);
    }
  }
  return (
    <div className="ins-page stack">
      <PageTitle
        title="Hiring analytics"
        subtitle={
          user.role === "recruiter"
            ? "Your postings and their applicants"
            : "All recruiters and postings"
        }
        action={
          <div className="row">
            <button
              className="icon-btn"
              aria-label="Refresh analytics"
              title="Refresh analytics"
              onClick={reload}
            >
              <RefreshCw size={17} />
            </button>
            <button
              className="btn primary"
              disabled={exporting || !data?.rankings.length}
              onClick={save}
            >
              <Download /> {exporting ? "Preparing…" : "Export rankings CSV"}
            </button>
          </div>
        }
      />
      {loading ? (
        <Loading />
      ) : error ? (
        <>
          <ErrorBox message={error} />
          {!!job && (
            <button className="btn" onClick={() => setJob(0)}>
              View all postings
            </button>
          )}
        </>
      ) : (
        data &&
        k && (
          <>
            <div className="between ins-filter">
              <label>
                <SlidersHorizontal size={17} /> <span>Job posting</span>
                <select
                  aria-label="Job posting"
                  value={job}
                  onChange={(e) => setJob(Number(e.target.value))}
                >
                  <option value={0}>All postings</option>
                  {data.jobs.map((j: Row) => (
                    <option key={j.job_id} value={j.job_id}>
                      {j.title} · {j.company} · #{j.job_id}
                    </option>
                  ))}
                </select>
              </label>
              <button className="text-btn" onClick={() => go("applications", { job_id: job })}>
                Review applications <ArrowUpRight />
              </button>
            </div>
            <div className="ins-kpis">
              {[
                ["Applications", k.applications],
                ["Shortlisted", k.shortlisted],
                ["Rejected", k.rejected],
                ["Active openings", k.active_jobs],
                ["Match accuracy*", pct(k.match_accuracy)],
                ["Hiring success", pct(k.hiring_success_rate)],
              ].map(([title, value]) => (
                <div key={title}>
                  <span>{title}</span>
                  <strong>{value}</strong>
                </div>
              ))}
            </div>
            <div className="ins-grid">
              <section className="card stack">
                <div>
                  <h2>Hiring funnel</h2>
                  <p className="muted small">
                    Current stage or later · {k.hired} hired · {k.withdrawn} withdrawn
                  </p>
                </div>
                {k.applications ? (
                  <Bars rows={data.funnel} max={k.applications} funnel />
                ) : (
                  <Empty title="No applications yet" text="The funnel fills as applicants progress." />
                )}
                <p className="muted small">
                  Shortlisted starts at screening. Selected includes offers and hires. Hiring success is
                  hires divided by applications.
                </p>
              </section>
              <Sources rows={data.sources} total={k.applications} />
            </div>
            <section className="card stack">
              <div className="between">
                <div>
                  <h2>Skills in demand</h2>
                  <p className="muted small">Active postings requiring each skill</p>
                </div>
                {data.skills.length > 6 && (
                  <button className="text-btn" onClick={() => setAllSkills((v) => !v)}>
                    {allSkills ? "Show top six" : "All " + data.skills.length + " skills"}
                  </button>
                )}
              </div>
              {data.skills.length ? (
                <Bars
                  rows={allSkills ? data.skills : data.skills.slice(0, 6)}
                  max={data.skills[0].count}
                />
              ) : (
                <Empty
                  title="No required skills listed"
                  text="Add required skills to active postings to see demand."
                />
              )}
            </section>
            <p className="muted small">
              * Match accuracy is a proxy for agreement with staff decisions. A saved match of{" "}
              {k.match_threshold}% or higher predicts shortlisting.{" "}
              {k.match_sample
                ? "Compared with " +
                  k.match_sample +
                  " reviewed application" +
                  (k.match_sample === 1 ? "." : "s.")
                : "Waiting for saved matches and staff decisions."}
            </p>
            <Rankings key={job} rows={data.rankings} go={go} />
          </>
        )
      )}
    </div>
  );
}

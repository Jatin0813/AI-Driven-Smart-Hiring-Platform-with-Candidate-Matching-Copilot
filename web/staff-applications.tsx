"use client";

import { useState } from "react";
import { LearningPreview } from "./learning";
import {
  ArrowRight,
  ChevronRight,
  Columns3,
  GripVertical,
  List,
  RefreshCw,
  Send,
  Sparkles,
} from "lucide-react";
import { type PageProps, type Row, api, useApi } from "./api";
import { Badge, Empty, ErrorBox, Meter, Modal, PageTitle } from "./ui";
import {
  Avatar,
  Find,
  Profile,
  Skills,
  State,
  Status,
  date,
  matches,
  text,
  useAction,
} from "./staff-core";

const stages = ["applied", "screened", "interview", "offered", "hired", "rejected", "withdrawn"];
const editable = stages.slice(1, -1);

function Applicant(p: PageProps & { row: Row; proposed: string; close: () => void; saved: () => void }) {
  const item = p.row;
  const profile = useApi<Row[]>("/api/candidates?limit=500&job_id=" + item.job_id);
  const person = profile.data?.find((c) => c.candidate_id === item.candidate_id);
  const a = useAction(p);
  return (
    <Modal
      title="Review application"
      onClose={() => {
        if (!a.busy) p.close();
      }}
    >
      <div className="stack">
        <div className="between">
          <h3>
            {item.candidate_name} · #{item.candidate_id}
          </h3>
          <Status value={item.status} />
        </div>
        <div>
          <strong>{item.job_title}</strong>
          <p className="small muted">
            {item.company} · Applied {date(item.created_at)}
          </p>
          <p className="small muted">{item.candidate_email}</p>
        </div>
        {item.cover_letter && (
          <div className="sf-note">
            <h4>Candidate note</h4>
            <p className="sf-text">{item.cover_letter}</p>
          </div>
        )}
        {person && (
          <details className="sf-details">
            <summary>Submitted profile</summary>
            <Profile person={person} />
          </details>
        )}
        <ErrorBox message={profile.error} />
        {item.status === "withdrawn" ? (
          <p className="notice">The candidate withdrew this application.</p>
        ) : (
          <form
            className="stack"
            onSubmit={(e) => {
              e.preventDefault();
              const data = Object.fromEntries(new FormData(e.currentTarget));
              a.run(async () => {
                await api("/api/applications/" + item.application_id, "PATCH", data);
                p.saved();
                return "Application updated to " + String(data.status) + ".";
              });
            }}
          >
            <label className="field">
              Application stage
              <select
                required
                name="status"
                defaultValue={p.proposed || (editable.includes(item.status) ? item.status : "")}
              >
                <option value="" disabled>
                  Choose the next stage
                </option>
                {editable.map((s) => (
                  <option key={s} value={s}>
                    {text(s)}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              Note for the candidate
              <textarea
                name="reviewer_notes"
                maxLength={4000}
                defaultValue={item.reviewer_notes || ""}
                rows={3}
              />
            </label>
            <p className="muted small">
              The candidate will see the saved stage and note. Assign interviews separately in Interview
              studio.
            </p>
            {a.alert}
            <div className="between">
              <button
                type="button"
                disabled={a.busy}
                className="btn"
                onClick={() => p.go("studio", { candidate_id: item.candidate_id })}
              >
                Interview studio <ArrowRight size={16} />
              </button>
              <button className="btn primary" disabled={a.busy}>
                {a.busy ? "Saving…" : "Save update"}
              </button>
            </div>
          </form>
        )}
      </div>
    </Modal>
  );
}

export function Applications(p: PageProps) {
  const inbox = useApi<Row[]>("/api/applications");
  const [filters, setFilters] = useState<string[]>([]);
  const [search, setSearch] = useState("");
  const [jobId, setJobId] = useState(Number(p.params.job_id) || 0);
  const [board, setBoard] = useState(
    () => typeof window === "undefined" || !window.matchMedia("(max-width: 700px)").matches,
  );
  const [select, setSelect] = useState({ id: Number(p.params.application_id) || 0, next: "" });
  const [moving, setMoving] = useState(0);
  const [over, setOver] = useState("");
  const jobs = useApi<Row[]>("/api/jobs");
  const all = inbox.data || [];
  const selected = all.find((r) => r.application_id === select.id);
  const open = (id: number, next = "") => setSelect({ id, next });
  const visible = all.filter(
    (r) =>
      (!jobId || r.job_id === jobId) &&
      matches(search, r.candidate_name, r.candidate_email, r.job_title, r.company),
  );
  const list = visible.filter((r) => !filters.length || filters.includes(r.status));
  const lanes = filters.length
    ? stages.filter((s) => filters.includes(s))
    : stages.filter((s) => s !== "withdrawn" || visible.some((r) => r.status === s));
  const drag = all.find((r) => r.application_id === moving);
  function finish() {
    setMoving(0);
    setOver("");
  }
  return (
    <>
      <PageTitle
        title="Applicant inbox"
        subtitle="Review each submitted profile and share progress with the candidate."
        action={
          <div className="sf-tabs">
            <button aria-pressed={board} onClick={() => setBoard(true)}>
              <Columns3 size={16} />
              Board
            </button>
            <button aria-pressed={!board} onClick={() => setBoard(false)}>
              <List size={16} />
              List
            </button>
          </div>
        }
      />
      <State sources={[inbox, jobs]}>
        <div className="between">
          <Find label="Search candidates and jobs" query={search} set={setSearch} />
          <select
            aria-label="Filter by job"
            className="sf-select"
            value={jobId}
            onChange={(e) => setJobId(Number(e.target.value))}
          >
            <option value={0}>All jobs</option>
            {jobs.data?.map((j) => (
              <option key={j.job_id} value={j.job_id}>
                {j.title} · #{j.job_id}
              </option>
            ))}
          </select>
        </div>
        <div className="sf-filters" role="group" aria-label="Application stages">
          <button aria-pressed={!filters.length} onClick={() => setFilters([])}>
            All {visible.length}
          </button>
          {stages.map((s) => (
            <button
              key={s}
              aria-pressed={filters.includes(s)}
              onClick={() =>
                setFilters(filters.includes(s) ? filters.filter((f) => f !== s) : [...filters, s])
              }
            >
              {text(s)} {visible.filter((r) => r.status === s).length}
            </button>
          ))}
        </div>
        {!list.length ? (
          <Empty
            title={all.length ? "No results" : "No applications yet"}
            text={
              all.length
                ? "Change your search or selected stages."
                : "New applications will appear here."
            }
          />
        ) : board ? (
          <>
            <p className="small muted">
              Drag a card to a stage or open it to choose one. Changes take effect after you save.
            </p>
            <div className="sf-board" role="region" aria-label="Application pipeline" tabIndex={0}>
              {lanes.map((lane) => {
                const rows = list.filter((r) => r.status === lane);
                const canDrop = drag && drag.status !== lane && editable.includes(lane);
                return (
                  <section
                    key={lane}
                    className={
                      "sf-lane" + (over === lane ? " sf-over" : "") + (canDrop ? " sf-target" : "")
                    }
                    onDragOver={(e) => {
                      if (canDrop) {
                        e.preventDefault();
                        e.dataTransfer.dropEffect = "move";
                        setOver(lane);
                      }
                    }}
                    onDragLeave={(e) => {
                      if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setOver("");
                    }}
                    onDrop={(e) => {
                      e.preventDefault();
                      if (canDrop) open(moving, lane);
                      finish();
                    }}
                  >
                    <div className="between">
                      <Status value={lane} />
                      <span className="small muted">{rows.length}</span>
                    </div>
                    {rows.map((r) => (
                      <button
                        className="sf-tile"
                        key={r.application_id}
                        draggable={lane !== "withdrawn"}
                        onDragStart={(e) => {
                          e.dataTransfer.setData("text/plain", String(r.application_id));
                          e.dataTransfer.effectAllowed = "move";
                          setMoving(r.application_id);
                        }}
                        onDragEnd={finish}
                        onClick={() => open(r.application_id)}
                      >
                        <span className="between">
                          <Avatar name={r.candidate_name} />
                          {lane !== "withdrawn" && <GripVertical size={16} />}
                        </span>
                        <strong>{r.candidate_name || "Profile #" + r.candidate_id}</strong>
                        <span className="muted small">{r.job_title}</span>
                        <span className="between sf-foot small">
                          {date(r.created_at)}
                          <ChevronRight size={14} />
                        </span>
                      </button>
                    ))}
                    {!rows.length && (
                      <div className="sf-placeholder small muted">
                        {canDrop ? "Drop to review" : "No applications"}
                      </div>
                    )}
                  </section>
                );
              })}
            </div>
          </>
        ) : (
          <div className="card sf-list">
            {list.map((r) => (
              <button key={r.application_id} className="sf-line" onClick={() => open(r.application_id)}>
                <Avatar name={r.candidate_name} />
                <span className="sf-grow">
                  <strong>{r.candidate_name}</strong>
                  <span className="muted small">{r.candidate_email}</span>
                </span>
                <span className="sf-grow">
                  <strong>{r.job_title}</strong>
                  <span className="muted small">{date(r.created_at)}</span>
                </span>
                <Status value={r.status} />
                <ChevronRight size={17} />
              </button>
            ))}
          </div>
        )}
      </State>
      {selected && (
        <Applicant
          {...p}
          row={selected}
          proposed={select.next}
          close={() => open(0)}
          saved={() => {
            open(0);
            setFilters([]);
            inbox.reload();
            p.refresh();
          }}
        />
      )}
    </>
  );
}

function Comparison(
  p: PageProps & { record: Row; person?: Row; external: boolean; reload: () => void },
) {
  const m = p.record,
    c = p.person;
  const a = useAction(p);
  const [send, setSend] = useState(false);
  const [showPlan, setShowPlan] = useState(false);
  const score = m.explanation?.weighted_score ?? m.score;
  return (
    <div className="card stack">
      <div className="between">
        <div className="row">
          <Avatar name={c?.name || m.candidate_name} />
          <div>
            <h3>{c?.name || m.candidate_name || "Profile #" + m.candidate_id}</h3>
            <p className="small muted">{c?.email}</p>
          </div>
        </div>
        <div className="sf-score">
          <strong>{score}%</strong>
          <Meter value={score} />
        </div>
      </div>
      <div className="grid2">
        <div>
          <h4>Matched skills</h4>
          <Skills items={m.matched_skills} />
        </div>
        <div>
          <h4>Required skill gaps</h4>
          <Skills items={m.missing_skills} gap />
        </div>
      </div>
      <details className="sf-details" onToggle={(e) => setShowPlan(e.currentTarget.open)}>
        <summary>Score breakdown & learning suggestions</summary>
        <div className="stack">
          {m.explanation?.components?.length ? (
            m.explanation.components.map((part: Row, i: number) => (
              <div key={i}>
                <div className="between small">
                  <strong>{part.Criterion}</strong>
                  <span>
                    {part["Score (%)"]}% · Weight {part["Weight (%)"]}%
                  </span>
                </div>
                <Meter value={Number(part["Score (%)"])} />
              </div>
            ))
          ) : (
            <p className="muted">No component breakdown was saved.</p>
          )}
          {showPlan && <LearningPreview candidateId={m.candidate_id} jobId={m.job_id} />}
        </div>
      </details>
      {c && (
        <details className="sf-details">
          <summary>View profile</summary>
          <Profile person={c} />
        </details>
      )}
      <form
        className="sf-inline"
        onSubmit={(e) => {
          e.preventDefault();
          const stage = new FormData(e.currentTarget).get("stage");
          a.run(async () => {
            await api("/api/matches/" + m.match_id + "/stage", "PATCH", { stage });
            p.reload();
            return "Internal stage saved.";
          });
        }}
      >
        <label className="field sf-grow">
          Internal stage
          <select name="stage" defaultValue={m.stage || "matched"}>
            {["matched", "screened", "interview", "offered", "hired", "declined"].map((s) => (
              <option key={s} value={s}>
                {text(s)}
              </option>
            ))}
          </select>
        </label>
        <button className="btn" disabled={a.busy}>
          Save stage
        </button>
        <button
          className="btn"
          type="button"
          onClick={() => p.go("studio", { candidate_id: m.candidate_id })}
        >
          Interview studio <ArrowRight size={15} />
        </button>
      </form>
      <details className="sf-details">
        <summary>ATS transfer</summary>
        <div className="stack">
          {p.external && (
            <label className="sf-check">
              <input type="checkbox" checked={send} onChange={(e) => setSend(e.target.checked)} />I have
              permission to send the candidate’s name, email, profile ID, job and skills to the
              configured ATS.
            </label>
          )}
          {c && c.review_status !== "approved" && (
            <p className="small muted">A moderator must approve this profile before transfer.</p>
          )}
          <div>
            <button
              disabled={a.busy || !!(c && c.review_status !== "approved")}
              className="btn"
              onClick={() =>
                a.run(async () => {
                  const r = await api("/api/ats/sync", "POST", {
                    candidate_id: m.candidate_id,
                    job_id: m.job_id,
                    external_consent: send && p.external,
                  });
                  setSend(false);
                  return r.message;
                })
              }
            >
              <Send size={16} />
              {send && p.external ? "Send to configured ATS" : "Save to local simulated ATS"}
            </button>
          </div>
        </div>
      </details>
      {a.alert}
    </div>
  );
}

export function Matching(p: PageProps) {
  const jobs = useApi<Row[]>("/api/jobs"),
    settings = useApi<Row>("/api/integrations/status");
  const [selected, setSelected] = useState(Number(p.params.job_id) || 0);
  const [id, setId] = useState(Number(p.params.candidate_id) || 0);
  const active = jobs.data?.filter((r) => r.status === "active") || [];
  const job = active.find((j) => j.job_id === selected) || active[0];
  const people = useApi<Row[]>(job ? "/api/candidates?limit=500&job_id=" + job.job_id : null);
  const saved = useApi<Row[]>(job ? "/api/matches?job_id=" + job.job_id : null);
  const a = useAction(p);
  const selectedPerson = people.data?.find((c) => c.candidate_id === id);
  const score = (m: Row) => m.explanation?.weighted_score ?? m.score;
  const results = (saved.data || [])
    .filter((m) => !id || m.candidate_id === id)
    .sort((l, r) => score(r) - score(l));
  return (
    <>
      <PageTitle
        title="Candidates & matching"
        subtitle="Review the evidence behind each comparison. A person makes the hiring decision."
      />
      <State sources={[jobs, settings]}>
        {!job ? (
          <Empty
            title="No active jobs"
            text="Matching becomes available once a moderator approves a posting."
          />
        ) : (
          <div className="card stack">
            <div className="grid2">
              <label className="field">
                Approved job
                <select
                  disabled={a.busy}
                  value={job.job_id}
                  onChange={(e) => {
                    setSelected(Number(e.target.value));
                    setId(0);
                  }}
                >
                  {active.map((j) => (
                    <option key={j.job_id} value={j.job_id}>
                      {j.title} · #{j.job_id}
                    </option>
                  ))}
                </select>
              </label>
              <label className="field">
                Candidate
                <select
                  disabled={a.busy || people.loading}
                  value={id}
                  onChange={(e) => setId(Number(e.target.value))}
                >
                  <option value={0}>
                    {p.user.role === "hr_manager" ? "All profiles" : "All applicants"}
                  </option>
                  {id !== 0 && !selectedPerson && (
                    <option value={id} disabled>
                      Unavailable profile · #{id}
                    </option>
                  )}
                  {people.data?.map((c) => (
                    <option key={c.candidate_id} value={c.candidate_id}>
                      {c.name || "Candidate"} · #{c.candidate_id}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <div className="between">
              <Badge tone="blue">{people.data?.length || 0} eligible profiles</Badge>
              <button
                className="btn primary"
                disabled={!people.data?.length || a.busy || (!!id && !selectedPerson)}
                onClick={() =>
                  a.run(async () => {
                    const rows = await api<Row[]>("/api/match_candidates", "POST", {
                      job_id: job.job_id,
                      candidate_id: id || null,
                    });
                    saved.reload();
                    p.refresh();
                    return rows.length + " comparisons saved.";
                  })
                }
              >
                {a.busy ? <RefreshCw size={15} /> : <Sparkles size={15} />}
                {a.busy ? "Comparing…" : "Run comparison"}
              </button>
            </div>
            {a.alert}
          </div>
        )}
      </State>
      <State sources={[people, saved]}>
        {job &&
          !people.error &&
          !saved.error &&
          (!results.length ? (
            <Empty
              title="No saved matches"
              text={
                people.data?.length
                  ? "Run a comparison to see skill gaps and scoring criteria."
                  : "This job has no eligible profiles yet."
              }
            />
          ) : (
            results.map((r) => (
              <Comparison
                key={r.match_id}
                {...p}
                record={r}
                reload={saved.reload}
                person={people.data?.find((c) => c.candidate_id === r.candidate_id)}
                external={Boolean(settings.data?.ats_webhook_configured)}
              />
            ))
          ))}
      </State>
    </>
  );
}

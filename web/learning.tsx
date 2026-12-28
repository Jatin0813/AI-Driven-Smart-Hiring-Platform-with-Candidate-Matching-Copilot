"use client";

import { useState } from "react";
import {
  ArrowRight,
  ArrowUpRight,
  BookOpen,
  BriefcaseBusiness,
  CheckCircle2,
  ChevronDown,
  Circle,
  GraduationCap,
  ListChecks,
  Pencil,
  Sparkles,
  Target,
} from "lucide-react";
import { type PageProps, type Row, useApi } from "./api";
import { Badge, Empty, ErrorBox, Loading, Meter, PageTitle } from "./ui";

type Lesson = {
  skill: string;
  priority: "required" | "preferred";
  provider: string;
  course: string;
  url: string;
  kind: "guide" | "course" | "catalog";
  exercise: string;
  advice: string;
};

type Plan = {
  missing_skills: string[];
  matched_skills: string[];
  preferred_matched: string[];
  preferred_missing: string[];
  learning_plan: Lesson[];
};

function endpoint(candidateId: number, jobId: number) {
  return "/api/skill_gap?candidate_id=" + candidateId + "&job_id=" + jobId;
}

function Course({ item }: { item: Lesson }) {
  const kind = { course: "Course", guide: "Guide", catalog: "Course catalog" }[item.kind];
  return (
    <a
      className="lp-course"
      target="_blank"
      rel="noopener noreferrer"
      referrerPolicy="no-referrer"
      href={item.url}
    >
      <BookOpen size={19} />
      <span>
        <small>
          {item.provider} · {kind}
        </small>
        <b>{item.course}</b>
      </span>
      <ArrowUpRight size={18} aria-label="Opens in a new tab" />
    </a>
  );
}

export function LearningPreview({
  candidateId,
  jobId,
  openPlan,
}: {
  candidateId: number;
  jobId: number;
  openPlan?: () => void;
}) {
  const [open, setOpen] = useState(false);
  const { data, error, loading } = useApi<Plan>(
    open && candidateId && jobId ? endpoint(candidateId, jobId) : null,
  );
  const lessons = data?.learning_plan || [];
  if (!candidateId || !jobId) return null;
  return (
    <details className="lp-preview" onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary>
        <GraduationCap size={19} />
        Skill gaps & courses
        <ChevronDown size={16} />
      </summary>
      {loading ? (
        <Loading />
      ) : error ? (
        <ErrorBox message={error} />
      ) : (
        data && (
          <div className="stack">
            <p className="small muted">Based on the latest skills listed on profile #{candidateId}.</p>
            {!lessons.length && (
              <p>
                {data.matched_skills.length || data.preferred_matched.length
                  ? "All listed skills appear on this profile."
                  : "This role has no listed skills to compare."}
              </p>
            )}
            {lessons.map((item) => (
              <section key={item.skill}>
                <div className="between">
                  <strong>{item.skill}</strong>
                  <Badge tone={item.priority === "required" ? "gold" : "blue"}>
                    {item.priority === "required" ? "Required" : "Preferred"}
                  </Badge>
                </div>
                <Course item={item} />
                <p className="small">{item.exercise}</p>
              </section>
            ))}
            {openPlan && (
              <button type="button" className="btn sm" onClick={openPlan}>
                Open learning plan <ArrowRight size={15} />
              </button>
            )}
          </div>
        )
      )}
    </details>
  );
}

function readProgress(key: string): string[] {
  try {
    const list: unknown = JSON.parse(localStorage.getItem(key) || "[]");
    return Array.isArray(list) ? list.filter((v) => typeof v === "string") : [];
  } catch {
    return [];
  }
}

function Steps({
  data,
  storageKey,
  practice,
  edit,
}: {
  data: Plan;
  storageKey: string;
  practice: () => void;
  edit: () => void;
}) {
  const lessons = data.learning_plan;
  const [done, mark] = useState(() => readProgress(storageKey));
  const [temporary, setTemporary] = useState(false);
  const [filter, choose] = useState("All");
  const matched = data.matched_skills.length;
  const required = matched + data.missing_skills.length;
  const known = [...data.matched_skills, ...data.preferred_matched];
  const completed = lessons.filter((item) => done.includes(item.skill)).length;
  const next = lessons.find((item) => !done.includes(item.skill));
  const coverage = required ? Math.round((100 * matched) / required) : 0;
  const filtered = lessons.filter(
    (item) =>
      filter === "All" ||
      (filter === "Required" && item.priority === "required") ||
      (filter === "Preferred" && item.priority === "preferred") ||
      (filter === "To do" && !done.includes(item.skill)),
  );
  function toggle(skill: string) {
    const updated = done.includes(skill) ? done.filter((s) => s !== skill) : [...done, skill];
    mark(updated);
    try {
      localStorage.setItem(storageKey, JSON.stringify(updated));
      setTemporary(false);
    } catch {
      setTemporary(true);
    }
  }
  return (
    <>
      <section className="lp-overview">
        <div
          className="lp-ring"
          style={{ background: "conic-gradient(#f5d695 " + coverage + "%, #ffffff24 0)" }}
        >
          <b>{required ? coverage + "%" : "—"}</b>
        </div>
        <div className="lp-intro">
          <span className="lp-caption">Required skill coverage</span>
          <h2>
            {required
              ? matched + " of " + required + " skills on your profile"
              : "No required skills listed"}
          </h2>
          {next ? (
            <p>
              {next.priority === "required" ? "Start with " : "Explore the preferred skill "}
              <strong>{next.skill}</strong>.
            </p>
          ) : (
            <p>
              {lessons.length
                ? "All exercises marked complete. Add evidence to your profile when ready."
                : known.length
                  ? "Your profile covers the listed skills. Prepare an example for each one."
                  : "There are no skill requirements to compare for this role."}
            </p>
          )}
        </div>
        <div className="lp-total">
          <div className="between">
            <span>Exercises done</span>
            <b aria-live="polite">
              {completed} / {lessons.length}
            </b>
          </div>
          <Meter value={lessons.length ? (100 * completed) / lessons.length : 0} />
          <p>
            {temporary
              ? "Storage unavailable. Changes last until you leave this plan."
              : "Saved in this browser for this profile and job."}
          </p>
        </div>
      </section>
      {!!known.length && (
        <div className="chips lp-known">
          <CheckCircle2 size={17} />
          <strong>Already listed</strong>
          {known.map((skill) => (
            <Badge key={skill} tone="green">
              {skill}
            </Badge>
          ))}
        </div>
      )}
      {!!lessons.length && (
        <>
          <div className="between lp-heading">
            <h2>Recommended for you</h2>
            <div className="lp-filters" role="group" aria-label="Filter learning plan">
              {["All", "Required", "Preferred", "To do"].map((label) => (
                <button key={label} aria-pressed={filter === label} onClick={() => choose(label)}>
                  {label}
                </button>
              ))}
            </div>
          </div>
          <div className="grid2 lp-list">
            {filtered.map((item) => {
              const checked = done.includes(item.skill);
              return (
                <article key={item.skill} className="card stack lp-lesson">
                  <div className="between">
                    <h3>{item.skill}</h3>
                    <Badge tone={item.priority === "required" ? "gold" : "blue"}>
                      {item.priority === "required" ? "Required" : "Preferred"}
                    </Badge>
                  </div>
                  <p className="muted">{item.advice}</p>
                  <Course item={item} />
                  <div className="lp-exercise">
                    <Target size={18} />
                    <div>
                      <strong>Try it yourself</strong>
                      <p>{item.exercise}</p>
                    </div>
                  </div>
                  <button className="lp-check" aria-pressed={checked} onClick={() => toggle(item.skill)}>
                    {checked ? <CheckCircle2 size={18} /> : <Circle size={18} />}
                    {checked ? "Exercise completed" : "Mark exercise complete"}
                  </button>
                </article>
              );
            })}
          </div>
          {!filtered.length && (
            <div className="card between">
              <span>
                {filter === "To do" ? "All exercises marked complete." : "No gaps in this category."}
              </span>
              <button className="text-btn" onClick={() => choose("All")}>
                Show all
              </button>
            </div>
          )}
          <p className="small muted">
            External providers may require an account or payment. Exercise checkmarks only track your
            practice. They do not change your profile or job match score.
          </p>
        </>
      )}
      <div className="card between lp-actions">
        <div>
          <h3>Show what you know</h3>
          <p className="muted small">Practice an interview or add a project to your profile.</p>
        </div>
        <div className="row">
          <button className="btn" onClick={edit}>
            <Pencil size={16} />
            My profiles
          </button>
          <button className="btn primary" onClick={practice}>
            <ListChecks size={17} />
            Interview practice
          </button>
        </div>
      </div>
    </>
  );
}

export default function Learning({ user, go, params }: PageProps) {
  const profiles = useApi<Row[]>("/api/candidates?limit=500");
  const jobs = useApi<Row[]>("/api/jobs");
  const people = profiles.data || [],
    openings = jobs.data || [];
  const [chosen, select] = useState<number>(Number(params.candidate_id) || 0);
  const [role, selectJob] = useState<number>(Number(params.job_id) || 0);
  const profile = chosen
    ? people.find((p) => p.candidate_id === chosen)
    : people.length === 1
      ? people[0]
      : undefined;
  const job = role ? openings.find((j) => j.job_id === role) : openings[0];
  const candidateId = profile?.candidate_id || 0,
    jobId = job?.job_id || 0;
  const plan = useApi<Plan>(candidateId && jobId ? endpoint(candidateId, jobId) : null);
  const context = { candidate_id: candidateId, job_id: jobId };
  const key = [
    "rc.learn.v1",
    user.user_id,
    candidateId,
    profile?.created_at,
    jobId,
    job?.created_at,
  ].join(":");
  return (
    <div className="stack lp-page">
      <PageTitle
        title="Learning plan"
        subtitle="Compare your profile with a verified role and practice the skills it asks for."
        action={
          <button className="btn" onClick={() => go("jobs", { candidate_id: candidateId })}>
            <BriefcaseBusiness size={16} />
            Browse jobs
          </button>
        }
      />
      {profiles.loading || jobs.loading ? (
        <Loading />
      ) : profiles.error || jobs.error ? (
        <ErrorBox message={profiles.error || jobs.error} />
      ) : !people.length ? (
        <Empty
          title="Add a profile first"
          text="Upload your resume to see your skill gaps and recommended courses."
          action={
            <button className="btn primary" onClick={() => go("profile", { upload: true })}>
              Upload resume
            </button>
          }
        />
      ) : !openings.length ? (
        <Empty
          title="No verified roles yet"
          text="Learning plans are available when a job is approved."
          action={
            <button className="btn" onClick={() => go("practice")}>
              Interview practice
            </button>
          }
        />
      ) : (
        <>
          <div className="card grid2">
            <label className="field">
              Resume profile
              <select value={candidateId} onChange={(e) => select(Number(e.target.value))}>
                {!profile && (
                  <option disabled value={0}>
                    Choose a profile
                  </option>
                )}
                {people.map((p) => (
                  <option key={p.candidate_id} value={p.candidate_id}>
                    {p.name || "Profile"} · #{p.candidate_id}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              Target job
              <select value={jobId} onChange={(e) => selectJob(Number(e.target.value))}>
                {!job && (
                  <option disabled value={0}>
                    Choose an open job
                  </option>
                )}
                {openings.map((j) => (
                  <option key={j.job_id} value={j.job_id}>
                    {j.title} · {j.company} · #{j.job_id}
                  </option>
                ))}
              </select>
            </label>
          </div>
          {!candidateId || !jobId ? (
            <div className="notice row">
              <Sparkles size={18} />
              Choose a profile and an open job to see your plan.
            </div>
          ) : plan.loading ? (
            <Loading />
          ) : plan.error ? (
            <ErrorBox message={plan.error} />
          ) : (
            plan.data && (
              <Steps
                key={key}
                storageKey={key}
                data={plan.data}
                practice={() => go("practice", context)}
                edit={() => go("profile", { candidate_id: candidateId })}
              />
            )
          )}
        </>
      )}
    </div>
  );
}

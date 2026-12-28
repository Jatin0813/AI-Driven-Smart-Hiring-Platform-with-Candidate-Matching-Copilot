"use client";

import { useEffect, useState } from "react";
import {
  BookOpenCheck,
  ChartPie,
  FileSearch,
  GraduationCap,
  ListChecks,
  LogOut,
  Moon,
  Sun,
  BriefcaseBusiness,
  Search,
} from "lucide-react";
import { Brand, Badge, Loading, ErrorBox, PageTitle } from "./ui";
import type { Row, PageProps } from "./api";
import { samples } from "./sample";
import Candidate from "./candidate";
import Analytics from "./analytics";
import Learning from "./learning";
import SampleResume from "./sample-resume";

const pages: [string, string, typeof ChartPie][] = [
  ["resume", "Resume parsing", FileSearch],
  ["analytics", "Hiring analytics", ChartPie],
  ["applications", "Applications", ListChecks],
  ["jobs", "Job matches", BriefcaseBusiness],
  ["learning", "Learning plan", GraduationCap],
  ["practice", "Interview practice", BookOpenCheck],
];
function Roster({ data, props }: { data: Row; props: PageProps }) {
  const { page, params, go } = props;
  const roster = page === "applications",
    single = page === "profile";
  const [term, filter] = useState("");
  const [job, selectJob] = useState(Number(params.job_id) || 0);
  const [person, selectPerson] = useState(Number(params.candidate_id) || 1);
  const rows: Row[] = roster
    ? data.applications
    : single
      ? data.profiles.map((r: Row) => ({ ...r, job_id: job || 1 }))
      : data.jobs.map((j: Row) => ({ ...j, candidate_id: person }));
  const visible = rows
    .filter(
      (r) =>
        !roster ||
        ((!job || r.job_id === job) &&
          (!params.application_id ||
            r.application_id === params.application_id)),
    )
    .map((r) => ({
      ...r,
      profile: data.profiles.find(
        (p: Row) => p.candidate_id === r.candidate_id,
      ),
      job: data.jobs.find((j: Row) => j.job_id === r.job_id),
    }))
    .filter((r) =>
      (r.profile.name + " " + r.job.title + " " + r.profile.skills.join(" "))
        .toLowerCase()
        .includes(term.trim().toLowerCase()),
    );
  return (
    <div className="stack">
      <PageTitle
        title={
          single ? "Sample profiles" : roster ? "Applications" : "Job matches"
        }
        subtitle="Explore the skills behind each match using fictional applicants and openings."
        action={
          params.application_id ? (
            <button className="btn" onClick={() => go("applications")}>
              View all applications
            </button>
          ) : undefined
        }
      />
      {!params.application_id && (
        <div className="card grid2">
          <label className="field">
            Search by name, job or skill
            <input
              type="search"
              value={term}
              onChange={(e) => filter(e.target.value)}
              placeholder="Try Python or Anika"
            />
          </label>
          {roster || single ? (
            <label className="field">
              Target job
              <select
                value={job}
                onChange={(e) => selectJob(Number(e.target.value))}
              >
                {roster && <option value={0}>All jobs</option>}
                {data.jobs.map((j: Row) => (
                  <option value={j.job_id} key={j.job_id}>
                    {j.title}
                  </option>
                ))}
              </select>
            </label>
          ) : (
            <label className="field">
              Profile
              <select
                value={person}
                onChange={(e) => selectPerson(Number(e.target.value))}
              >
                {data.profiles.map((p: Row) => (
                  <option value={p.candidate_id} key={p.candidate_id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
      )}
      <div className="grid2">
        {visible.map((r: Row) => {
          const plan = data.plans[r.candidate_id + "-" + r.job_id];
          return (
            <article
              className="card stack"
              key={r.candidate_id + "-" + r.job_id}
            >
              <div className="between">
                <div>
                  <h2>{r.profile.name}</h2>
                  <p className="muted">
                    {r.profile.education} · {r.profile.experience_years} years
                  </p>
                </div>
                {roster && <Badge tone="blue">{r.status}</Badge>}
              </div>
              <div>
                <h3>{r.job.title}</h3>
                <p>
                  {r.job.company}
                  {roster ? " · " + r.source : ""}
                </p>
              </div>
              <div className="row">
                {r.profile.skills.map((s: string) => (
                  <Badge tone="blue" key={s}>
                    {s}
                  </Badge>
                ))}
              </div>
              <p>{plan.summary}</p>
              <div className="row">
                <button
                  className="btn primary"
                  onClick={() => go("learning", r)}
                >
                  View learning plan
                </button>
                <button className="btn" onClick={() => go("practice", r)}>
                  Practice
                </button>
              </div>
            </article>
          );
        })}
      </div>
      {!visible.length && (
        <div className="card">
          No matches. Change the role or clear your search.
        </div>
      )}
    </div>
  );
}

export default function Showcase({
  publicDemo,
  role,
  notify,
  close,
}: {
  publicDemo: boolean;
  role: number;
  notify: PageProps["notify"];
  close: () => void;
}) {
  const [data, set] = useState<Row | null>(null),
    [error, fail] = useState("");
  const [dark, toggle] = useState(false);
  const [route, change] = useState({
    page: ["learning", "analytics", "applications", "resume"][role],
    params: { candidate_id: 1 } as Row,
    seq: 0,
  });
  useEffect(() => {
    samples()
      .then(set)
      .catch((e) => fail(e.message));
  }, []);
  const go: PageProps["go"] = (page, params = {}) => {
    change((r) => ({ page, params, seq: r.seq + 1 }));
    window.scrollTo({ top: 0, behavior: "instant" });
  };
  const p: PageProps = {
    user: {
      user_id: "demo",
      role: role === 1 ? "recruiter" : role === 2 ? "hr_manager" : "candidate",
    },
    page: route.page,
    params: { ...route.params, showcase: true },
    notify,
    go,
    refresh: () => {},
  };
  return (
    <div
      className="workspace sample-space"
      data-theme={dark ? "dark" : "light"}
    >
      <header className="tour-nav">
        <div className="between">
          <Brand />
          <div className="row">
            <button
              className="icon-btn"
              aria-label="Switch theme"
              onClick={() => toggle(!dark)}
            >
              {dark ? <Sun /> : <Moon />}
            </button>
            <button className="btn" onClick={close}>
              <LogOut size={16} />
              Home
            </button>
          </div>
        </div>
        <nav aria-label="Demo pages">
          {pages
            .filter(([id]) => publicDemo || id !== "resume")
            .map(([id, label, Icon]) => (
              <button
                key={id}
                aria-current={id === p.page ? "page" : undefined}
                onClick={() =>
                  go(id, id === "learning" ? { candidate_id: 1 } : {})
                }
              >
                <Icon size={17} />
                {label}
              </button>
            ))}
        </nav>
      </header>
      <main key={route.seq} className="page stack">
        <div className="notice between">
          {publicDemo ? (
            <>
              <span>
                Interactive demo · All profiles and jobs are fictional. Your
                practice answers stay in this tab.
              </span>
              <a
                href="https://github.com/Jatin0813/AI-Driven-Smart-Hiring-Platform-with-Candidate-Matching-Copilot"
                target="_blank"
                rel="noreferrer"
              >
                View project
              </a>
            </>
          ) : (
            <>
              <span>
                Private demo · Fictional data. For uploads, voice screening and
                saved accounts, start the desktop launcher.
              </span>
              <a href="http://127.0.0.1:8501" target="_blank" rel="noreferrer">
                Open local app
              </a>
            </>
          )}
        </div>
        {error ? (
          <ErrorBox message={error} />
        ) : !data ? (
          <Loading />
        ) : p.page === "resume" && publicDemo ? (
          <SampleResume data={data} go={go} />
        ) : p.page === "learning" ? (
          <Learning {...p} />
        ) : p.page === "analytics" ? (
          <Analytics {...p} />
        ) : p.page === "practice" ? (
          <Candidate {...p} />
        ) : (
          <Roster props={p} data={data} />
        )}
      </main>
    </div>
  );
}

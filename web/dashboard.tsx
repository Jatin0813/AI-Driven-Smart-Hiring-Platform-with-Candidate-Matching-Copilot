"use client";
import { useEffect, useState } from "react";
import {
  ArrowRight,
  BriefcaseBusiness,
  FileUser,
  ClipboardCheck,
  Users,
  MessagesSquare,
  Upload,
  ChartNoAxesCombined,
  PanelsTopLeft,
  Plus,
  Clock,
  ArrowUpRight,
  FileText,
  UserCheck,
} from "lucide-react";
import { BarChart, Bar, XAxis, YAxis, ResponsiveContainer, Tooltip, CartesianGrid } from "recharts";
import { motion, useReducedMotion } from "motion/react";
import { Badge, Count, ErrorBox, Loading, PageTitle, Empty } from "./ui";
import { PageProps, Row, useApi } from "./api";
type Result = ReturnType<typeof useApi<Row>>;
function Pipeline({ data }: { data: Record<string, number> }) {
  const reduced = useReducedMotion();
  const [narrow, set] = useState(false);
  useEffect(() => {
    const adjust = () => set(innerWidth < 600);
    adjust();
    window.addEventListener("resize", adjust);
    return () => window.removeEventListener("resize", adjust);
  }, []);
  const values = Object.entries(data).map(([stage, count]) => ({ stage, count }));
  return (
    <div
      style={{ width: "100%", height: 222, minWidth: 0 }}
      aria-label={values.map((r) => r.stage + " " + r.count).join(", ")}
    >
      <ResponsiveContainer width="100%" height="100%" minWidth={0}>
        <BarChart data={values} margin={{ top: 10, right: 12, left: 0, bottom: narrow ? 43 : 0 }}>
          <CartesianGrid stroke="var(--line)" vertical={false} />
          <XAxis
            dataKey="stage"
            interval={0}
            angle={narrow ? -46 : 0}
            textAnchor={narrow ? "end" : "middle"}
            axisLine={false}
            tickLine={false}
            tick={{ fill: "var(--muted)", fontSize: 11 }}
          />
          <YAxis
            axisLine={false}
            width={28}
            tickLine={false}
            allowDecimals={false}
            tick={{ fill: "var(--muted)", fontSize: 12 }}
          />
          <Tooltip
            cursor={{ fill: "var(--soft)" }}
            contentStyle={{
              backgroundColor: "var(--paper)",
              border: "1px solid var(--line)",
              borderRadius: 12,
            }}
          />
          <Bar
            dataKey="count"
            name="Applications"
            fill="var(--blue)"
            radius={[6, 6, 0, 0]}
            maxBarSize={48}
            isAnimationActive={!reduced}
            animationDuration={700}
          />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
function tone(status: string) {
  return ["active", "offered", "hired", "completed", "approved"].includes(status)
    ? "green"
    : ["rejected", "withdrawn", "failed"].includes(status)
      ? "red"
      : ["applied", "interview", "screened"].includes(status)
        ? "blue"
        : "gold";
}
function HiringOverview({ go }: Pick<PageProps, "go">) {
  const summary = useApi<Row>("/api/analytics?summary_only=true");
  const k = summary.data?.kpis;
  const pct = (n: number | null) => (n == null ? "—" : n + "%");
  if (summary.error) return <ErrorBox message={summary.error} />;
  if (!k) return <Loading />;
  return (
    <section className="ins-dashboard" aria-label="Hiring outcomes">
      <div className="ins-snapshot">
        <div>
          <span>Shortlisted</span>
          <strong>{k.shortlisted}</strong>
        </div>
        <div>
          <span>Rejected</span>
          <strong>{k.rejected}</strong>
        </div>
        <div title="Agreement between saved matches and staff decisions">
          <span>Match accuracy*</span>
          <strong>{pct(k.match_accuracy)}</strong>
        </div>
        <div>
          <span>Hiring success</span>
          <strong>{pct(k.hiring_success_rate)}</strong>
        </div>
        <button className="btn" onClick={() => go("analytics")}>
          <ChartNoAxesCombined />
          View analytics
        </button>
      </div>
      <p className="small muted" style={{ marginTop: 6 }}>
        * Agreement with staff decisions · {k.match_sample} reviewed matches
      </p>
    </section>
  );
}
export default function Dashboard({
  user,
  go,
  metrics,
  sessions,
}: PageProps & { metrics: Result; sessions: Result }) {
  const candidate = user.role === "candidate",
    mod = user.role === "hr_manager";
  const data = metrics.data;
  const apps = useApi<Row[]>("/api/applications"),
    jobs = useApi<Row[]>(candidate ? "/api/jobs" : null);
  const interviews: Row[] = sessions.data?.items || [];
  const active = interviews.filter((x) => x.status !== "completed");
  const completed = interviews.filter((x) => x.status === "completed");
  const open = () =>
    mod ? go("approvals") : candidate ? go("profile", { upload: true }) : go("jobs", { create: true });
  const openStudio = () =>
    go(
      "studio",
      candidate
        ? active[0]
          ? { session_id: active[0].session_id }
          : {}
        : { tab: "overview", start: true },
    );
  const name = user.full_name.trim().split(/\s+/)[0];
  if (metrics.error) return <ErrorBox message={metrics.error} />;
  if (!data) return <Loading />;
  const stats: { name: string; value: number; page: string; icon: typeof Users }[] = candidate
    ? [
        { name: "Resume profiles", value: data.candidates, page: "profile", icon: FileUser },
        { name: "Open jobs", value: data.jobs_open, page: "jobs", icon: BriefcaseBusiness },
        { name: "Applications", value: data.applications, page: "applications", icon: PanelsTopLeft },
        { name: "Interviews", value: sessions.data?.total || 0, page: "studio", icon: MessagesSquare },
      ]
    : [
        {
          name: mod ? "Pending approvals" : "Applicants",
          value: mod ? data.pending_approvals : data.candidates,
          page: mod ? "approvals" : "applications",
          icon: mod ? ClipboardCheck : Users,
        },
        { name: "Active jobs", value: data.active_jobs, page: "jobs", icon: BriefcaseBusiness },
        { name: "Applications", value: data.applications, page: "applications", icon: PanelsTopLeft },
        { name: "Interviews", value: sessions.data?.total || 0, page: "studio", icon: MessagesSquare },
      ];
  return (
    <div className="stack dash">
      <PageTitle
        title={"Welcome, " + name}
        subtitle={new Date().toLocaleDateString("en-IN", {
          weekday: "long",
          day: "numeric",
          month: "long",
          year: "numeric",
        })}
        action={
          <button className="btn primary" onClick={open}>
            {mod ? <ClipboardCheck /> : candidate ? <Upload /> : <Plus />}
            {mod ? "Review job postings" : candidate ? "Upload resume" : "Post a job"}
          </button>
        }
      />
      <div className="grid4">
        {stats.map(({ name, page, value, icon: Icon }, i) => (
          <motion.button
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.06 * i }}
            key={name}
            onClick={() => go(page)}
            className="card stat"
          >
            <div className="between">
              <span className={"stat-icon i" + i}>
                <Icon size={21} />
              </span>
              <ArrowUpRight size={17} />
            </div>
            <strong>
              <Count value={value} />
            </strong>
            <span className="muted">{name}</span>
          </motion.button>
        ))}
      </div>
      <ErrorBox message={apps.error || jobs.error || sessions.error} />
      {!candidate && <HiringOverview go={go} />}
      <div className="dash-grid">
        <div className="stack">
          {!candidate && (
            <section className="card stack">
              <div className="between">
                <h2>Application pipeline</h2>
                <button className="text-btn" onClick={() => go("applications")}>
                  Open pipeline <ArrowRight />
                </button>
              </div>
              {data.applications ? (
                <Pipeline data={data.pipeline} />
              ) : (
                <Empty
                  title="No applications yet"
                  text="Applications for approved jobs will appear here."
                />
              )}
            </section>
          )}
          {candidate && (
            <section className="card">
              <div className="between">
                <h2>Verified jobs</h2>
                <button className="text-btn" onClick={() => go("jobs")}>
                  Browse jobs <ArrowRight />
                </button>
              </div>
              {jobs.loading ? (
                <Loading />
              ) : jobs.data?.length ? (
                jobs.data.slice(0, 4).map((j) => (
                  <button
                    className="dash-row"
                    key={j.job_id}
                    onClick={() => go("jobs", { job_id: j.job_id })}
                  >
                    <span className="stat-icon i0">
                      <BriefcaseBusiness size={20} />
                    </span>
                    <div>
                      <h3>{j.title}</h3>
                      <p>{[j.company, j.location].filter(Boolean).join(" · ")}</p>
                    </div>
                    <Badge tone="green">Verified</Badge>
                    <ArrowRight size={17} />
                  </button>
                ))
              ) : (
                <Empty
                  title="No openings right now"
                  text="New opportunities appear here after moderator approval."
                />
              )}
            </section>
          )}
          <section className="card">
            <div className="between">
              <h2>Recent applications</h2>
              <button className="text-btn" onClick={() => go("applications")}>
                View all <ArrowRight />
              </button>
            </div>
            {apps.loading ? (
              <Loading />
            ) : apps.data?.length ? (
              apps.data.slice(0, 4).map((a) => (
                <button
                  key={a.application_id}
                  className="dash-row"
                  onClick={() =>
                    go("applications", {
                      application_id: a.application_id,
                      ...(candidate ? { candidate_id: a.candidate_id } : {}),
                    })
                  }
                >
                  <span className="stat-icon i2">
                    <FileText size={20} />
                  </span>
                  <div>
                    <h3>{candidate ? a.job_title : a.candidate_name}</h3>
                    <p>{candidate ? a.company + " · " + a.candidate_name : a.job_title}</p>
                  </div>
                  <Badge tone={tone(a.status)}>{a.status.replaceAll("_", " ")}</Badge>
                </button>
              ))
            ) : (
              <Empty
                title="No applications yet"
                text={
                  candidate
                    ? "Choose a profile and explore verified openings."
                    : "Submitted applications will be listed here."
                }
              />
            )}
          </section>
        </div>
        <div className="stack">
          <section className="interview-feature">
            <div className="between">
              <span className="orb-small" />
              <span>
                {user.studio_evaluation_mode === "local"
                  ? "Local AI"
                  : user.studio_mode === "live"
                    ? "Live evaluation"
                    : "Simulated"}
              </span>
            </div>
            <h2>Interview studio</h2>
            <p>
              {candidate
                ? active.length
                  ? "Continue your assigned interview. Your submitted answers are saved."
                  : "Use an invitation code or open an assigned interview."
                : "Assign a role-specific interview and review answers with supporting evidence."}
            </p>
            <button className="btn gold" onClick={openStudio}>
              {candidate
                ? active.length
                  ? "Continue interview"
                  : "Open interviews"
                : "Start interview"}
              <ArrowRight />
            </button>
          </section>
          <section className="card stack">
            <h2>Next steps</h2>
            {candidate ? (
              <>
                <button className="dash-todo" onClick={() => (data.candidates ? go("profile") : open())}>
                  <FileUser />
                  {data.candidates ? "Check your resume profiles" : "Add your first resume"}
                  <ArrowRight />
                </button>
                <button className="dash-todo" onClick={() => go("practice")}>
                  <MessagesSquare />
                  Practice interview questions
                  <ArrowRight />
                </button>
              </>
            ) : (
              <>
                <button className="dash-todo" onClick={() => (mod ? go("approvals") : go("jobs"))}>
                  <Clock />
                  {data.pending_approvals} posting{data.pending_approvals === 1 ? "" : "s"} awaiting
                  review
                  <ArrowRight />
                </button>
                <button className="dash-todo" onClick={() => go("studio", { tab: "reports" })}>
                  <ClipboardCheck />
                  {completed.length} completed interview{completed.length === 1 ? "" : "s"}
                  <ArrowRight />
                </button>
                <button className="dash-todo" onClick={() => go(mod ? "reviews" : "matching")}>
                  <UserCheck />
                  {mod ? "Review candidate profiles" : "Compare applicants"}
                  <ArrowRight />
                </button>
              </>
            )}
          </section>
        </div>
      </div>
    </div>
  );
}

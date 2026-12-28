"use client";

import { useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  CircleAlert,
  ClipboardList,
  Database,
  FileCheck,
  KeyRound,
  LayoutDashboard,
  Link2,
  Plus,
  RefreshCw,
  Timer,
  UserPlus,
  Users,
} from "lucide-react";
import { api, useApi, type PageProps, type Row } from "./api";
import { Badge, Count, ErrorBox, Loading, PageTitle } from "./ui";
import {
  base,
  date,
  everyPage,
  label,
  message,
  Mode,
  Spin,
  State,
  useTask,
  type Context,
} from "./studio-core";
import { Claim, Session, SessionList } from "./studio-session";
import { Assign, People, Person, PersonForm } from "./studio-people";
import { Delivery, Report, Reports } from "./studio-reports";

const views = [
  { id: "overview", name: "Overview", icon: LayoutDashboard },
  { id: "candidates", name: "Candidates", icon: Users },
  { id: "reports", name: "Reports", icon: FileCheck },
  { id: "integrations", name: "Integrations", icon: Link2 },
];
const pending = [
  "failed",
  "awaiting_approval",
  "uncertain",
  "blocked",
  "needs_attention",
  "reconciliation_required",
];
function Overview({ ctx, add }: { ctx: Context; add: () => void }) {
  const attention = ctx.exports.filter((j) => pending.includes(j.state));
  const mode = ctx.user.studio_evaluation_mode || ctx.user.studio_mode;
  return (
    <div className="stack">
      <div className="grid4">
        {[
          { name: "Candidates", value: ctx.candidates.length, icon: Users },
          {
            name: "Open interviews",
            value: ctx.sessions.filter((s) => s.status !== "completed").length,
            icon: Timer,
          },
          { name: "Completed reports", value: ctx.reports.length, icon: ClipboardList },
          { name: "ATS needs attention", value: attention.length, icon: CircleAlert },
        ].map(({ name, value, icon: Icon }) => (
          <div className="card is-stat" key={name}>
            <Icon size={18} />
            <strong>
              <Count value={value} />
            </strong>
            <span className="muted small">{name}</span>
          </div>
        ))}
      </div>
      <section className="card stack">
        <div className="between">
          <div className="is-details">
            <h3>Recent interviews</h3>
            <p className="small muted">View saved questions, collect answers and review reports.</p>
          </div>
          <button className="btn sm" onClick={add}>
            <UserPlus size={15} />
            Add candidate
          </button>
        </div>
        <SessionList ctx={ctx} items={ctx.sessions} />
      </section>
      {attention.length > 0 && (
        <section className="card stack">
          <h3>Needs attention</h3>
          {attention.slice(0, 5).map((j) => (
            <div key={j.id} className="between is-minirow">
              <div className="is-details">
                <h4>
                  {label(j.provider)} ·{" "}
                  {ctx.reports.find((r) => r.report_id === j.report_id)?.candidate ||
                    j.external_application_id}
                </h4>
                <p className="muted small">
                  {j.last_error || "Check the report and linked application before approving delivery."}
                </p>
              </div>
              <div className="row">
                <State value={j.state} />
                <button className="btn sm" onClick={() => ctx.openReport(j.report_id)}>
                  Open report <ArrowRight size={14} />
                </button>
              </div>
            </div>
          ))}
        </section>
      )}
      {mode !== "demo" && ctx.sessions.some((s) => (s.evaluation_mode || s.mode) === "demo") && (
        <p className="small muted">
          Older interviews marked as simulated retain their original evaluation method.
        </p>
      )}
    </div>
  );
}

function Integrations({ ctx }: { ctx: Context }) {
  const providers = useApi<Row[]>(base + "/integrations");
  const activity = useApi<Row[]>(base + "/activity");
  const [filter, setFilter] = useState("");
  const [result, setResult] = useState<Row>({});
  const history = useRef<HTMLElement>(null);
  const task = useTask();
  async function act(provider: Row, action: string) {
    if (
      action === "sync" &&
      !window.confirm(
        provider.mode === "demo"
          ? "Import sample profiles and applications from the simulated " +
              provider.name +
              " connection into this workspace?"
          : "Import candidate and application records from " + provider.name + "?",
      )
    )
      return;
    await task.run(provider.provider + action, async () => {
      try {
        const record = await api(base + "/integrations/" + provider.provider + "/" + action, "POST", {
          mode: provider.mode,
        });
        setResult((prev) => ({
          ...prev,
          [provider.provider]: record.message || record.summary || "Completed",
        }));
        ctx.refresh();
      } finally {
        providers.reload();
        activity.reload();
      }
    });
  }
  const entries = activity.data?.filter((a) => !filter || a.provider === filter) || [];
  return (
    <div className="stack">
      <div className="between">
        <h3>Applicant tracking systems</h3>
        <button
          className="btn sm"
          onClick={() => {
            providers.reload();
            activity.reload();
            ctx.refresh();
          }}
        >
          <RefreshCw size={14} />
          Refresh activity
        </button>
      </div>
      {ctx.user.studio_mode === "demo" && (
        <div className="notice">
          ATS connections are simulated. Sync imports sample records into your workspace. No information
          goes to an employer.
        </div>
      )}
      {task.error && <ErrorBox message={task.error} />}
      {providers.error ? (
        <ErrorBox message={providers.error} />
      ) : !providers.data ? (
        <Loading />
      ) : (
        <div className="grid2">
          {providers.data.map((p) => {
            const name = p.provider,
              caps = p.capabilities || {};
            return (
              <article key={name} className="card stack">
                <div className="between">
                  <div className="row">
                    <Database size={19} />
                    <h3>{p.name}</h3>
                  </div>
                  <State value={p.status} />
                </div>
                <div className="is-details">
                  <p>{p.connection_status}</p>
                  <p className="small muted">
                    Last successful sync · {p.last_sync ? date(p.last_sync) : "Never"}
                  </p>
                </div>
                <details className="is-evidence">
                  <summary>Requirements and capabilities</summary>
                  <div className="stack small">
                    <span>
                      {p.configured ? "Configuration supplied" : "Configuration required"} ·{" "}
                      {label(p.mode)}
                    </span>
                    {[...(caps.requirements || []), ...(caps.notes || [])].map((detail, i) => (
                      <p key={i}>{detail}</p>
                    ))}
                    <div className="row">
                      {Object.entries(caps)
                        .filter(([, v]) => typeof v === "boolean")
                        .map(([k, v]) => (
                          <Badge key={k} tone={v ? "green" : "gray"}>
                            {label(k)} · {v ? "Yes" : "No"}
                          </Badge>
                        ))}
                    </div>
                  </div>
                </details>
                {result[name] && (
                  <p role="status" className="small">
                    {result[name]}
                  </p>
                )}
                <div className="row is-bottom">
                  <button className="btn sm" disabled={!!task.busy} onClick={() => act(p, "test")}>
                    {task.busy === name + "test" && <Spin />}Test connection
                  </button>
                  <button
                    className="btn sm primary"
                    disabled={
                      !!task.busy ||
                      (!p.configured && p.mode !== "demo") ||
                      caps.list_candidates === false
                    }
                    onClick={() => act(p, "sync")}
                  >
                    {task.busy === name + "sync" ? <Spin /> : <RefreshCw size={14} />}Sync now
                  </button>
                  <button
                    className="btn sm ghost"
                    onClick={() => {
                      setFilter(name);
                      history.current?.scrollIntoView({ block: "center" });
                    }}
                  >
                    View activity
                  </button>
                </div>
              </article>
            );
          })}
        </div>
      )}
      <section ref={history} className="card stack">
        <div className="between is-compact">
          <h3>Sync activity</h3>
          <select
            aria-label="Activity provider"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
          >
            <option value="">All providers</option>
            {providers.data?.map((p) => (
              <option key={p.provider} value={p.provider}>
                {p.name}
              </option>
            ))}
          </select>
        </div>
        {activity.error ? (
          <ErrorBox message={activity.error} />
        ) : !activity.data ? (
          <Loading />
        ) : !entries.length ? (
          <p className="small muted">Test a connection or sync candidates to see provider activity.</p>
        ) : (
          entries.slice(0, 30).map((a) => (
            <details key={a.id} className="is-evidence">
              <summary>
                {label(a.provider)} · {label(a.direction)} · {label(a.status)} · {date(a.created_at)}
              </summary>
              <div className="is-details">
                <p>{a.summary}</p>
                <p className="small muted">
                  {a.created_count} created · {a.updated_count} updated · {a.skipped_count} skipped ·{" "}
                  {a.failed_count} failed · {label(a.mode)}
                </p>
                {a.error && <ErrorBox message={a.error} />}
              </div>
            </details>
          ))
        )}
      </section>
      <section className="card stack">
        <h3>ATS delivery queue</h3>
        {!ctx.exports.length ? (
          <p className="small muted">Completed interviews linked to ATS applications appear here.</p>
        ) : (
          ctx.exports.map((j) => (
            <details className="is-evidence" key={j.id}>
              <summary>
                {label(j.provider)} · {label(j.state)} · Application{" "}
                {j.external_application_id || j.application_id}
              </summary>
              <Delivery job={j} ctx={ctx} />
            </details>
          ))
        )}
      </section>
    </div>
  );
}

type Data = Pick<Context, "sessions" | "candidates" | "reports" | "exports">;
export default function Studio(props: PageProps) {
  return <Workspace key={props.user.user_id} {...props} />;
}

function Workspace({ user, params, notify, refresh: refreshShell }: PageProps) {
  const staff = user.role === "recruiter" || user.role === "hr_manager";
  const [data, setData] = useState<Data>();
  const [error, setError] = useState("");
  const [refreshing, setRefreshing] = useState(false);
  const [version, setVersion] = useState(0);
  const [tab, setTab] = useState<string>(
    views.some((v) => v.id === params.tab) ? params.tab : "overview",
  );
  const [candidate, setCandidate] = useState(Number(params.candidate_id) || 0);
  const [session, setSession] = useState<string>(params.session_id || "");
  const [report, setReport] = useState<string>(params.report_id || "");
  const [modal, setModal] = useState(params.start ? "assign" : "");
  const [assignId, setAssignId] = useState(Number(params.candidate_id) || 0);

  useEffect(() => {
    let active = true;
    setRefreshing(true);
    async function load() {
      const [sessions, candidates, reports, exports] = await Promise.all([
        everyPage("/sessions"),
        staff ? api<Row[]>(base + "/candidates") : [],
        staff ? everyPage("/reports") : [],
        staff ? api<Row[]>(base + "/exports") : [],
      ]);
      if (active) {
        setData({ sessions, candidates, reports, exports });
        setError("");
      }
    }
    load()
      .catch((e) => {
        if (active) setError(message(e));
      })
      .finally(() => {
        if (active) setRefreshing(false);
      });
    return () => {
      active = false;
    };
  }, [version, staff, user.user_id]);

  // Check only a pending queue, keeping the rest of the workspace stable while it settles.
  const pendingDelivery = data?.exports.some((j) =>
    ["pending", "processing", "in_progress"].includes(j.state),
  );
  useEffect(() => {
    if (!staff || !pendingDelivery) return;
    let active = true;
    const timer = setInterval(() => {
      if (document.hidden) return;
      api<Row[]>(base + "/exports")
        .then((exports) => {
          if (active) setData((old) => (old ? { ...old, exports } : old));
        })
        .catch(() => {});
    }, 6000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [staff, pendingDelivery, version]);

  function move(to: string) {
    setTab(to);
    setCandidate(0);
    setSession("");
    setReport("");
    setModal("");
    window.scrollTo(0, 0);
  }
  const refresh = () => {
    setVersion((v) => v + 1);
    refreshShell();
  };
  const ctx: Context = {
    candidates: [],
    reports: [],
    sessions: [],
    exports: [],
    ...data,
    user,
    staff,
    notify,
    refresh,
    openPerson: (id) => {
      move("candidates");
      setCandidate(id);
    },
    openSession: (id) => {
      setSession(id);
      setReport("");
      setModal("");
      window.scrollTo(0, 0);
    },
    openReport: (id) => {
      move("reports");
      setReport(id);
    },
    assign: (id) => {
      setAssignId(id || 0);
      setModal("assign");
    },
  };
  const close = () => setModal("");
  const add = () => setModal("add");
  const mode = user.studio_evaluation_mode || user.studio_mode;
  const showProfile = staff && candidate > 0 && !report && !session;
  const activeTab = report ? "reports" : showProfile ? "candidates" : tab;
  const assigned = [...ctx.sessions].sort(
    (a, b) => Number(a.status === "completed") - Number(b.status === "completed"),
  );
  return (
    <div className="studio-wrap stack">
      <PageTitle
        title="Interview studio"
        subtitle={
          session || report ? undefined : staff ? (
            <span className="row">
              <Mode value={mode} />
              {mode === "local"
                ? "New interviews run on this PC without API charges. ATS updates are simulated."
                : "Assign interviews, review evidence and track delivery."}
            </span>
          ) : (
            "Open an assigned interview or enter the code your recruiter shared."
          )
        }
        action={
          <div className="row">
            {(!session || error) && (
              <button className="btn" disabled={refreshing} onClick={refresh}>
                {refreshing ? <Spin /> : <RefreshCw size={15} />}Refresh
              </button>
            )}
            {!session &&
              !showProfile &&
              !report &&
              (staff ? (
                <button className="btn gold" disabled={!data} onClick={() => ctx.assign(candidate)}>
                  <Plus size={16} />
                  Start interview
                </button>
              ) : (
                <button className="btn primary" onClick={() => setModal("claim")}>
                  <KeyRound size={15} />
                  Enter invitation code
                </button>
              ))}
          </div>
        }
      />
      {staff && !session && (
        <nav className="is-nav" aria-label="Interview studio">
          {views.map(({ id, name, icon: Icon }) => (
            <button key={id} aria-pressed={activeTab === id} onClick={() => move(id)}>
              <Icon size={16} />
              {name}
            </button>
          ))}
        </nav>
      )}
      {error && <ErrorBox message={error} />}
      {!data ? (
        !error && <Loading />
      ) : session ? (
        <Session
          ctx={ctx}
          key={session}
          id={session}
          back={() => {
            setSession("");
            refresh();
          }}
        />
      ) : !staff ? (
        <section className="card stack">
          <h3>Assigned interviews</h3>
          <SessionList ctx={ctx} items={assigned} />
        </section>
      ) : report ? (
        <Report ctx={ctx} key={report} id={report} version={version} back={() => move("reports")} />
      ) : showProfile ? (
        refreshing ? (
          <Loading />
        ) : (
          <Person ctx={ctx} id={candidate} back={() => move("candidates")} />
        )
      ) : tab === "reports" ? (
        <Reports ctx={ctx} />
      ) : tab === "integrations" ? (
        <Integrations ctx={ctx} />
      ) : tab === "candidates" ? (
        <People ctx={ctx} add={add} />
      ) : (
        <Overview ctx={ctx} add={add} />
      )}
      {modal === "claim" && !staff && <Claim ctx={ctx} close={close} />}
      {modal === "add" && staff && <PersonForm ctx={ctx} close={close} />}
      {modal === "assign" && staff && data && <Assign ctx={ctx} id={assignId} close={close} add={add} />}
    </div>
  );
}

"use client";
import { useCallback, useEffect, useState, useRef } from "react";
import { AnimatePresence, MotionConfig, motion } from "motion/react";
import {
  Bell,
  BriefcaseBusiness,
  FileSearch,
  Home,
  Users,
  BookOpenCheck,
  MessageSquareText,
  ShieldCheck,
  PanelsTopLeft,
  ClipboardCheck,
  LogOut,
  PanelLeft,
  UserRound,
  UserRoundCheck,
  ListChecks,
  Sun,
  Moon,
  Trash2,
  ChartNoAxesCombined,
  X,
  ArrowRight,
  CheckCircle2,
  AlertCircle,
  Info,
  Clock,
  AlignLeft,
  Loader,
  Mic,
  GraduationCap,
  ChartPie,
  Search,
} from "lucide-react";
import dynamic from "next/dynamic";
import { api, Row, setToken, token, PageProps, useApi, runtime } from "../api";
import { Brand, Loading, ErrorBox, Modal } from "../ui";
import Welcome from "../welcome";
import Dashboard from "../dashboard";
const Candidate = dynamic(() => import("../candidate"), { loading: Loading });
const Staff = dynamic(() => import("../staff"), { loading: Loading });
const Studio = dynamic(() => import("../studio"), { loading: Loading });
const Learning = dynamic(() => import("../learning"), { loading: Loading });
const Analytics = dynamic(() => import("../analytics"), { loading: Loading });
const Voice = dynamic(() => import("../staff-screening"), { loading: Loading });
const Showcase = dynamic(() => import("../showcase"), { loading: Loading });
type Item = [string, string, typeof Home];
const dashboard: Item = ["dashboard", "Dashboard", Home],
  studio: Item = ["studio", "Interview studio", MessageSquareText],
  applications: Item = ["applications", "Applications", PanelsTopLeft];
const candidateNav: Item[] = [
  dashboard,
  ["profile", "My profiles", UserRound],
  ["jobs", "Job matches", BriefcaseBusiness],
  ["learning", "Learning plan", GraduationCap],
  ["applications", "My applications", ListChecks],
  studio,
  ["practice", "Interview practice", BookOpenCheck],
  ["voice", "Voice screening", Mic],
];
const staffNav: Item[] = [
  dashboard,
  ["jobs", "Job postings", BriefcaseBusiness],
  applications,
  ["matching", "Candidates & matching", Users],
  studio,
  ["screening", "Screening tools", FileSearch],
  ["analytics", "Hiring analytics", ChartPie],
  ["reports", "Hiring reports", ChartNoAxesCombined],
];
const modNav: Item[] = [
  dashboard,
  ["approvals", "Approval queue", ClipboardCheck],
  ["jobs", "Manage jobs", BriefcaseBusiness],
  ["reviews", "Candidate reviews", UserRoundCheck],
  ["matching", "Candidates & matching", Users],
  applications,
  studio,
  ["screening", "Screening tools", FileSearch],
  ["analytics", "Hiring analytics", ChartPie],
  ["reports", "Hiring reports", ChartNoAxesCombined],
  ["delete", "Data removal", Trash2],
];
function navigation(user: Row) {
  return user.role === "candidate" ? candidateNav : user.role === "recruiter" ? staffNav : modNav;
}
function FindPage({ items, go, close }: { items: Item[]; go: PageProps["go"]; close: () => void }) {
  const [term, setTerm] = useState("");
  const matches = items.filter(([id, label]) =>
    (
      id +
      " " +
      label +
      " " +
      (id === "learning"
        ? "skills courses"
        : id === "profile"
          ? "resume upload"
          : id === "screening"
            ? "voice audio"
            : "")
    )
      .toLowerCase()
      .includes(term.trim().toLowerCase()),
  );
  return (
    <Modal title="Find a page" onClose={close}>
      <div className="stack">
        <label className="field">
          Search this workspace
          <input
            autoFocus
            value={term}
            onChange={(e) => setTerm(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && matches.length) {
                e.preventDefault();
                go(matches[0][0]);
                close();
              }
            }}
            placeholder="Search by task or page name"
          />
        </label>
        <div className="switcher">
          {matches.map(([id, label, Icon]) => (
            <button
              key={id}
              onClick={() => {
                go(id);
                close();
              }}
            >
              <Icon size={18} />
              {label}
            </button>
          ))}
          {!matches.length && <p className="muted">No matching pages. Try a shorter search.</p>}
        </div>
      </div>
    </Modal>
  );
}
function Notifications({ user, go, close }: { user: Row; go: PageProps["go"]; close: () => void }) {
  const apps = useApi<Row[]>("/api/applications"),
    sessions = useApi<Row>("/api/studio/sessions?limit=6"),
    approvals = useApi<Row[]>(user.role !== "candidate" ? "/api/approvals" : null);
  const items = [
    ...(apps.data || []).map((r) => ({
      title: r.job_title + " · " + r.status.replaceAll("_", " "),
      label: user.role === "candidate" ? r.company : r.candidate_name,
      time: r.updated_at || r.created_at,
      page: "applications",
      params: { application_id: r.application_id },
    })),
    ...(sessions.data?.items || []).map((r: Row) => ({
      title: r.role + " · " + r.status.replaceAll("_", " "),
      label: "Interview studio",
      time: r.completed_at || r.created_at,
      page: "studio",
      params:
        r.report_id && user.role !== "candidate"
          ? { tab: "reports", report_id: r.report_id }
          : { session_id: r.session_id },
    })),
    ...(approvals.data || []).map((r) => ({
      title: "Job #" + r.entity_id + " · " + r.decision,
      label: "Posting review",
      time: r.created_at,
      page: user.role === "hr_manager" ? "approvals" : "jobs",
      params: { job_id: r.entity_id },
    })),
  ]
    .sort((a, b) => Date.parse(b.time) - Date.parse(a.time))
    .slice(0, 10);
  return (
    <>
      <button className="notify-cover" aria-label="Close notifications" onClick={close} />
      <motion.aside
        className="card notifications stack"
        aria-label="Notifications"
        initial={{ opacity: 0, y: -10 }}
        animate={{ opacity: 1, y: 0 }}
        exit={{ opacity: 0, y: -5 }}
      >
        <div className="between">
          <h2>Recent activity</h2>
          <button className="icon-btn" onClick={close} aria-label="Close">
            <X />
          </button>
        </div>
        {apps.loading || sessions.loading || approvals.loading ? (
          <Loading />
        ) : (
          <>
            <ErrorBox message={apps.error || sessions.error || approvals.error} />
            {items.length === 0 ? (
              <p className="muted">You’re all caught up.</p>
            ) : (
              items.map((item, i) => (
                <button className="notify-item" onClick={() => go(item.page, item.params)} key={i}>
                  <Clock size={17} />
                  <span>
                    <strong>{item.title}</strong>
                    <small>
                      {item.label} · {new Date(item.time).toLocaleDateString()}
                    </small>
                  </span>
                  <ArrowRight size={16} />
                </button>
              ))
            )}
          </>
        )}
      </motion.aside>
    </>
  );
}
function Workspace({
  user,
  logout,
  notify,
  demo,
}: {
  user: Row;
  logout: () => void;
  notify: PageProps["notify"];
  demo: boolean;
}) {
  const items = navigation(user);
  const [finder, find] = useState(false);
  const [route, setRoute] = useState({ page: "dashboard", params: {} as Row, seq: 0 });
  const [drawer, setDrawer] = useState(false),
    [slim, collapse] = useState(false),
    [alerts, show] = useState(false),
    [dark, toggle] = useState(false);
  const [version, change] = useState(0);
  const refresh = useCallback(() => change((n) => n + 1), []);
  const metrics = useApi<Row>("/api/dashboard"),
    sessions = useApi<Row>("/api/studio/sessions?limit=200");
  const page = route.page;
  useEffect(() => {
    toggle(localStorage.getItem("rc.theme") === "dark");
    collapse(localStorage.getItem("rc.compact") === "yes");
  }, []);
  const lastVersion = useRef(version);
  useEffect(() => {
    if (version !== lastVersion.current || (route.seq > 0 && page === "dashboard")) {
      metrics.reload();
      sessions.reload();
    }
    lastVersion.current = version;
  }, [page, route.seq, version, metrics.reload, sessions.reload]);
  const navigate = useCallback(
    (next: string, params: Row = {}, push = true) => {
      const page = navigation(user).some((i) => i[0] === next) ? next : "dashboard";
      if (push) history.pushState(null, "", "#" + page);
      setRoute((p) => ({ page, params, seq: p.seq + 1 }));
      window.scrollTo({ top: 0, behavior: "instant" });
      setDrawer(false);
      show(false);
    },
    [user],
  );
  useEffect(() => {
    const back = () => navigate(location.hash.slice(1), {}, false);
    if (location.hash) back();
    const key = (e: KeyboardEvent) => {
      if (
        (e.ctrlKey || e.metaKey) &&
        e.key.toLowerCase() === "k" &&
        !document.querySelector("dialog[open]")
      ) {
        e.preventDefault();
        show(false);
        find(true);
      }
      if (e.key === "Escape") {
        setDrawer(false);
        show(false);
      }
    };
    window.addEventListener("popstate", back);
    window.addEventListener("keydown", key);
    return () => {
      window.removeEventListener("popstate", back);
      window.removeEventListener("keydown", key);
    };
  }, [navigate]);
  const props: PageProps = { user, page, params: route.params, go: navigate, notify, refresh };
  const initials = user.full_name
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((x: string) => x[0])
    .join("")
    .toUpperCase();
  const label =
    user.role === "hr_manager" ? "Moderator" : user.role === "recruiter" ? "Recruiter" : "Candidate";
  const pending = user.role === "hr_manager" ? metrics.data?.pending_approvals : 0;
  const active = sessions.data?.items?.filter((x: Row) => x.status !== "completed").length;
  return (
    <div
      className={"workspace" + (slim ? " slim" : "") + (drawer ? " expanded" : "")}
      data-theme={dark ? "dark" : "light"}
    >
      {drawer && <button className="curtain" aria-label="Close menu" onClick={() => setDrawer(false)} />}
      <aside className="rail">
        <div className="rail-heading">
          <Brand />
          <button
            className="mobile-close icon-btn"
            aria-label="Close sidebar"
            onClick={() => setDrawer(false)}
          >
            <X />
          </button>
        </div>
        <div className="rail-label">{label} workspace</div>
        <nav aria-label="Main navigation">
          {items.map(([id, name, Icon]) => (
            <button
              key={id}
              data-page={id}
              aria-label={name}
              title={name}
              aria-current={page === id ? "page" : undefined}
              onClick={() => navigate(id)}
            >
              <Icon size={19} />
              <span>{name}</span>
              {id === "approvals" && pending > 0 && <b>{pending}</b>}
              {id === "studio" && active > 0 && <b>{active}</b>}
            </button>
          ))}
        </nav>
        <div className="rail-foot">
          <div className="user-info">
            <span className="avatar">{initials}</span>
            <div>
              <strong>{user.full_name}</strong>
              <small>{user.email}</small>
            </div>
          </div>
          <button onClick={logout} aria-label="Sign out" title="Sign out">
            <LogOut size={18} />
            <span>Sign out</span>
          </button>
        </div>
      </aside>
      <div className="work-area">
        <header className="work-header">
          <div className="row">
            <button
              className="icon-btn"
              aria-label="Toggle navigation"
              onClick={() => {
                if (innerWidth <= 880) setDrawer(!drawer);
                else {
                  localStorage.setItem("rc.compact", slim ? "no" : "yes");
                  collapse(!slim);
                }
              }}
            >
              <PanelLeft size={19} />
            </button>
            <span className="work-crumb">
              {label} <span>/</span>
            </span>
            <strong>{items.find((i) => i[0] === page)?.[1]}</strong>
          </div>
          <div className="row">
            <button
              className="icon-btn find-trigger"
              title="Find a page (Ctrl+K)"
              aria-label="Find a page"
              onClick={() => find(true)}
            >
              <Search size={17} />
              <kbd>Ctrl K</kbd>
            </button>
            <span className="project-indicator">
              <span />
              {demo ? "Sample project" : "My project"}
            </span>
            <button
              className="icon-btn"
              aria-label={dark ? "Light mode" : "Dark mode"}
              onClick={() => {
                toggle(!dark);
                localStorage.setItem("rc.theme", dark ? "light" : "dark");
              }}
            >
              {dark ? <Sun size={18} /> : <Moon size={18} />}
            </button>
            <button
              className="icon-btn"
              aria-label="Notifications"
              aria-expanded={alerts}
              onClick={() => show(!alerts)}
            >
              <Bell size={19} />
            </button>
            <span className="avatar top-avatar" title={user.full_name}>
              {initials}
            </span>
          </div>
          <AnimatePresence>
            {alerts && <Notifications user={user} go={navigate} close={() => show(false)} />}
          </AnimatePresence>
        </header>
        {finder && <FindPage items={items} go={navigate} close={() => find(false)} />}
        <motion.main
          key={route.seq}
          className="page"
          initial={{ opacity: 0.5, y: 7 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.19 }}
        >
          {page === "dashboard" ? (
            <Dashboard {...props} metrics={metrics} sessions={sessions} />
          ) : page === "studio" ? (
            <Studio {...props} />
          ) : page === "learning" ? (
            <Learning {...props} />
          ) : page === "analytics" ? (
            <Analytics {...props} />
          ) : page === "voice" ? (
            <Voice {...props} />
          ) : user.role === "candidate" ? (
            <Candidate {...props} />
          ) : (
            <Staff {...props} />
          )}
        </motion.main>
      </div>
    </div>
  );
}
export default function HomePage() {
  const [showcase, setShowcase] = useState(false);
  const [publicDemo, setPublicDemo] = useState(false);
  const [explore, setExplore] = useState<number | null>(null);
  const [demo, setDemo] = useState(false);
  useEffect(() => {
    runtime()
      .then((c) => {
        setDemo(c.demo);
        setShowcase(!!c.showcase);
        setPublicDemo(!!c.publicDemo);
      })
      .catch(() => note("Check that the launcher is running, then reload this page."))
      .finally(() => setConfigured(true));
  }, []);
  const [user, setUser] = useState<Row | null>(null),
    [configured, setConfigured] = useState(false),
    [init, setInit] = useState(true),
    [message, note] = useState("");
  const [toast, setToast] = useState<{ text: string; kind: string } | null>(null);
  const notify: PageProps["notify"] = useCallback(
    (text, kind = "success") => setToast({ text, kind }),
    [],
  );
  useEffect(() => {
    if (toast) {
      const t = setTimeout(() => setToast(null), toast.kind === "error" ? 6500 : 3700);
      return () => clearTimeout(t);
    }
  }, [toast]);
  useEffect(() => {
    let mounted = true;
    const expired = () => {
      setUser(null);
      note("Your session expired. Please sign in again.");
    };
    window.addEventListener("rc:expired", expired);
    if (token())
      api("/api/auth/me")
        .then((u) => {
          if (mounted) setUser(u);
        })
        .catch((e) => {
          if (mounted) note(e.message);
        })
        .finally(() => {
          if (mounted) setInit(false);
        });
    else setInit(false);
    return () => {
      mounted = false;
      window.removeEventListener("rc:expired", expired);
    };
  }, []);
  const login = (result: Row) => {
    setToken(result.access_token);
    history.replaceState(null, "", "#dashboard");
    setUser(result.user);
    note("");
    notify("Signed in as " + result.user.full_name);
  };
  async function signOut() {
    try {
      await api("/api/auth/logout", "POST");
    } catch {
      note("Signed out on this computer. The server could not be reached.");
    } finally {
      setToken();
      setUser(null);
      setToast(null);
      history.replaceState(null, "", location.pathname);
      window.scrollTo(0, 0);
    }
  }
  return (
    <MotionConfig reducedMotion="user">
      {init || !configured ? (
        <div className="initial">
          <Brand />
          <Loader className="spin" />
        </div>
      ) : showcase && explore !== null ? (
        <Showcase
          publicDemo={publicDemo}
          role={explore}
          close={() => {
            setExplore(null);
            window.scrollTo(0, 0);
          }}
          notify={notify}
        />
      ) : user ? (
        <Workspace demo={demo} user={user} logout={signOut} notify={notify} />
      ) : (
        <Welcome
          publicDemo={publicDemo}
          demo={demo}
          message={message}
          login={login}
          explore={
            showcase
              ? (i) => {
                  setExplore(i);
                  window.scrollTo(0, 0);
                }
              : undefined
          }
        />
      )}
      <AnimatePresence>
        {toast && (
          <motion.div
            className={"rc-toast " + toast.kind}
            role="status"
            initial={{ opacity: 0, y: 15 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 12 }}
          >
            {toast.kind === "error" ? (
              <AlertCircle />
            ) : toast.kind === "info" ? (
              <Info />
            ) : (
              <CheckCircle2 />
            )}
            {toast.text}
            <button aria-label="Dismiss message" onClick={() => setToast(null)}>
              <X size={17} />
            </button>
          </motion.div>
        )}
      </AnimatePresence>
    </MotionConfig>
  );
}

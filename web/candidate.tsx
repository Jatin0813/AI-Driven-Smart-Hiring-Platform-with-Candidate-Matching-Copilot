"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { motion, useReducedMotion } from "motion/react";
import {
  ArrowRight,
  Award,
  BadgeCheck,
  Bookmark,
  BookOpen,
  BriefcaseBusiness,
  Building2,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Circle,
  CircleDashed,
  CloudUpload,
  FileText,
  FolderKanban,
  GraduationCap,
  LoaderCircle,
  Mail,
  MapPin,
  ListChecks,
  Pencil,
  Phone,
  Plus,
  Search,
  Sparkles,
  UserRound,
  XCircle,
} from "lucide-react";
import { api, useApi, type Row, type PageProps } from "./api";
import { LearningPreview } from "./learning";
import { Badge, Empty, ErrorBox, Loading, Meter, Modal, PageTitle } from "./ui";

const PROFILES = "/api/candidates?limit=500";
const stageName = (v: string) => v?.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());
const tone = (v: string) => {
  if (["approved", "offered", "hired"].includes(v)) return "green";
  if (["withdrawn"].includes(v)) return "gray";
  if (["rejected", "needs_changes"].includes(v)) return "red";
  if (["interview", "pending_review"].includes(v)) return "gold";
  return "blue";
};
const label = (p: Row) => (p.name || "Unnamed profile") + " · #" + p.candidate_id;
const years = (n: number) => n + (n === 1 ? " year" : " years");
const initials = (n: string) =>
  (n || "Profile")
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((w) => w[0])
    .join("")
    .toUpperCase();
function date(value?: string) {
  if (!value) return "";
  const d = new Date(value);
  return Number.isNaN(+d)
    ? ""
    : d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}
function ProfilePicker({
  profiles,
  id,
  setId,
  placeholder,
  caption = "Profile",
  disabled = false,
}: {
  profiles: Row[];
  id: number;
  setId: (n: number) => void;
  placeholder?: string;
  caption?: string;
  disabled?: boolean;
}) {
  return (
    <label className="field cp-picker">
      {caption}
      <select value={id} onChange={(e) => setId(Number(e.target.value))} disabled={disabled}>
        {placeholder && <option value={0}>{placeholder}</option>}
        {profiles.map((p) => (
          <option key={p.candidate_id} value={p.candidate_id}>
            {label(p)}
          </option>
        ))}
      </select>
    </label>
  );
}

function Tags({ list, animated = false }: { list?: string[]; animated?: boolean }) {
  const reduced = useReducedMotion();
  if (!list?.length) return <span className="small muted">No skills listed</span>;
  return (
    <div className="chips cp-tags">
      {list.map((skill, i) => (
        <motion.span
          className="cp-chip"
          key={i}
          initial={animated && !reduced ? { opacity: 0, y: 6 } : false}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.22, delay: Math.min(i, 10) * 0.035 }}
        >
          {skill}
        </motion.span>
      ))}
    </div>
  );
}

function Upload({ onSaved, close }: { onSaved: (data: Row) => void; close: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [drag, setDrag] = useState(false);
  const [error, setError] = useState("");
  const picker = useRef<HTMLInputElement>(null);
  function choose(value?: File) {
    if (!value || busy) return;
    setFile(null);
    if (!/\.(pdf|docx)$/i.test(value.name)) return setError("Choose a PDF or DOCX resume.");
    if (!value.size || value.size > 10 * 1024 * 1024)
      return setError("Choose a nonempty resume up to 10 MB.");
    setError("");
    setFile(value);
  }
  async function upload() {
    if (!file || busy) return;
    const body = new FormData();
    body.append("file", file);
    setError("");
    setBusy(true);
    try {
      onSaved(await api("/api/upload_resume", "POST", body));
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }
  return (
    <Modal
      title="Upload your resume"
      onClose={() => {
        if (!busy) close();
      }}
    >
      <div className="stack" aria-busy={busy}>
        <p className="muted">
          Each upload creates a separate profile. Your previous profiles stay available.
        </p>
        <input
          type="file"
          hidden
          ref={picker}
          accept=".pdf,.docx"
          aria-label="Resume file"
          onChange={(e) => {
            choose(e.target.files?.[0]);
            e.target.value = "";
          }}
        />
        <button
          type="button"
          className={"cp-drop " + (drag ? "is-over " : "") + (busy ? "is-scanning" : "")}
          onClick={() => picker.current?.click()}
          disabled={busy}
          onDragOver={(e) => {
            e.preventDefault();
            setDrag(true);
          }}
          onDragLeave={() => setDrag(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDrag(false);
            choose(e.dataTransfer.files[0]);
          }}
        >
          <span className="cp-drop-icon">
            {file ? <FileText size={33} /> : <CloudUpload size={33} />}
          </span>
          <strong>{file ? file.name : "Drop your resume here or browse files"}</strong>
          <span className="muted small">
            {file
              ? (file.size / 1024).toFixed(0) + " KB" + (busy ? "" : " · Click to replace")
              : "PDF or DOCX · Up to 10 MB"}
          </span>
        </button>
        {busy && (
          <div role="status" className="notice row">
            <LoaderCircle className="cp-busy" size={18} />
            Extracting your profile and saving it…
          </div>
        )}
        {error && <ErrorBox message={error} />}
        <div className="cp-actions">
          <button className="btn" disabled={busy} onClick={close}>
            Cancel
          </button>
          <button className="btn primary" disabled={!file || busy} onClick={upload}>
            <Sparkles size={16} />
            {busy ? "Extracting…" : "Extract and save profile"}
          </button>
        </div>
      </div>
    </Modal>
  );
}

function Edit({
  profile,
  close,
  onSaved,
}: {
  profile: Row;
  close: () => void;
  onSaved: (p: Row) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const form = new FormData(event.currentTarget);
    const read = (key: string) => String(form.get(key) ?? "").trim();
    const list = (key: string, sep: RegExp) => {
      // Keep original item boundaries for imported text containing commas or line breaks.
      const original: string[] = profile[key] || [];
      const joined = original.join(key === "skills" ? ", " : "\n");
      const value = String(form.get(key) ?? "");
      if (value.replace(/\r\n?/g, "\n") === joined.replace(/\r\n?/g, "\n")) return original;
      return value
        .split(sep)
        .map((v) => v.trim())
        .filter(Boolean);
    };
    setBusy(true);
    setError("");
    try {
      const next = await api("/api/candidates/" + profile.candidate_id, "PUT", {
        name: read("name"),
        email: read("email"),
        phone: read("phone"),
        experience_years: read("years") === "" ? null : Number(read("years")),
        education: read("education"),
        experience: read("experience"),
        skills: list("skills", /[,\n]/),
        projects: list("projects", /\n/),
        certifications: list("certifications", /\n/),
        education_details: profile.education_details || [],
        extraction_report: profile.extraction_report || {},
      });
      onSaved(next);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }
  return (
    <Modal
      title={"Edit profile #" + profile.candidate_id}
      onClose={() => {
        if (!busy) close();
      }}
    >
      <form className="stack" onSubmit={save}>
        <p className="small muted">
          Saving your changes sends this profile back for review. Your login details stay the same.
        </p>
        <div className="grid2">
          <label className="field">
            Full name
            <input name="name" defaultValue={profile.name} />
          </label>
          <label className="field">
            Email address
            <input name="email" type="email" defaultValue={profile.email} />
          </label>
          <label className="field">
            Phone number
            <input type="tel" name="phone" defaultValue={profile.phone} />
          </label>
          <label className="field">
            Years of experience
            <input
              type="number"
              name="years"
              min="0"
              max="60"
              defaultValue={profile.experience_years ?? ""}
            />
          </label>
        </div>
        <label className="field">
          Education
          <textarea name="education" rows={3} defaultValue={profile.education} />
        </label>
        <label className="field">
          Experience
          <textarea name="experience" rows={3} defaultValue={profile.experience} />
        </label>
        <label className="field">
          Skills, separated by commas
          <textarea name="skills" rows={2} defaultValue={profile.skills?.join(", ")} />
        </label>
        <label className="field">
          Projects, one per line
          <textarea name="projects" rows={3} defaultValue={profile.projects?.join("\n")} />
        </label>
        <label className="field">
          Certifications, one per line
          <textarea name="certifications" rows={2} defaultValue={profile.certifications?.join("\n")} />
        </label>
        {error && <ErrorBox message={error} />}
        <div className="cp-actions">
          <button type="button" className="btn" onClick={close} disabled={busy}>
            Cancel
          </button>
          <button className="btn primary" disabled={busy}>
            {busy ? "Saving…" : "Save profile"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

function Profile({ params, go, notify, refresh }: PageProps) {
  const read = useApi<Row[]>(PROFILES);
  const [id, setId] = useState(Number(params.candidate_id) || 0);
  const [upload, setUpload] = useState(!!params.upload);
  const [editing, setEditing] = useState(false);
  const [changed, setChanged] = useState<Row | null>(null);
  const [fresh, setFresh] = useState(false);
  const profiles =
    changed && !read.data?.some((p) => p.candidate_id === changed.candidate_id)
      ? [changed, ...(read.data || [])]
      : read.data || [];
  const profile =
    changed?.candidate_id === id
      ? changed
      : id
        ? profiles.find((p) => p.candidate_id === id)
        : profiles[0];
  const required = ["name", "email", "phone", "education", "experience", "skills"];
  const missing = required.filter((key) =>
    key === "experience"
      ? !profile?.experience && profile?.experience_years == null
      : !profile?.[key]?.length,
  );
  const present = required.length - missing.length;
  const pct = Math.round((100 * present) / required.length);
  const report = profile?.extraction_report;
  function saved(data: Row) {
    setFresh(upload);
    setUpload(false);
    setEditing(false);
    setId(data.candidate_id);
    setChanged(data);
    read.reload();
    refresh();
    notify(upload ? "Resume saved. Check the extracted details." : "Profile saved and sent for review.");
  }
  const uploadBtn = (
    <button className="btn primary" onClick={() => setUpload(true)}>
      <Plus size={17} />
      Upload resume
    </button>
  );
  return (
    <>
      <PageTitle
        title="My profile"
        subtitle="Choose a resume and check what companies will see."
        action={uploadBtn}
      />
      {read.error && <ErrorBox message={read.error} />}
      {!profile ? (
        read.loading ? (
          <Loading />
        ) : (
          !read.error &&
          (profiles.length ? (
            <Empty
              title="This profile is unavailable"
              text="Choose one of your saved profiles instead."
              action={
                <button className="btn" onClick={() => setId(0)}>
                  Open my profiles
                </button>
              }
            />
          ) : (
            <Empty
              title="Build your first profile"
              text="Upload a PDF or DOCX resume to fill in your contact details, education and skills."
              action={uploadBtn}
            />
          ))
        )
      ) : (
        <>
          {fresh && (
            <div className="success row" role="status">
              <CheckCircle2 className="cp-pop" size={19} />
              Profile #{profile.candidate_id} created. Please review the fields below.
            </div>
          )}
          <div className="card between">
            <ProfilePicker
              profiles={profiles}
              id={profile.candidate_id}
              setId={(v) => {
                setId(v);
                setFresh(false);
              }}
              caption={"Resume profiles (" + profiles.length + ")"}
            />
            <div className="row">
              <button className="btn" onClick={() => setEditing(true)}>
                <Pencil size={16} />
                Edit profile
              </button>
              <button
                className="btn primary"
                onClick={() => go("jobs", { candidate_id: profile.candidate_id })}
              >
                Explore jobs <ArrowRight size={16} />
              </button>
            </div>
          </div>
          <div className="cp-profile" key={profile.candidate_id}>
            <div className="stack">
              <section className="card stack cp-identity">
                <div className="between">
                  <span className="cp-avatar">{initials(profile.name)}</span>
                  <Badge tone={tone(profile.review_status)}>{stageName(profile.review_status)}</Badge>
                </div>
                <div>
                  <h2>{profile.name || "Add your name"}</h2>
                  <p className="muted small">
                    Profile #{profile.candidate_id} · {date(profile.created_at)}
                  </p>
                </div>
                <div className="cp-contacts">
                  <span>
                    <Mail />
                    {profile.email || "Add an email address"}
                  </span>
                  <span>
                    <Phone />
                    {profile.phone || "Add a phone number"}
                  </span>
                  <span>
                    <BriefcaseBusiness />
                    {profile.experience_years != null
                      ? years(profile.experience_years) + " of experience"
                      : "Years of experience unspecified"}
                  </span>
                </div>
                {profile.review_notes && (
                  <p className="notice">Reviewer note · {profile.review_notes}</p>
                )}
              </section>
              <section className="card stack">
                <div className="between">
                  <h3>Profile completeness</h3>
                  <strong>{pct}%</strong>
                </div>
                <Meter value={pct} />
                <p className="muted small">
                  {present} of 6 key fields filled.{" "}
                  {missing.length
                    ? "Add " + missing.join(", ") + " if applicable."
                    : "All key fields are present."}
                </p>
                {report?.checks && (
                  <details className="cp-details">
                    <summary>
                      Initial extraction check <ChevronDown size={16} />
                    </summary>
                    <div className="cp-checks">
                      {Object.entries(report.checks).map(([field, value]) => (
                        <div className="between" key={field}>
                          <span>{stageName(field)}</span>
                          <Badge tone={value ? "green" : "gold"}>{value ? "Found" : "Missing"}</Badge>
                        </div>
                      ))}
                      {report.warnings?.map((v: string, i: number) => (
                        <p key={i} className="small muted">
                          {v}
                        </p>
                      ))}
                      <p className="small muted">
                        Based on the original file. Check the accuracy of each field before applying.
                      </p>
                    </div>
                  </details>
                )}
              </section>
            </div>
            <div className="card stack cp-resume">
              <section>
                <h3>
                  <Sparkles size={18} />
                  Skills
                </h3>
                <Tags list={profile.skills} animated />
              </section>
              <section>
                <h3>
                  <GraduationCap size={19} />
                  Education
                </h3>
                <p className="cp-text">{profile.education || "Education not provided"}</p>
              </section>
              <section>
                <h3>
                  <BriefcaseBusiness size={18} />
                  Experience
                </h3>
                <p className="cp-text">
                  {profile.experience ||
                    (profile.experience_years != null
                      ? years(profile.experience_years)
                      : "No experience listed")}
                </p>
              </section>
              {(["projects", "certifications"] as const).map((k) => (
                <section key={k}>
                  <h3>
                    {k === "projects" ? <FolderKanban size={18} /> : <Award size={18} />}
                    {stageName(k)}
                  </h3>
                  {profile[k]?.length ? (
                    <ul>
                      {profile[k].map((v: string, i: number) => (
                        <li key={i}>{v}</li>
                      ))}
                    </ul>
                  ) : (
                    <p className="muted small">No {k} listed</p>
                  )}
                </section>
              ))}
            </div>
          </div>
          {editing && <Edit profile={profile} close={() => setEditing(false)} onSaved={saved} />}
        </>
      )}
      {upload && <Upload close={() => setUpload(false)} onSaved={saved} />}
    </>
  );
}

function MatchInfo({ match }: { match: Row }) {
  const breakdown: Row[] = match.explanation?.components || [];
  const score = Number(match.explanation?.weighted_score ?? match.score);
  return (
    <details className="cp-details cp-match">
      <summary>
        <span className="row">
          <Sparkles size={16} />
          {score}% match · View details
        </span>
        <ChevronDown size={16} />
      </summary>
      <div className="cp-checks">
        <Meter value={score} />
        <p>
          <strong>Skills found</strong> · {match.matched_skills?.join(", ") || "None recorded"}
        </p>
        <p>
          <strong>Skills to build</strong> · {match.missing_skills?.join(", ") || "None identified"}
        </p>
        {breakdown.map((row, i) => (
          <div className="between" key={i}>
            <span>
              {row.Criterion} · {row["Weight (%)"]}% weight
            </span>
            <strong>{row["Score (%)"]}%</strong>
          </div>
        ))}
        {match.suggestions?.length > 0 && (
          <div>
            <strong>Suggested learning</strong>
            <ul>
              {match.suggestions.map((tip: string, i: number) => (
                <li key={i}>{tip}</li>
              ))}
            </ul>
          </div>
        )}
        <span className="small muted">
          The company saved this comparison for profile #{match.candidate_id}. A person makes the hiring
          decision.
        </span>
      </div>
    </details>
  );
}

function useBookmarks(userId: number) {
  const key = "copilot:saved-jobs:" + userId;
  const [ids, setIds] = useState<number[]>([]);
  const [localOnly, setLocalOnly] = useState(false);
  useEffect(() => {
    try {
      const value = JSON.parse(localStorage.getItem(key) || "[]");
      setIds(Array.isArray(value) ? value.filter(Number.isInteger) : []);
    } catch {
      setLocalOnly(true);
    }
  }, [key]);
  function toggle(id: number) {
    const next = ids.includes(id) ? ids.filter((n) => n !== id) : [...ids, id];
    setIds(next);
    try {
      localStorage.setItem(key, JSON.stringify(next));
    } catch {
      setLocalOnly(true);
    }
  }
  return { ids, toggle, localOnly };
}

function Jobs({ user, params, go, notify, refresh }: PageProps) {
  const profiles = useApi<Row[]>(PROFILES),
    jobs = useApi<Row[]>("/api/jobs");
  const matches = useApi<Row[]>("/api/matches"),
    applications = useApi<Row[]>("/api/applications");
  const people = profiles.data || [],
    all = jobs.data || [];
  const [chosen, setChosen] = useState(Number(params.candidate_id) || 0);
  const [opened, setOpened] = useState(Number(params.job_id) || 0);
  const [note, setNote] = useState("");
  const [source, setSource] = useState("Company portal");
  const [view, setView] = useState("All jobs");
  const [query, setQuery] = useState("");
  const [where, setWhere] = useState("");
  const [order, setOrder] = useState("Newest first");
  const [hide, setHide] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [submitted, setSubmitted] = useState<Row[]>([]);
  const { ids, toggle, localOnly } = useBookmarks(user.user_id);
  const profile =
    people.find((p) => p.candidate_id === chosen) ??
    (!chosen && people.length === 1 ? people[0] : undefined);
  const id = profile?.candidate_id ?? 0;
  const job = all.find((j) => j.job_id === opened);
  const jobApps = (applications.data || []).concat(submitted).filter((a) => a.candidate_id === id);
  const applied = (j: Row) => jobApps.find((a) => a.job_id === j.job_id);
  const match = (j: Row) => matches.data?.find((m) => m.job_id === j.job_id && m.candidate_id === id);
  const savedCount = all.filter((j) => ids.includes(j.job_id)).length;
  const visible = all.filter((j) => {
    const fields = [
      j.title,
      j.company,
      j.location,
      j.description,
      ...(j.required_skills || []),
      ...(j.preferred_skills || []),
    ]
      .join(" ")
      .toLowerCase();
    return (
      (view !== "Saved" || ids.includes(j.job_id)) &&
      (view !== "Matched" || !!match(j)) &&
      (!where || j.location === where) &&
      (!id || !hide || !applied(j)) &&
      query
        .trim()
        .toLowerCase()
        .split(/\s+/)
        .every((word) => fields.includes(word))
    );
  });
  if (order === "Job title" || order === "Company") {
    const key = order === "Job title" ? "title" : "company";
    visible.sort((a, b) => (a[key] || "").localeCompare(b[key] || ""));
  }
  function reset() {
    setQuery("");
    setWhere("");
    setView("All jobs");
    setOrder("Newest first");
    setHide(false);
  }
  function pick(n: number) {
    setChosen(n);
    setSource("Company portal");
    setError("");
    setNote("");
  }
  function open(v: number) {
    setOpened(v);
    setSource("Company portal");
    setError("");
    setNote("");
  }
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!profile || !job || busy || applied(job)) return;
    setError("");
    setBusy(true);
    try {
      const result = await api("/api/applications", "POST", {
        candidate_id: id,
        job_id: job.job_id,
        cover_letter: note.trim(),
        source,
      });
      setSubmitted((old) => [...old, result]);
      applications.reload();
      refresh();
      notify("Application submitted for " + label(profile) + ".");
      open(0);
    } catch (e) {
      setError((e as Error).message);
      applications.reload();
    } finally {
      setBusy(false);
    }
  }
  const review = job && applied(job);
  const matchRow = job && match(job);
  const err = jobs.error || profiles.error || applications.error;
  const profileChoice = (caption: string) => (
    <ProfilePicker
      profiles={people}
      id={id}
      setId={pick}
      caption={caption}
      placeholder={!id || people.length !== 1 ? "Select a profile" : undefined}
      disabled={busy}
    />
  );
  return (
    <>
      <PageTitle
        title="Job matches"
        subtitle="Explore approved jobs, compare skills and choose a profile for each application."
        action={
          <button className="btn" onClick={() => go("applications", id ? { candidate_id: id } : {})}>
            My applications <ArrowRight size={16} />
          </button>
        }
      />
      {err && <ErrorBox message={err} />}
      {matches.error && <ErrorBox message={matches.error} />}
      {(!jobs.data && jobs.loading) || (!profiles.data && profiles.loading) ? (
        <Loading />
      ) : !all.length ? (
        !err && <Empty title="No open jobs yet" text="New jobs appear here after moderator approval." />
      ) : (
        <>
          <div className="card stack cp-filters">
            <div className="cp-filter-line">
              {profiles.error ? (
                <button type="button" className="btn" onClick={() => profiles.reload()}>
                  Retry loading profiles
                </button>
              ) : people.length ? (
                profileChoice("Applying with")
              ) : (
                <button className="btn primary" onClick={() => go("profile", { upload: true })}>
                  <CloudUpload size={17} />
                  Upload a resume to apply
                </button>
              )}
              <label className="field">
                Search jobs
                <span className="cp-search">
                  <Search size={17} />
                  <input
                    type="search"
                    placeholder="Job title, company or skill"
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                  />
                </span>
              </label>
              <label className="field">
                Location
                <select value={where} onChange={(e) => setWhere(e.target.value)}>
                  <option value="">All locations</option>
                  {[...new Set<string>(all.map((j) => j.location).filter(Boolean))].sort().map((l) => (
                    <option key={l}>{l}</option>
                  ))}
                </select>
              </label>
            </div>
            <div className="between">
              <div className="row">
                <label className="cp-check">
                  <input
                    type="checkbox"
                    checked={hide}
                    onChange={(e) => setHide(e.target.checked)}
                    disabled={!id}
                  />
                  Hide jobs already applied to
                </label>
                {!id && people.length > 1 && (
                  <span className="muted small">Select a profile to see matches.</span>
                )}
              </div>
              <select
                className="cp-sort"
                aria-label="Sort jobs"
                value={order}
                onChange={(e) => setOrder(e.target.value)}
              >
                <option>Newest first</option>
                <option>Job title</option>
                <option>Company</option>
              </select>
            </div>
          </div>
          <div className="between">
            <div className="cp-tabs" role="group" aria-label="Job listings">
              {["All jobs", "Saved", "Matched"].map((name) => (
                <button key={name} aria-pressed={view === name} onClick={() => setView(name)}>
                  {name}
                  {name === "Saved" ? " (" + savedCount + ")" : ""}
                </button>
              ))}
            </div>
            <span className="small muted" role="status">
              {visible.length} of {all.length} open jobs
            </span>
          </div>
          {view === "Saved" && (
            <p className="small muted">
              {localOnly
                ? "Browser storage is unavailable. Bookmarks last until you leave this page."
                : "Bookmarks are saved in this browser for your account."}
            </p>
          )}
          {!visible.length ? (
            <Empty
              title={view === "Matched" && !id ? "Select a resume profile" : "No matching jobs"}
              text={
                view === "Matched"
                  ? "Comparisons appear here when a company runs a match for the selected profile."
                  : view === "Saved"
                    ? "Save a posting using its bookmark button, or clear your search."
                    : "Try a different keyword or location."
              }
              action={
                <button className="btn" onClick={reset}>
                  Show all jobs
                </button>
              }
            />
          ) : (
            <div className="cp-job-grid">
              {visible.map((j) => {
                const already = applied(j),
                  saved = ids.includes(j.job_id),
                  comparison = match(j);
                return (
                  <article key={j.job_id} className="card stack lift cp-job">
                    <div className="cp-job-head">
                      <div className="cp-company">{initials(j.company || j.title)}</div>
                      <div>
                        <h3>{j.title}</h3>
                        <p className="muted small">{j.company || "Company not listed"}</p>
                      </div>
                      <button
                        type="button"
                        className="btn ghost sm cp-save"
                        aria-label={(saved ? "Remove bookmark for " : "Bookmark ") + j.title}
                        aria-pressed={saved}
                        onClick={() => toggle(j.job_id)}
                      >
                        <Bookmark size={20} fill={saved ? "currentColor" : "none"} />
                      </button>
                    </div>
                    <div className="cp-meta">
                      <span>
                        <MapPin />
                        {j.location || "Location unspecified"}
                      </span>
                      {j.min_experience != null && (
                        <span>
                          <BriefcaseBusiness />
                          {j.min_experience === 0 ? "Entry level" : years(j.min_experience) + " minimum"}
                        </span>
                      )}
                    </div>
                    <Tags list={j.required_skills?.slice(0, 5)} />
                    {comparison && <MatchInfo match={comparison} />}
                    {id > 0 && (
                      <button
                        className="text-btn lp-job-link"
                        type="button"
                        onClick={() => go("learning", { candidate_id: id, job_id: j.job_id })}
                      >
                        <GraduationCap size={18} /> Skill gaps & courses
                      </button>
                    )}
                    <div className="between cp-job-foot">
                      {already ? (
                        <Badge tone={tone(already.status)}>{stageName(already.status)}</Badge>
                      ) : (
                        <span className="cp-verified">
                          <BadgeCheck size={16} />
                          Verified job
                        </span>
                      )}
                      <button className="btn sm" onClick={() => open(j.job_id)}>
                        {already ? "View details" : "Review & apply"} <ArrowRight size={15} />
                      </button>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </>
      )}
      {job && (
        <Modal
          title={job.title}
          onClose={() => {
            if (!busy) open(0);
          }}
        >
          <form className="stack cp-application" onSubmit={submit}>
            <div className="cp-meta">
              <span>
                <Building2 />
                {job.company || "Company not listed"}
              </span>
              <span>
                <MapPin />
                {job.location || "Location unspecified"}
              </span>
              {job.min_experience != null && (
                <span>
                  <BriefcaseBusiness />
                  {years(job.min_experience)} minimum
                </span>
              )}
            </div>
            <p className="cp-text">{job.description}</p>
            {!!job.required_skills?.length && (
              <>
                <h4>Required skills</h4>
                <Tags list={job.required_skills} />
              </>
            )}
            {!!job.preferred_skills?.length && (
              <>
                <h4>Preferred skills</h4>
                <Tags list={job.preferred_skills} />
              </>
            )}
            {matchRow && <MatchInfo match={matchRow} />}
            <div className="divider" />
            {profiles.loading ? (
              <Loading />
            ) : profiles.error ? (
              <ErrorBox message={profiles.error} />
            ) : people.length ? (
              profileChoice("Application profile")
            ) : (
              <button
                type="button"
                className="btn primary"
                onClick={() => go("profile", { upload: true })}
              >
                Upload a resume to apply
              </button>
            )}
            {profile && (
              <LearningPreview
                key={id}
                candidateId={id}
                jobId={job.job_id}
                openPlan={
                  !note && !busy
                    ? () => go("learning", { candidate_id: id, job_id: job.job_id })
                    : undefined
                }
              />
            )}
            {review ? (
              <div className="notice between">
                Application · {stageName(review.status)}
                <button
                  className="btn sm"
                  type="button"
                  onClick={() =>
                    go("applications", { candidate_id: id, application_id: review.application_id })
                  }
                >
                  Track application
                </button>
              </div>
            ) : (
              profile && (
                <>
                  <div className="small muted">
                    The company will receive {profile.email || "this profile’s contact details"} and the
                    details from profile #{id}.
                  </div>
                  <label className="field">
                    Where did you find this job?
                    <select value={source} disabled={busy} onChange={(e) => setSource(e.target.value)}>
                      {["Company portal", "LinkedIn", "Naukri", "Referral", "Other"].map((value) => (
                        <option key={value} value={value}>
                          {value}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="field">
                    Note to the company (optional)
                    <textarea
                      rows={3}
                      value={note}
                      maxLength={8000}
                      onChange={(e) => setNote(e.target.value)}
                      disabled={busy}
                    />
                  </label>
                  {error && <ErrorBox message={error} />}
                  {applications.error && <ErrorBox message={applications.error} />}
                  <button
                    className="btn primary"
                    disabled={
                      busy ||
                      applications.loading ||
                      !!applications.error ||
                      profiles.loading ||
                      !!profiles.error
                    }
                  >
                    {busy ? "Submitting…" : "Submit application · #" + id}
                  </button>
                </>
              )
            )}
          </form>
        </Modal>
      )}
    </>
  );
}

const stages = ["applied", "screened", "interview", "offered", "hired"];
const stageHelp: Record<string, string> = {
  applied: "The company received your application.",
  screened: "The company has screened your application.",
  interview: "Your application has reached the interview stage.",
  offered: "The company recorded an offer.",
  hired: "The company marked you as hired.",
  rejected: "The company closed this application.",
  withdrawn: "You withdrew this application.",
};
function Applications({ params, go, refresh, notify }: PageProps) {
  const read = useApi<Row[]>("/api/applications");
  const list = read.data || [];
  const profiles = Array.from(
    new Map(
      list.map((a) => [a.candidate_id, { candidate_id: a.candidate_id, name: a.candidate_name }]),
    ).values(),
  );
  const [filter, setFilter] = useState<string[]>([]);
  const [id, setId] = useState(Number(params.candidate_id) || 0);
  const [pending, setPending] = useState<Row | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const chosen = profiles.some((p) => p.candidate_id === id) ? id : 0;
  const visible = list.filter(
    (a) => (!chosen || chosen === a.candidate_id) && (!filter.length || filter.includes(a.status)),
  );
  const target = Number(params.application_id);
  if (target)
    visible.sort((a, b) => Number(b.application_id === target) - Number(a.application_id === target));
  async function withdraw() {
    if (!pending || busy) return;
    setBusy(true);
    setError("");
    try {
      await api("/api/applications/" + pending.application_id, "PATCH", { status: "withdrawn" });
      setPending(null);
      read.reload();
      refresh();
      notify("Application withdrawn.");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  const explore = (
    <button className="btn primary" onClick={() => go("jobs", chosen ? { candidate_id: chosen } : {})}>
      Explore jobs <ArrowRight size={16} />
    </button>
  );
  return (
    <>
      <PageTitle
        title="My applications"
        subtitle="Track each profile and see the latest update from the company."
        action={explore}
      />
      {read.loading ? (
        <Loading />
      ) : read.error ? (
        <ErrorBox message={read.error} />
      ) : !list.length ? (
        <Empty
          title="Your application list is empty"
          text="Browse approved roles and submit an application with a saved profile."
          action={explore}
        />
      ) : (
        <>
          <div className="card between">
            <ProfilePicker
              profiles={profiles}
              caption="Filter by profile"
              id={chosen}
              setId={setId}
              placeholder="All profiles"
            />
            <div className="cp-tabs" role="group" aria-label="Filter by stage">
              <button aria-pressed={!filter.length} onClick={() => setFilter([])}>
                All stages
              </button>
              {[...stages, "rejected", "withdrawn"]
                .filter((stage) => list.some((a) => a.status === stage))
                .map((stage) => (
                  <button
                    key={stage}
                    aria-pressed={filter.includes(stage)}
                    onClick={() =>
                      setFilter(
                        filter.includes(stage) ? filter.filter((s) => s !== stage) : [...filter, stage],
                      )
                    }
                  >
                    {stageName(stage)}
                  </button>
                ))}
            </div>
          </div>
          {!visible.length && (
            <Empty
              title="No matching applications"
              text="Try a different profile or clear the stage filter."
            />
          )}
          {visible.map((a) => {
            const index = stages.indexOf(a.status);
            const path = index < 0 ? ["applied", a.status] : stages;
            return (
              <article className="stack card cp-application" key={a.application_id}>
                <div className="between">
                  <div>
                    <h3>{a.job_title}</h3>
                    <p className="small muted">
                      {a.company || "Company not listed"} · Applied {date(a.created_at)}
                    </p>
                  </div>
                  <Badge tone={tone(a.status)}>{stageName(a.status)}</Badge>
                </div>
                <ol className="cp-timeline" aria-label="Application stages">
                  {path.map((stage, i) => (
                    <li
                      key={stage}
                      className={
                        (stage === a.status ? "is-current " : i < index ? "is-before " : "") +
                        (index < 0 ? "is-closed" : "")
                      }
                      aria-current={stage === a.status ? "step" : undefined}
                    >
                      <span>
                        {stage === a.status ? <CircleDashed size={18} /> : <Circle size={12} />}
                      </span>
                      {stageName(stage)}
                    </li>
                  ))}
                </ol>
                <p>{stageHelp[a.status]}</p>
                {a.reviewer_notes && <p className="notice cp-text">Company note · {a.reviewer_notes}</p>}
                {a.cover_letter && (
                  <details className="cp-details">
                    <summary>
                      Your note <ChevronDown size={16} />
                    </summary>
                    <p className="cp-text">{a.cover_letter}</p>
                  </details>
                )}
                <div className="between cp-job-foot">
                  <button
                    className="btn sm ghost"
                    onClick={() => go("profile", { candidate_id: a.candidate_id })}
                  >
                    <UserRound size={14} />
                    {a.candidate_name || "Profile"} · #{a.candidate_id}
                  </button>
                  {["applied", "screened"].includes(a.status) && (
                    <button
                      className="btn sm ghost"
                      onClick={() => {
                        setError("");
                        setPending(a);
                      }}
                    >
                      Withdraw application
                    </button>
                  )}
                  {a.status === "interview" && (
                    <button className="btn sm primary" onClick={() => go("studio")}>
                      Interview studio
                      <ArrowRight size={15} />
                    </button>
                  )}
                </div>
              </article>
            );
          })}
        </>
      )}
      {pending && (
        <Modal
          title="Withdraw application?"
          onClose={() => {
            if (!busy) setPending(null);
          }}
        >
          <div className="stack">
            <p>
              Withdraw the application for <strong>{pending.job_title}</strong> from profile #
              {pending.candidate_id} ({pending.candidate_name})?
            </p>
            <p className="notice">
              The company will see the withdrawal. This profile cannot apply to the same job again.
            </p>
            <ErrorBox message={error} />
            <div className="cp-actions">
              <button className="btn" disabled={busy} onClick={() => setPending(null)}>
                Keep application
              </button>
              <button className="btn danger" disabled={busy} onClick={withdraw}>
                {busy ? "Withdrawing…" : "Confirm withdrawal"}
              </button>
            </div>
          </div>
        </Modal>
      )}
    </>
  );
}

type ChoiceFeedback = { is_correct: boolean; correct_answer: string; explanation: string };

function QuizChoices({
  options,
  answer,
  onSelect,
  feedback,
  busy,
}: {
  options: string[];
  answer: string;
  onSelect: (value: string) => void;
  feedback: ChoiceFeedback | null;
  busy: boolean;
}) {
  return (
    <fieldset className="cp-choices" disabled={busy || !!feedback}>
      <legend>Choose one answer</legend>
      {options.map((option, i) => {
        const selected = answer === option;
        const correct = feedback?.correct_answer === option;
        const state = correct ? "correct" : selected ? (feedback ? "incorrect" : "selected") : "";
        return (
          <label key={option} className="cp-choice" data-state={state}>
            <input
              type="radio"
              name="practice-option"
              value={option}
              checked={selected}
              onChange={() => onSelect(option)}
            />
            <span className="cp-letter" aria-hidden="true">
              {"ABCD"[i]}
            </span>
            <span>{option}</span>
            {correct ? (
              <CheckCircle2 size={19} aria-label="Correct option" />
            ) : feedback && selected ? (
              <XCircle size={19} aria-label="Incorrect option" />
            ) : (
              <span className="cp-dot" aria-hidden="true" />
            )}
          </label>
        );
      })}
    </fieldset>
  );
}

function AnswerFeedback({ result }: { result: ChoiceFeedback }) {
  return (
    <div className="cp-why" role="status" data-correct={result.is_correct}>
      <strong>
        {result.is_correct ? (
          <>
            <CheckCircle2 size={18} /> Correct
          </>
        ) : (
          <>
            <XCircle size={18} /> Incorrect
          </>
        )}
      </strong>
      {!result.is_correct && (
        <p>
          Correct answer · <b>{result.correct_answer}</b>
        </p>
      )}
      <p>{result.explanation}</p>
    </div>
  );
}

function Practice({ params, go, notify, refresh }: PageProps) {
  const profiles = useApi<Row[]>(PROFILES),
    jobs = useApi<Row[]>("/api/jobs");
  const provider = useApi<Row>("/api/integrations/status");
  const history = useApi<Row[]>("/api/interview/sessions");
  const [reading, setReading] = useState(0);
  const saved = useApi<Row>(reading ? "/api/interview/sessions/" + reading : null);
  const [id, setId] = useState(Number(params.candidate_id) || 0);
  const [role, setRole] = useState(Number(params.job_id) || 0);
  const [count, setCount] = useState(5);
  const [mcq, setMcq] = useState(!!params.showcase);
  const [feedback, setFeedback] = useState<ChoiceFeedback | null>(null);
  const [correct, setCorrect] = useState(0);
  const prompt = useRef<HTMLHeadingElement>(null);
  const [external, setExternal] = useState(false);
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [questions, setQuestions] = useState<Row[]>([]);
  const [session, setSession] = useState<number | null>(null);
  const [answer, setAnswer] = useState("");
  const [index, setIndex] = useState(0);
  const [ending, setEnding] = useState(false);
  const reduced = useReducedMotion();
  const current = questions[index];
  const answered = index + (feedback ? 1 : 0);
  useEffect(() => {
    if (questions.length && mcq) prompt.current?.focus({ preventScroll: true });
  }, [questions, index, mcq]);
  const people = profiles.data || [],
    open = jobs.data || [];
  const profileId = people.some((p) => p.candidate_id === id)
    ? id
    : !id && people.length === 1
      ? people[0].candidate_id
      : 0;
  const jobId = open.some((j) => j.job_id === role) ? role : 0;
  const jobName = (n: number) =>
    open.find((j) => j.job_id === n)?.title || (n ? "Job #" + n : "General practice");
  const reset = () => {
    setQuestions([]);
    setFeedback(null);
    setCorrect(0);
    setAnswer("");
    setSession(null);
    setError("");
    setIndex(0);
    setEnding(false);
    setExternal(false);
    setConsent(false);
  };
  async function generate() {
    if (!profileId || busy || (external && !consent)) return;
    setError("");
    setBusy(true);
    try {
      const next = await api<Row[]>("/api/interview_questions", "POST", {
        candidate_id: profileId,
        job_id: jobId || null,
        question_type: mcq ? "mcq" : "written",
        count,
        use_external_llm: external,
        external_data_consent: external && consent,
      });
      if (!next.length) throw Error("No questions were generated. Please try again.");
      if (mcq && next.some((q) => q.options?.length !== 4)) {
        throw Error("Restart Recruitment Copilot to load multiple-choice practice.");
      }
      setQuestions(next);
      setIndex(0);
      setSession(null);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  function advance() {
    setAnswer("");
    setFeedback(null);
    setIndex((i) => i + 1);
  }
  async function save() {
    if (!current || !answer.trim() || busy || feedback) return;
    setError("");
    setBusy(true);
    try {
      const result = await api("/api/interview_simulation", "POST", {
        question_id: current.question_id,
        session_id: session,
        answer: answer.trim(),
      });
      setSession(result.session_id);
      if (mcq) {
        setFeedback(result);
        if (result.is_correct) setCorrect((n) => n + 1);
      } else {
        advance();
        notify("Practice answer saved.");
      }
      history.reload();
      refresh();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <PageTitle
        title="Interview practice"
        subtitle={
          params.showcase
            ? "Try multiple-choice practice. These sample scores last until you refresh."
            : "Practice with written answers or multiple-choice questions and review your progress."
        }
        action={
          params.showcase ? (
            <button className="btn" onClick={() => go("learning", params)}>
              Learning plan
            </button>
          ) : (
            <button className="btn" onClick={() => go("studio")}>
              Assigned interviews <ArrowRight size={16} />
            </button>
          )
        }
      />
      {profiles.loading ? (
        <Loading />
      ) : profiles.error ? (
        <ErrorBox message={profiles.error} />
      ) : !people.length ? (
        <Empty
          title="Add your first profile"
          text="We use your skills to prepare practice questions."
          action={
            <button className="btn primary" onClick={() => go("profile", { upload: true })}>
              Upload resume
            </button>
          }
        />
      ) : (
        <section className="card stack cp-practice">
          {!questions.length ? (
            <>
              <h2>Prepare a practice set</h2>
              <div className="cp-modes" role="group" aria-label="Question type">
                {(params.showcase ? [true] : [false, true]).map((quiz) => (
                  <button
                    key={String(quiz)}
                    aria-pressed={quiz === mcq}
                    disabled={busy}
                    aria-label={quiz ? "Multiple choice (MCQ)" : "Written answers"}
                    onClick={() => {
                      setMcq(quiz);
                      setConsent(false);
                      setExternal(false);
                      setError("");
                    }}
                  >
                    {quiz ? <ListChecks size={22} /> : <Pencil size={20} />}
                    <span>
                      <b>{quiz ? "Multiple choice (MCQ)" : "Written answers"}</b>
                      <small>
                        {quiz
                          ? "Four options, instant feedback and a score"
                          : "Write in your own words for human review"}
                      </small>
                    </span>
                    {quiz === mcq ? <CheckCircle2 size={18} /> : <Circle size={18} />}
                  </button>
                ))}
              </div>
              <div className="grid2">
                <ProfilePicker
                  caption="Practice profile"
                  profiles={people}
                  id={profileId}
                  setId={setId}
                  placeholder={!profileId || people.length !== 1 ? "Select a profile" : undefined}
                  disabled={busy}
                />
                <label className="field">
                  Role
                  <select
                    value={jobId}
                    onChange={(e) => setRole(Number(e.target.value))}
                    disabled={busy || jobs.loading}
                  >
                    <option value={0}>General practice</option>
                    {open.map((j) => (
                      <option key={j.job_id} value={j.job_id}>
                        {j.title} · {j.company} · #{j.job_id}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
              <ErrorBox message={jobs.error} />
              <label className="field">
                <span>Number of questions · {count}</span>
                <input
                  type="range"
                  min={3}
                  max={8}
                  step={1}
                  value={count}
                  onChange={(e) => setCount(Number(e.target.value))}
                  disabled={busy}
                />
              </label>
              {!mcq && provider.data?.llm_configured && (
                <>
                  <label className="cp-check">
                    <input
                      type="checkbox"
                      disabled={busy}
                      checked={external}
                      onChange={(e) => {
                        setExternal(e.target.checked);
                        setConsent(false);
                      }}
                    />
                    Use the configured external question generator
                  </label>
                  {external && (
                    <label className="cp-check">
                      <input
                        type="checkbox"
                        disabled={busy}
                        checked={consent}
                        onChange={(e) => setConsent(e.target.checked)}
                      />
                      I agree to share the role title and skill names with this provider.
                    </label>
                  )}
                </>
              )}
              <div className="between">
                <span className="muted small">
                  {mcq
                    ? "Local question bank · Practice scores only"
                    : (external ? "External question provider" : "Local practice templates") +
                      " · Human feedback when reviewed"}
                </span>
                <button
                  className="btn primary"
                  disabled={!profileId || busy || jobs.loading || (external && !consent)}
                  onClick={generate}
                >
                  <BookOpen size={16} />
                  {busy ? "Creating questions…" : "Create " + count + " questions"}
                </button>
              </div>
            </>
          ) : current ? (
            <>
              <div className="between">
                <span className="eyebrow">
                  Question {index + 1} of {questions.length}
                </span>
                <div className="row">
                  {mcq && <Badge tone="green">{correct} correct</Badge>}
                  <Badge tone="blue">{current.category}</Badge>
                </div>
              </div>
              <Meter value={(100 * answered) / questions.length} />
              <p className="small muted">
                {jobName(jobId)} · Profile #{profileId} ·{" "}
                {current.source === "configured_external_llm" ? "External generator" : "Local practice"}
              </p>
              <motion.h2
                key={current.question_id}
                tabIndex={-1}
                ref={prompt}
                initial={reduced ? false : { opacity: 0, y: 5 }}
                animate={{ opacity: 1, y: 0 }}
              >
                {current.question}
              </motion.h2>
              {mcq ? (
                <>
                  <QuizChoices
                    key={current.question_id}
                    options={current.options}
                    answer={answer}
                    onSelect={setAnswer}
                    feedback={feedback}
                    busy={busy}
                  />
                  {feedback && <AnswerFeedback result={feedback} />}
                </>
              ) : (
                <label className="field">
                  Your answer
                  <textarea
                    value={answer}
                    onChange={(e) => setAnswer(e.target.value)}
                    maxLength={15000}
                    rows={6}
                    disabled={busy}
                    placeholder="Give a concrete example, what you did and how you verified the result."
                  />
                </label>
              )}
              <div className="between">
                <button className="btn ghost" disabled={busy} onClick={() => setEnding(true)}>
                  End practice
                </button>
                <button
                  className="btn primary"
                  onClick={feedback ? advance : save}
                  disabled={busy || !answer.trim()}
                >
                  {busy
                    ? "Saving…"
                    : feedback
                      ? answered === questions.length
                        ? "See results"
                        : "Next question"
                      : mcq
                        ? "Check answer"
                        : index === questions.length - 1
                          ? "Save and finish"
                          : "Save and continue"}
                  <ArrowRight size={16} />
                </button>
              </div>
            </>
          ) : (
            <>
              <h2 className="row" ref={prompt} tabIndex={-1}>
                <CheckCircle2 className="cp-pop" />
                Practice complete
              </h2>
              {mcq && (
                <div className="stack cp-score" role="status">
                  <div className="between">
                    <h3>
                      {correct} of {questions.length} correct
                    </h3>
                    <strong>{Math.round((100 * correct) / questions.length)}%</strong>
                  </div>
                  <Meter value={(100 * correct) / questions.length} />
                </div>
              )}
              <p>All {questions.length} answers are saved. Open your session to review them.</p>
              <div className="row">
                <button className="btn primary" onClick={() => setReading(session!)}>
                  Review answers
                </button>
                <button className="btn" onClick={reset}>
                  New practice set
                </button>
              </div>
            </>
          )}
          {busy && (
            <div className="cp-wait" role="status">
              <LoaderCircle size={17} className="cp-busy" />{" "}
              {current ? "Saving your answer…" : "Preparing your questions…"}
            </div>
          )}
          <ErrorBox message={error} />
        </section>
      )}
      {ending && (
        <Modal title="End this practice set?" onClose={() => setEnding(false)}>
          <div className="stack">
            <p>
              Saved answers stay in your history. You’ll lose your current draft and any unanswered
              questions.
            </p>
            <div className="cp-actions">
              <button className="btn" onClick={() => setEnding(false)}>
                Continue practice
              </button>
              <button className="btn danger" onClick={reset}>
                End practice
              </button>
            </div>
          </div>
        </Modal>
      )}
      <ErrorBox message={history.error} />
      {!!history.data?.length && (
        <section className="card stack">
          <h3>Saved practice sessions</h3>
          {history.data.map((s) => (
            <button key={s.session_id} className="cp-session" onClick={() => setReading(s.session_id)}>
              <BookOpen size={19} />
              <span>
                <strong>
                  {jobName(s.job_id)} · {s.question_type === "mcq" ? "MCQ" : "Written answers"}
                </strong>
                <span className="small muted">
                  {date(s.created_at)} · Profile #{s.candidate_id} · {s.answer_count}{" "}
                  {s.answer_count === 1 ? "answer" : "answers"}
                </span>
              </span>
              {s.question_type === "mcq" && (
                <Badge tone="blue">
                  {s.correct_count}/{s.answer_count} correct
                </Badge>
              )}
              <ChevronRight size={16} />
            </button>
          ))}
        </section>
      )}
      {!!reading && (
        <Modal title={"Practice session #" + reading} onClose={() => setReading(0)}>
          {saved.loading ? (
            <Loading />
          ) : saved.error ? (
            <ErrorBox message={saved.error} />
          ) : (
            <div className="stack">
              {saved.data?.answers?.map((v: Row, i: number) => (
                <section className="cp-review" key={v.result_id}>
                  <h4>
                    {i + 1}. {v.question}
                  </h4>
                  <p className="cp-text">
                    {v.is_correct != null && <b>Your answer · </b>}
                    {v.answer}
                  </p>
                  {v.is_correct != null && <AnswerFeedback result={v as ChoiceFeedback} />}
                  {v.reviewer_score != null && (
                    <Badge tone="green">Reviewer score {v.reviewer_score}/5</Badge>
                  )}
                  {v.reviewer_feedback && <p className="notice cp-text">{v.reviewer_feedback}</p>}
                </section>
              ))}
            </div>
          )}
        </Modal>
      )}
    </>
  );
}

export default function Candidate(props: PageProps) {
  const View =
    props.page === "jobs"
      ? Jobs
      : props.page === "applications"
        ? Applications
        : props.page === "practice"
          ? Practice
          : Profile;
  return (
    <div className="stack cp-page">
      <View
        key={[props.user.user_id, props.params.candidate_id, props.params.job_id].join(":")}
        {...props}
      />
    </div>
  );
}

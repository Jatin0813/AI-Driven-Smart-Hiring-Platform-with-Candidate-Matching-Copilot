"use client";

import { useState, type FormEvent } from "react";
import {
  BriefcaseBusiness,
  ArrowRight,
  ShieldCheck,
  ChevronRight,
  FileText,
  FileDown,
  Plus,
  Trash2,
  Upload,
  CheckCheck,
} from "lucide-react";
import { type Row, type PageProps, api, useApi, download } from "./api";
import { PageTitle, Badge, Empty, Modal, Count } from "./ui";
import { Avatar, Find, Profile, Skills, Status, State, date, matches, useAction } from "./staff-core";
import { Applications, Matching } from "./staff-applications";
import Screening from "./staff-screening";

type DialogProps = PageProps & { close: () => void; saved: () => void };

function CreateJob(p: DialogProps) {
  const [upload, setUpload] = useState(false);
  const a = useAction(p);
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const field = (key: string) => String(form.get(key) || "").trim();
    const list = (key: string) =>
      field(key)
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
    if (!field("min_experience")) form.delete("min_experience");
    a.run(async () => {
      if (field("title").length < 2) throw new Error("Enter a job title with at least two characters.");
      if (!upload && field("description").length < 40)
        throw new Error("Please add at least 40 characters to the job description.");
      const result = upload
        ? await api("/api/upload_jd", "POST", form)
        : await api("/api/jobs", "POST", {
            title: field("title"),
            company: field("company"),
            location: field("location"),
            description: field("description"),
            required_skills: list("required_skills"),
            preferred_skills: list("preferred_skills"),
            min_experience: field("min_experience") ? Number(field("min_experience")) : null,
            education_requirement: field("education_requirement"),
          });
      p.saved();
      return result.title + " submitted for moderator approval.";
    });
  }
  return (
    <Modal
      title="Post a job"
      onClose={() => {
        if (!a.busy) p.close();
      }}
    >
      <form className="stack" onSubmit={submit}>
        <div className="sf-tabs">
          <button
            type="button"
            disabled={a.busy}
            aria-pressed={!upload}
            onClick={() => setUpload(false)}
          >
            <FileText size={15} />
            Enter details
          </button>
          <button type="button" disabled={a.busy} aria-pressed={upload} onClick={() => setUpload(true)}>
            <Upload size={15} />
            Upload file
          </button>
        </div>
        <label className="field">
          Job title
          <input
            name="title"
            required
            minLength={2}
            maxLength={240}
            placeholder="e.g. Python developer"
          />
        </label>
        <div className="grid2">
          <label className="field">
            Company
            <input name="company" maxLength={200} defaultValue={p.user.organization || ""} />
          </label>
          <label className="field">
            Location
            <input name="location" maxLength={200} placeholder="City or remote" />
          </label>
        </div>
        <div hidden={!upload}>
          <label className="field">
            Job file · PDF, DOCX or TXT
            <input type="file" name="file" disabled={!upload} required accept=".txt,.pdf,.docx" />
            <span className="muted small">
              Include at least 40 readable characters. Skills are extracted from the file.
            </span>
          </label>
        </div>
        <div hidden={upload}>
          <div className="stack">
            <label className="field">
              Description
              <textarea
                name="description"
                disabled={upload}
                required
                rows={5}
                minLength={40}
                maxLength={30000}
                placeholder="Responsibilities and qualifications · 40 characters minimum"
              />
            </label>
            <div className="grid2">
              <label className="field">
                Required skills
                <input name="required_skills" disabled={upload} placeholder="Python, SQL" />
              </label>
              <label className="field">
                Preferred skills
                <input name="preferred_skills" disabled={upload} placeholder="Docker, AWS" />
              </label>
            </div>
          </div>
        </div>
        <div className="grid2">
          <label className="field">
            Minimum experience in years
            <input name="min_experience" type="number" min={0} max={60} placeholder="Optional" />
          </label>
          <label className="field">
            Minimum qualification
            <select name="education_requirement" defaultValue="">
              <option value="">No minimum</option>
              <option value="Diploma">Diploma</option>
              <option value="Bachelor">Bachelor’s degree</option>
              <option value="Master">Master’s degree</option>
              <option value="Doctorate">Doctorate</option>
            </select>
          </label>
        </div>
        {a.alert}
        <button className="btn primary" disabled={a.busy}>
          {a.busy ? "Submitting…" : upload ? "Extract and submit" : "Submit for approval"}
          <ArrowRight size={16} />
        </button>
      </form>
    </Modal>
  );
}

function JobText({ job }: { job: Row }) {
  return (
    <div className="stack">
      <div>
        <h3>{job.title}</h3>
        <p className="small muted">
          {[
            job.company,
            job.location,
            job.min_experience != null ? job.min_experience + "+ years" : "",
            job.education_requirement,
            "Posting #" + job.job_id,
          ]
            .filter(Boolean)
            .join(" · ")}
        </p>
      </div>
      <p className="sf-text">{job.description}</p>
      <div>
        <h4>Required skills</h4>
        <Skills items={job.required_skills} />
      </div>
      {!!job.preferred_skills?.length && (
        <div>
          <h4>Preferred skills</h4>
          <Skills items={job.preferred_skills} />
        </div>
      )}
    </div>
  );
}

function JobDetails(p: DialogProps & { job: Row; confirmDelete: boolean }) {
  const [removing, setRemoving] = useState(p.confirmDelete && p.user.role === "hr_manager");
  const a = useAction(p);
  const job = p.job;
  function remove() {
    a.run(async () => {
      try {
        const result = await api("/api/jobs/" + job.job_id, "DELETE");
        p.saved();
        return result.message;
      } catch (e: any) {
        if (e.status !== 404) throw e;
        p.saved();
        return "Posting already removed.";
      }
    });
  }
  return (
    <Modal
      title={removing ? "Delete posting?" : "Job details"}
      onClose={() => {
        if (!a.busy) p.close();
      }}
    >
      {removing ? (
        <div className="stack">
          <h3>
            {job.title} · #{job.job_id}
          </h3>
          <div className="sf-warn">
            Permanently removes this job, all its applications, matches, gap reports, approvals and local
            ATS events. Interview and screening records stay saved.
          </div>
          {a.alert}
          <div className="row">
            <button className="btn" disabled={a.busy} onClick={() => setRemoving(false)}>
              Cancel
            </button>
            <button className="btn danger" disabled={a.busy} onClick={remove}>
              <Trash2 size={16} />
              {a.busy ? "Removing…" : "Confirm deletion"}
            </button>
          </div>
        </div>
      ) : (
        <div className="stack">
          <Status value={job.status} />
          <JobText job={job} />
          <div className="between">
            {job.status === "active" && (
              <button
                className="btn primary"
                onClick={() => p.go("applications", { job_id: job.job_id })}
              >
                View applicants <ChevronRight size={15} />
              </button>
            )}
            {p.user.role === "hr_manager" && (
              <>
                <button className="btn danger" onClick={() => setRemoving(true)}>
                  <Trash2 size={16} />
                  Delete posting
                </button>
                {job.status === "pending_review" && (
                  <button
                    className="btn primary"
                    onClick={() => p.go("approvals", { job_id: job.job_id })}
                  >
                    Review posting
                  </button>
                )}
              </>
            )}
          </div>
        </div>
      )}
    </Modal>
  );
}

function Jobs(p: PageProps) {
  const moderator = p.user.role === "hr_manager";
  const jobs = useApi<Row[]>("/api/jobs");
  const all = jobs.data || [];
  const [id, setId] = useState(Number(p.params.job_id) || 0);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [create, setCreate] = useState(Boolean(p.params.create) && !moderator);
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const listing = all.find((j) => j.job_id === id);
  const filtered = all.filter(
    (j) =>
      (!status || status === j.status) &&
      matches(search, j.title, j.company, j.location, "#" + j.job_id),
  );
  function close() {
    setCreate(false);
    setConfirmDelete(false);
    setId(0);
  }
  function saved() {
    close();
    setSearch("");
    setStatus("");
    jobs.reload();
    p.refresh();
  }
  return (
    <>
      <PageTitle
        title={moderator ? "Manage jobs" : "Job postings"}
        subtitle="Only approved jobs are visible to candidates."
        action={
          moderator ? (
            <button className="btn primary" onClick={() => p.go("approvals")}>
              <ShieldCheck size={16} />
              Approval queue
            </button>
          ) : (
            <button className="btn primary" onClick={() => setCreate(true)}>
              <Plus size={16} />
              Post a job
            </button>
          )
        }
      />
      <State sources={[jobs]}>
        <div className="between">
          <Find label="Search title, company or ID" query={search} set={setSearch} />
          <div className="sf-tabs">
            {["", "active", "pending_review", "rejected"].map((value, i) => (
              <button key={value} aria-pressed={status === value} onClick={() => setStatus(value)}>
                {["All", "Active", "Pending", "Rejected"][i]}{" "}
                <b>{all.filter((j) => !value || j.status === value).length}</b>
              </button>
            ))}
          </div>
        </div>
        {!filtered.length ? (
          <Empty
            title={all.length ? "No matching jobs" : "No job postings yet"}
            text={
              all.length
                ? "Change the filters or search another title."
                : moderator
                  ? "New postings will appear here."
                  : "Create a posting to start receiving applications."
            }
          />
        ) : (
          <div className="grid2">
            {filtered.map((j) => (
              <article key={j.job_id} className="card lift stack sf-job">
                <button className="stack sf-job-open" onClick={() => setId(j.job_id)}>
                  <span className="between">
                    <span className="sf-avatar">
                      <BriefcaseBusiness size={20} />
                    </span>
                    <Status value={j.status} />
                  </span>
                  <span className="sf-name">{j.title}</span>
                  <span className="small muted">
                    {[j.company, j.location, "#" + j.job_id].filter(Boolean).join(" · ")}
                  </span>
                  <span className="chips">
                    {j.required_skills.slice(0, 4).map((skill: string, i: number) => (
                      <Badge key={i} tone="gray">
                        {skill}
                      </Badge>
                    ))}
                    {j.required_skills.length > 4 && (
                      <Badge tone="blue">+{j.required_skills.length - 4}</Badge>
                    )}
                  </span>
                  <span className="between small sf-foot">
                    <span className="muted">{date(j.created_at)}</span>
                    <span className="row">
                      View details <ArrowRight size={15} />
                    </span>
                  </span>
                </button>
                {moderator && (
                  <div className="sf-job-controls">
                    {j.status === "pending_review" && (
                      <button className="btn sm" onClick={() => p.go("approvals", { job_id: j.job_id })}>
                        Review posting
                      </button>
                    )}
                    <button
                      className="btn ghost sm sf-delete"
                      onClick={() => {
                        setConfirmDelete(true);
                        setId(j.job_id);
                      }}
                    >
                      <Trash2 size={14} />
                      Delete posting
                    </button>
                  </div>
                )}
              </article>
            ))}
          </div>
        )}
      </State>
      {create && <CreateJob {...p} close={close} saved={saved} />}
      {listing && (
        <JobDetails {...p} job={listing} confirmDelete={confirmDelete} close={close} saved={saved} />
      )}
    </>
  );
}

function Approvals(p: PageProps) {
  const approvals = useApi<Row[]>("/api/approvals"),
    jobs = useApi<Row[]>("/api/jobs");
  const [tab, setTab] = useState<boolean | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const a = useAction(p);
  const byJob = (id: number) => jobs.data?.find((j) => j.job_id === id);
  const queue = (approvals.data || []).filter((item) => item.entity_type === "job");
  const target = queue.find((item) => item.entity_id === Number(p.params.job_id));
  const history = tab ?? Boolean(target && target.decision !== "pending");
  const pending = queue.filter((item) => item.decision === "pending");
  const shown = history ? queue.filter((item) => item.decision !== "pending") : pending;
  const unavailable = tab === null && !!p.params.job_id && !target;
  const active =
    shown.find((item) => item.approval_id === selected) || (tab === null && target) || shown[0];
  const job = active && byJob(active.entity_id);
  return (
    <>
      <PageTitle
        title="Job approvals"
        subtitle="Check the role and requirements before publishing."
        action={
          <button className="btn" onClick={() => p.go("jobs")}>
            Manage jobs <ArrowRight size={16} />
          </button>
        }
      />
      <State sources={[jobs, approvals]}>
        <div className="sf-tabs">
          {["Pending · " + pending.length, "Decision history"].map((label, i) => (
            <button
              key={label}
              disabled={a.busy}
              onClick={() => {
                setTab(Boolean(i));
                setSelected(null);
              }}
              aria-pressed={Boolean(i) === history}
            >
              {label}
            </button>
          ))}
        </div>
        {unavailable ? (
          <Empty
            title="Review unavailable"
            text="This posting is no longer in the latest approval records."
            action={
              <button className="btn" onClick={() => setTab(false)}>
                View pending jobs
              </button>
            }
          />
        ) : !active ? (
          <Empty
            title={history ? "No completed reviews" : "Queue clear"}
            text={
              history ? "Your decisions will appear here." : "All submitted jobs have been reviewed."
            }
          />
        ) : (
          <div className="sf-split">
            <div className="stack sf-items">
              {shown.map((item) => {
                const record = byJob(item.entity_id);
                return (
                  <button
                    className="sf-item"
                    key={item.approval_id}
                    disabled={a.busy}
                    aria-pressed={active === item}
                    onClick={() => setSelected(item.approval_id)}
                  >
                    <strong>{record?.title || "Posting #" + item.entity_id}</strong>
                    <span className="small muted">
                      {[record?.company, date(item.created_at)].filter(Boolean).join(" · ")}
                    </span>
                    <Status value={item.decision} />
                  </button>
                );
              })}
            </div>
            <div className="card stack" key={active.approval_id}>
              {job ? <JobText job={job} /> : <p>Job details unavailable.</p>}
              {history ? (
                <>
                  <Status value={active.decision} />
                  <p className="sf-text">{active.notes || "No notes recorded."}</p>
                </>
              ) : (
                job && (
                  <form
                    className="stack"
                    onSubmit={(event) => {
                      event.preventDefault();
                      const decision = (
                        (event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement
                      )?.value;
                      if (!decision) return;
                      const notes = new FormData(event.currentTarget).get("notes");
                      a.run(async () => {
                        await api("/api/approvals/" + active.approval_id + "/review", "POST", {
                          decision,
                          notes,
                        });
                        setSelected(null);
                        setTab(false);
                        approvals.reload();
                        jobs.reload();
                        p.refresh();
                        return "Posting " + decision + ".";
                      });
                    }}
                  >
                    <label className="field">
                      Review notes
                      <textarea
                        name="notes"
                        rows={3}
                        maxLength={4000}
                        placeholder="Record the reason for your decision"
                      />
                    </label>
                    {a.alert}
                    <div className="row">
                      <button className="btn primary" disabled={a.busy} value="approved">
                        <CheckCheck size={16} />
                        Approve & publish
                      </button>
                      <button className="btn" disabled={a.busy} value="rejected">
                        Reject posting
                      </button>
                    </div>
                  </form>
                )
              )}
            </div>
          </div>
        )}
      </State>
    </>
  );
}

function CandidateDialog(
  p: DialogProps & { person: Row; remove: boolean; receipt: (result: Row) => void },
) {
  const c = p.person;
  const [whole, setWhole] = useState(false);
  const [confirm, setConfirm] = useState("");
  const a = useAction(p);
  return (
    <Modal
      title={p.remove ? "Confirm permanent deletion" : "Review profile"}
      onClose={() => {
        if (!a.busy) p.close();
      }}
    >
      {p.remove ? (
        <div className="stack">
          <h3>
            {c.name || "Candidate"} · #{c.candidate_id}
          </h3>
          <p>
            {c.email} · {c.resume_filename}
          </p>
          <label className="field">
            Delete scope
            <select
              disabled={a.busy}
              value={whole ? "all" : "profile"}
              onChange={(e) => {
                setWhole(e.target.value === "all");
                setConfirm("");
              }}
            >
              <option value="profile">This profile and linked records</option>
              {c.account_deletion_available && (
                <option value="all">Entire account and all its profiles</option>
              )}
            </select>
          </label>
          <div className="sf-warn">
            {whole
              ? "This deletes the login account, every profile it owns and their linked records. The candidate loses access."
              : "This removes the profile, applications, matches, practice interviews and screenings. The login account remains active."}{" "}
            This action cannot be undone from the app.
          </div>
          <p className="small">
            Saved Interview studio evidence, including names and answers, stays on file. External ATS
            copies remain with their providers.
          </p>
          <label className="field">
            Type DELETE to confirm
            <input
              value={confirm}
              autoComplete="off"
              disabled={a.busy}
              onChange={(e) => setConfirm(e.target.value)}
            />
          </label>
          {a.alert}
          <div className="row">
            <button className="btn" disabled={a.busy} onClick={p.close}>
              Cancel
            </button>
            <button
              className="btn danger"
              disabled={a.busy || confirm !== "DELETE"}
              onClick={() =>
                a.run(async () => {
                  const result = await api(
                    "/api/candidates/" + c.candidate_id + "?delete_account=" + whole,
                    "DELETE",
                  );
                  p.receipt(result);
                  p.saved();
                  return "Candidate data removed.";
                })
              }
            >
              Permanently delete {whole ? "account" : "profile"}
            </button>
          </div>
        </div>
      ) : (
        <form
          className="stack"
          onSubmit={(e) => {
            e.preventDefault();
            const data = Object.fromEntries(new FormData(e.currentTarget));
            a.run(async () => {
              await api("/api/candidates/" + c.candidate_id + "/review", "POST", data);
              p.saved();
              return "Profile review saved.";
            });
          }}
        >
          <Profile person={c} />
          <label className="field">
            Review decision
            <select
              name="decision"
              defaultValue={c.review_status === "pending_review" ? "" : c.review_status}
              required
            >
              <option disabled value="">
                Choose a decision
              </option>
              <option value="approved">Approve</option>
              <option value="needs_changes">Request changes</option>
              <option value="rejected">Reject</option>
            </select>
          </label>
          <label className="field">
            Reviewer note
            <textarea name="notes" maxLength={4000} defaultValue={c.review_notes || ""} />
          </label>
          {a.alert}
          <button className="btn primary" disabled={a.busy}>
            Save review
          </button>
        </form>
      )}
    </Modal>
  );
}

function Reviews(p: PageProps) {
  const candidates = useApi<Row[]>("/api/candidates?limit=500");
  const [query, setQuery] = useState(""),
    [filter, setFilter] = useState("");
  const [selected, setSelected] = useState(Number(p.params.candidate_id) || 0);
  const [receipt, setReceipt] = useState<Row | null>(null);
  const remove = p.page === "delete";
  const list = (candidates.data || []).filter(
    (c) =>
      (!filter || filter === c.review_status) &&
      matches(query, c.name, c.email, "#" + c.candidate_id, c.resume_filename),
  );
  const person = candidates.data?.find((c) => c.candidate_id === selected);
  function close() {
    setSelected(0);
  }
  return (
    <>
      <PageTitle
        title={remove ? "Delete candidate data" : "Profile reviews"}
        subtitle={
          remove
            ? "Choose the exact profile. You will confirm the scope before deleting."
            : "Check extracted details and share a decision with the candidate."
        }
      />
      {receipt && (
        <div className="notice">
          Removed {receipt.candidate_profiles_deleted} profile(s) and {receipt.uploaded_files_removed}{" "}
          file(s). {receipt.candidate_account_deleted ? "Login deleted." : "Login retained."}
          {Boolean(receipt.uploaded_files_needing_manual_cleanup) &&
            " Some files require manual cleanup."}
          {Boolean(receipt.uploaded_files_still_used_by_other_records) &&
            " Shared files remain on disk."}
        </div>
      )}
      <div className="between">
        <Find label="Search by name, email, ID or file" query={query} set={setQuery} />
        <select
          className="sf-select"
          aria-label="Profile status"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
        >
          <option value="">All statuses</option>
          <option value="pending_review">Pending review</option>
          <option value="approved">Approved</option>
          <option value="needs_changes">Needs changes</option>
          <option value="rejected">Rejected</option>
        </select>
      </div>
      <State sources={[candidates]}>
        {!list.length ? (
          <Empty
            title="No profiles found"
            text="Check the search filters or return after a resume is uploaded."
          />
        ) : (
          <div className="card sf-list">
            {list.map((c) => (
              <div key={c.candidate_id} className="sf-line">
                <Avatar name={c.name} />
                <div className="sf-grow">
                  <strong>
                    {c.name || "Candidate"} · #{c.candidate_id}
                  </strong>
                  <p className="muted small">{c.email}</p>
                  <p className="muted small">
                    {c.resume_filename} · {date(c.created_at)}
                  </p>
                </div>
                <Status value={c.review_status} />
                <button className="btn sm" onClick={() => setSelected(c.candidate_id)}>
                  {remove ? (
                    <>
                      <Trash2 size={14} />
                      Deletion options
                    </>
                  ) : (
                    <>
                      Review <ChevronRight size={14} />
                    </>
                  )}
                </button>
              </div>
            ))}
          </div>
        )}
      </State>
      {person && (
        <CandidateDialog
          {...p}
          key={person.candidate_id}
          receipt={setReceipt}
          remove={remove}
          person={person}
          close={close}
          saved={() => {
            close();
            candidates.reload();
            p.refresh();
          }}
        />
      )}
    </>
  );
}

function Reports(p: PageProps) {
  const jobs = useApi<Row[]>("/api/jobs"),
    stats = useApi<Row>("/api/dashboard");
  const [job, setJob] = useState(String(p.params.job_id || ""));
  const a = useAction(p);
  return (
    <>
      <PageTitle
        title="Recruitment reports"
        subtitle="Export applicant details and saved comparisons."
        action={
          <button className="btn" onClick={() => p.go("studio")}>
            Interview studio <ArrowRight size={16} />
          </button>
        }
      />
      <State sources={[jobs, stats]}>
        <div className="grid4">
          {["candidates", "jobs", "matches", "interviews"].map((key) => (
            <div className="card" key={key}>
              <div className="small muted">
                {key === "interviews" ? "Practice sessions" : key[0].toUpperCase() + key.slice(1)}
              </div>
              <h2>
                <Count value={stats.data?.[key] || 0} />
              </h2>
            </div>
          ))}
        </div>
        <div className="card stack">
          <div className="row">
            <span className="sf-avatar">
              <FileDown size={19} />
            </span>
            <h3>Candidate report</h3>
          </div>
          <p className="muted">
            The CSV includes personal information. Share it only with authorised reviewers. A match score
            helps reviewers compare skills and experience.
          </p>
          <label className="field">
            Job scope
            <select value={job} onChange={(e) => setJob(e.target.value)}>
              <option value="">All accessible records</option>
              {jobs.data?.map((j) => (
                <option key={j.job_id} value={j.job_id}>
                  {j.title} · #{j.job_id}
                </option>
              ))}
            </select>
          </label>
          {a.alert}
          <div className="row">
            <button
              className="btn primary"
              disabled={a.busy}
              onClick={() =>
                a.run(async () => {
                  await download(
                    "/api/reports/candidates.csv" + (job ? "?job_id=" + job : ""),
                    "candidate_report.csv",
                  );
                })
              }
            >
              <FileDown size={16} />
              {a.busy ? "Preparing report…" : "Download CSV"}
            </button>
          </div>
        </div>
      </State>
    </>
  );
}

export default function Staff(p: PageProps) {
  const shared: Record<string, typeof Jobs> = {
    jobs: Jobs,
    applications: Applications,
    matching: Matching,
    screening: Screening,
    reports: Reports,
  };
  const moderation: Record<string, typeof Jobs> = {
    approvals: Approvals,
    reviews: Reviews,
    delete: Reviews,
  };
  const Current = shared[p.page] || (p.user.role === "hr_manager" && moderation[p.page]);
  return (
    <div className="sf-root stack">
      {Current ? (
        <Current {...p} key={p.page} />
      ) : (
        <Empty title="Page unavailable" text="Choose another workspace page." />
      )}
    </div>
  );
}

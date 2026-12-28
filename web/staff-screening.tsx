"use client";

import { useState } from "react";
import { Headphones, Mic, Play, Plus, Star } from "lucide-react";
import { type PageProps, type Row, api, blob, useApi } from "./api";
import { Empty, ErrorBox, Modal, PageTitle } from "./ui";
import { Avatar, State, Status, date, useAction } from "./staff-core";

import VoiceForm, { AudioPreview, VoiceAssessment } from "./voice";

function AudioPlayer({ id, mine }: { id: number; mine: boolean }) {
  const [audio, setAudio] = useState<Blob>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function load() {
    setBusy(true);
    setError("");
    try {
      setAudio(await blob((mine ? "/api/voice/" : "/api/screening/") + id + "/audio"));
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  return audio ? (
    <AudioPreview audio={audio} />
  ) : (
    <div>
      <button className="btn sm" disabled={busy} onClick={load}>
        <Play size={14} />
        {busy ? "Loading…" : "Load recording"}
      </button>
      <ErrorBox message={error} />
    </div>
  );
}

function NewScreening(p: PageProps & { jobs: Row[]; close: () => void; done: () => void }) {
  const mine = p.user.role === "candidate";
  const applications = useApi<Row[]>("/api/applications");
  const [job, setJob] = useState(Number(p.params.job_id) || 0);
  const [saving, setSaving] = useState(false);
  const [candidate, setCandidate] = useState(Number(p.params.candidate_id) || 0);
  const people = useApi<Row[]>("/api/candidates?limit=500" + (!mine && job ? "&job_id=" + job : ""));
  const active = (applications.data || []).filter((a) =>
    ["applied", "screened", "interview", "offered"].includes(a.status),
  );
  const eligible = (people.data || []).filter(
    (c) =>
      (!job && (mine || p.user.role === "hr_manager")) ||
      active.some((a) => (!job || a.job_id === job) && a.candidate_id === c.candidate_id),
  );
  const options = p.jobs.filter((j) => active.some((a) => a.job_id === j.job_id));
  const chosen = eligible.find((c) => c.candidate_id === candidate);
  const settings = useApi<Row>("/api/integrations/status");

  return (
    <Modal
      title={mine ? "New voice answer" : "New screening"}
      onClose={() => {
        if (!saving) p.close();
      }}
    >
      <div className="stack">
        <p className="small muted">
          {mine
            ? "Choose a profile and an optional application."
            : "Choose a profile from an active application."}{" "}
          Changing either selection clears the draft.
        </p>
        <label className="field">
          Job
          <select
            disabled={saving}
            value={job}
            onChange={(e) => {
              setJob(Number(e.target.value));
              setCandidate(0);
            }}
          >
            <option value={0}>
              {mine ? "General screening · Moderators only" : "General screening"}
            </option>
            {options.map((j) => (
              <option key={j.job_id} value={j.job_id}>
                {j.title} · #{j.job_id}
              </option>
            ))}
          </select>
        </label>
        <State sources={[people, applications]}>
          <label className="field">
            {mine ? "Profile" : "Candidate"}
            <select
              disabled={saving}
              value={chosen?.candidate_id || 0}
              onChange={(e) => setCandidate(Number(e.target.value))}
            >
              <option value={0} disabled>
                {eligible.length ? "Choose profile" : "No eligible profiles"}
              </option>
              {eligible.map((c) => (
                <option key={c.candidate_id} value={c.candidate_id}>
                  {c.name} · #{c.candidate_id}
                </option>
              ))}
            </select>
          </label>
          {chosen && (
            <VoiceForm
              {...p}
              key={candidate}
              candidate={candidate}
              job={job}
              setSaving={setSaving}
              canTranscribe={Boolean(settings.data?.transcription_configured)}
            />
          )}
        </State>
      </div>
    </Modal>
  );
}

function Review(
  p: PageProps & { path: string; rating?: number; feedback?: string; reload: () => void },
) {
  const [score, setScore] = useState(p.rating || 0);
  const a = useAction(p);
  return (
    <form
      className="stack"
      onSubmit={(e) => {
        e.preventDefault();
        const feedback = new FormData(e.currentTarget).get("feedback");
        a.run(async () => {
          await api(p.path, "POST", { score, feedback });
          p.reload();
          p.refresh();
          return "Human assessment saved.";
        });
      }}
    >
      <div className="row sf-stars" role="group" aria-label="Human review score">
        {[1, 2, 3, 4, 5].map((n) => (
          <button
            type="button"
            className="sf-star"
            key={n}
            aria-pressed={n === score}
            aria-label={n + " out of 5"}
            onClick={() => setScore(n)}
          >
            <Star size={22} fill={n <= score ? "var(--gold)" : "none"} />
          </button>
        ))}
        <strong>{score ? score + " / 5" : "Rate this answer"}</strong>
      </div>
      <label className="field">
        Reviewer feedback
        <textarea maxLength={4000} rows={3} name="feedback" defaultValue={p.feedback || ""} />
      </label>
      {a.alert}
      <div>
        <button className="btn primary" disabled={!score || a.busy}>
          {a.busy ? "Saving…" : "Save assessment"}
        </button>
      </div>
    </form>
  );
}

function PracticeSessions(p: PageProps & { describe: (r: Row) => string }) {
  const sessions = useApi<Row[]>("/api/interview/sessions");
  const [id, setId] = useState(0);
  const selected = sessions.data?.find((r) => r.session_id === id) || sessions.data?.[0];
  const details = useApi<Row>(selected ? "/api/interview/sessions/" + selected.session_id : null);
  return (
    <State sources={[sessions]}>
      {!selected ? (
        <Empty title="No practice sessions" text="Saved interview practice answers will appear here." />
      ) : (
        <>
          <label className="field">
            Practice session
            <select value={selected.session_id} onChange={(e) => setId(Number(e.target.value))}>
              {sessions.data?.map((r) => (
                <option key={r.session_id} value={r.session_id}>
                  #{r.session_id} · {p.describe(r)} ·{" "}
                  {r.question_type === "mcq"
                    ? "MCQ " + r.correct_count + "/" + r.answer_count + " correct"
                    : r.answer_count + " written answers"}{" "}
                  · {date(r.created_at)}
                </option>
              ))}
            </select>
          </label>
          <State sources={[details]}>
            {!details.data?.answers.length && (
              <Empty title="No answers saved" text="This session has no recorded responses." />
            )}
            {details.data?.answers.map((r: Row) => (
              <div className="card stack" key={r.result_id}>
                <h3>{r.question}</h3>
                <p className="sf-text">{r.answer}</p>
                {r.is_correct != null && (
                  <div className="sf-note">
                    <strong>MCQ · {r.is_correct ? "Correct" : "Incorrect"}</strong>
                    {!r.is_correct && <p>Correct answer · {r.correct_answer}</p>}
                    <p>{r.explanation}</p>
                  </div>
                )}
                {r.reviewer_score != null && (
                  <div className="sf-note">
                    Human review · {r.reviewer_score}/5<p>{r.reviewer_feedback}</p>
                  </div>
                )}
                {p.user.role === "hr_manager" && (
                  <Review
                    {...p}
                    path={"/api/interview/results/" + r.result_id + "/review"}
                    reload={details.reload}
                    rating={r.reviewer_score}
                    feedback={r.reviewer_feedback}
                  />
                )}
              </div>
            ))}
          </State>
        </>
      )}
    </State>
  );
}

export default function Screening(p: PageProps) {
  const mine = p.user.role === "candidate";
  const [create, setCreate] = useState(Boolean(p.params.create)),
    [practice, setPractice] = useState(false);
  const jobs = useApi<Row[]>("/api/jobs"),
    people = useApi<Row[]>("/api/candidates?limit=500");
  const records = useApi<Row[]>("/api/screening");
  const describe = (r: Row) =>
    people.data?.find((c) => c.candidate_id === r.candidate_id)?.name || "Profile #" + r.candidate_id;
  return (
    <div className="stack sf-root vc-page">
      <PageTitle
        title={mine ? "Voice screening" : "Screening & feedback"}
        subtitle={
          mine
            ? "Record a response, review the transcript and follow up on feedback."
            : "Record an answer, capture notes or review a practice interview."
        }
        action={
          mine && !people.data?.length ? undefined : (
            <button className="btn primary" onClick={() => setCreate(true)}>
              {mine ? <Mic size={16} /> : <Plus size={16} />}
              {mine ? "New voice answer" : "New screening"}
            </button>
          )
        }
      />
      {!mine && (
        <div className="sf-tabs">
          <button aria-pressed={!practice} onClick={() => setPractice(false)}>
            <Headphones size={15} />
            Screening records
          </button>
          <button aria-pressed={practice} onClick={() => setPractice(true)}>
            Practice answers
          </button>
        </div>
      )}
      <State sources={[jobs, people]}>
        {practice ? (
          <PracticeSessions {...p} describe={describe} />
        ) : (
          <State sources={[records]}>
            {!records.data?.length &&
              (mine && !people.data?.length ? (
                <Empty
                  title="Add a profile first"
                  text="Choose a saved profile when you submit your voice answer."
                  action={
                    <button className="btn primary" onClick={() => p.go("profile", { upload: true })}>
                      Upload resume
                    </button>
                  }
                />
              ) : (
                <section className="card vc-first">
                  <span>
                    <Mic size={28} />
                  </span>
                  <div>
                    <h2>{mine ? "Your first voice answer" : "No screenings yet"}</h2>
                    <p className="muted">
                      {mine
                        ? "Choose a question and record up to three minutes. You can also upload audio or type your response. Your answer is shared only after you save it."
                        : "Create a screening to save an answer for review."}
                    </p>
                  </div>
                </section>
              ))}
            {records.data?.map((r) => (
              <div className="card stack" key={r.screening_id}>
                <div className="between">
                  <div className="row">
                    <Avatar name={describe(r)} />
                    <div>
                      <h3>{describe(r)}</h3>
                      <p className="small muted">
                        Screening #{r.screening_id} ·{" "}
                        {jobs.data?.find((j) => j.job_id === r.job_id)?.title || "General screening"}
                      </p>
                    </div>
                  </div>
                  <Status value={r.status} />
                </div>
                {r.assessment?.question && <div className="vc-question">{r.assessment.question}</div>}
                {r.has_audio && (!mine || r.assessment?.candidate_submission) && (
                  <AudioPlayer id={r.screening_id} mine={mine} />
                )}
                {r.transcript && <p className="sf-text">{r.transcript}</p>}
                {r.assessment?.automated_transcription && (
                  <p className="small muted">Automatically transcribed</p>
                )}
                <VoiceAssessment
                  record={r}
                  reload={records.reload}
                  local={p.user.studio_evaluation_mode === "local"}
                />
                {p.user.role === "hr_manager" && r.status === "pending_review" && (
                  <Review
                    {...p}
                    path={"/api/screening/" + r.screening_id + "/review"}
                    reload={records.reload}
                  />
                )}
              </div>
            ))}
          </State>
        )}
        {create && (
          <NewScreening
            {...p}
            jobs={jobs.data || []}
            close={() => setCreate(false)}
            done={() => {
              setCreate(false);
              setPractice(false);
              records.reload();
              p.refresh();
            }}
          />
        )}
      </State>
    </div>
  );
}

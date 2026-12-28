"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  ArrowRight,
  CheckCheck,
  CircleCheck,
  Copy,
  FileText,
  KeyRound,
  Mail,
  Mic2,
  RotateCw,
} from "lucide-react";
import { api, ApiError, useApi, type Row } from "./api";
import { Empty, ErrorBox, Loading, Modal } from "./ui";
import {
  Back,
  base,
  date,
  message,
  Mode,
  Pending,
  Saved,
  Spin,
  State,
  useTask,
  type Context,
} from "./studio-core";

export function Invite({ session, person, close }: { session: Row; person: Row; close: () => void }) {
  const [invitation, setInvitation] = useState<Row>();
  const [copied, setCopied] = useState(false);
  const { run, busy, error } = useTask();
  return (
    <Modal title="Invite candidate" onClose={close}>
      <div className="stack">
        <div>
          <h3>{session.candidate}</h3>
          <p className="muted small">
            {session.role} · {person.email || "No sign-in email specified"}
          </p>
        </div>
        {!invitation ? (
          <>
            <p>
              Share the single-use code privately. The candidate signs in and enters the code in
              Interview studio.
            </p>
            {person.email?.trim() ? (
              <p className="small muted">The sign-in email must match this profile.</p>
            ) : (
              <p className="notice">
                This profile has no email. Any signed-in candidate with the code could claim it. Check
                the recipient before sharing.
              </p>
            )}
            <p className="notice">
              Generating a new code replaces any previous unclaimed code for this interview.
            </p>
            <button
              className="btn primary"
              disabled={!!busy}
              onClick={() =>
                run("invite", async () =>
                  setInvitation(await api(base + "/sessions/" + session.session_id + "/invite", "POST")),
                )
              }
            >
              {busy ? <Spin /> : <KeyRound size={16} />}Create invitation code
            </button>
          </>
        ) : (
          <>
            <label className="field">
              Invitation code
              <input readOnly onFocus={(e) => e.target.select()} value={invitation.code} />
            </label>
            <p className="muted small">
              Expires {date(invitation.expires_at)}. Keep the code private. It will disappear when you
              close this window.
            </p>
            <button
              className="btn primary"
              onClick={() =>
                run("copy", async () => {
                  await navigator.clipboard.writeText(invitation.code);
                  setCopied(true);
                })
              }
            >
              {copied ? <CheckCheck size={16} /> : <Copy size={16} />}
              {copied ? "Copied" : "Copy code"}
            </button>
          </>
        )}
        {error && <ErrorBox message={error} />}
      </div>
    </Modal>
  );
}

export function Claim({ ctx, close }: { ctx: Context; close: () => void }) {
  const { run, busy, error } = useTask();
  const [code, setCode] = useState("");
  return (
    <Modal title="Join an interview" onClose={close}>
      <form
        className="stack"
        onSubmit={(e) => {
          e.preventDefault();
          run("claim", async () => {
            const result = await api(base + "/invitations/claim", "POST", { code: code.trim() });
            close();
            ctx.refresh();
            ctx.notify(result.message);
            ctx.openSession(result.session_id);
          });
        }}
      >
        <p>
          Use the code your recruiter shared with you. Claiming it links the invited profile to your
          account.
        </p>
        <label className="field">
          Invitation code
          <input
            required
            autoComplete="off"
            maxLength={128}
            value={code}
            onChange={(e) => setCode(e.target.value)}
            placeholder="Paste your code"
          />
        </label>
        {error && <ErrorBox message={error} />}
        <button className="btn primary" disabled={!!busy || !code.trim()}>
          {busy ? <Spin /> : <KeyRound size={16} />}Accept invitation
        </button>
      </form>
    </Modal>
  );
}

export function SessionList({ ctx, items, limit = 8 }: { ctx: Context; items: Row[]; limit?: number }) {
  const [count, setCount] = useState(limit);
  const [inviting, setInviting] = useState<Row>();
  const [preview, setPreview] = useState("");
  if (!items.length)
    return (
      <Empty
        title="No interviews yet"
        text={
          ctx.staff
            ? "Assign an interview to start tracking answers and reports here."
            : "Your recruiter can assign an interview to your account or share a private invitation code."
        }
      />
    );
  return (
    <div className="is-list">
      {items.slice(0, count).map((s) => {
        const done = s.status === "completed";
        const person = ctx.candidates.find((c) => c.candidate_id === s.candidate_id);
        return (
          <section className="is-session" key={s.session_id}>
            <div className="is-session-main">
              <div className="is-details">
                <div className="row">
                  <h4>{ctx.staff ? s.candidate : s.role}</h4>
                  <State value={s.status} />
                </div>
                <p className="small muted">
                  {ctx.staff ? s.role + " · " : ""}
                  {date(s.created_at)}
                </p>
              </div>
              <div className="is-session-progress">
                <span className="small">
                  {s.answered_questions} of {s.total_questions} answered
                </span>
                <progress
                  aria-label="Answered questions"
                  value={s.answered_questions}
                  max={s.total_questions}
                />
              </div>
              <div className="row">
                {!done && ctx.staff && person && !person.linked && s.mode === ctx.user.studio_mode && (
                  <button className="btn sm" onClick={() => setInviting({ session: s, person })}>
                    <Mail size={15} />
                    Invite
                  </button>
                )}
                {done && ctx.staff && s.report_id ? (
                  <button className="btn sm primary" onClick={() => ctx.openReport(s.report_id)}>
                    <FileText size={15} />
                    Read report
                  </button>
                ) : (
                  !done && (
                    <button className="btn sm primary" onClick={() => ctx.openSession(s.session_id)}>
                      {ctx.staff
                        ? "Record answers"
                        : s.answered_questions
                          ? "Resume interview"
                          : "Start interview"}
                      <ArrowRight size={14} />
                    </button>
                  )
                )}
              </div>
            </div>
            <div className="row">
              <Mode value={s.evaluation_mode || s.mode} />
              {ctx.staff && s.final_score != null && (
                <span className="small">
                  {s.final_score.toFixed(1)} / 10 · AI recommendation {s.recommendation}
                </span>
              )}
              {ctx.staff && (
                <button className="btn sm ghost" onClick={() => setPreview(s.session_id)}>
                  Saved questions
                </button>
              )}
              {ctx.staff && !done && person?.linked && (
                <span className="small muted">Assigned to candidate account</span>
              )}
              {!ctx.staff && done && <Saved>Shared with the recruiting team</Saved>}
            </div>
          </section>
        );
      })}
      {count < items.length && (
        <button className="btn" onClick={() => setCount((n) => n + limit)}>
          Show more interviews
        </button>
      )}
      {inviting && (
        <Invite
          session={inviting.session}
          person={inviting.person}
          close={() => setInviting(undefined)}
        />
      )}
      {preview && <Preview id={preview} close={() => setPreview("")} />}
    </div>
  );
}

function Preview({ id, close }: { id: string; close: () => void }) {
  const { data, error } = useApi<Row>(base + "/sessions/" + id);
  return (
    <Modal title="Saved questions" onClose={close}>
      {error ? (
        <ErrorBox message={error} />
      ) : !data ? (
        <Loading />
      ) : (
        <div className="stack">
          <h3>
            {data.candidate} · {data.role}
          </h3>
          {data.questions.map((q: Row) => (
            <details className="is-evidence" key={q.question_id}>
              <summary>
                {q.position}. {q.question}
              </summary>
              <div className="stack">
                <State value={q.status} />
                <p className="is-answer">{q.answer || "Not answered yet"}</p>
                {q.error && <ErrorBox message={q.error} />}
              </div>
            </details>
          ))}
        </div>
      )}
    </Modal>
  );
}

export function Session({ ctx, id, back }: { ctx: Context; id: string; back: () => void }) {
  const [record, setRecord] = useState<Row>();
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [answer, setAnswer] = useState("");
  const [busy, setBusy] = useState(false);
  const nextQuestion = useRef("");
  const request = useRef(0);
  const path = base + "/sessions/" + id;
  const question: Row | undefined = record?.questions.find(
    (q: Row) => q.question_id === record.current_question_id,
  );
  const waiting = question?.status === "evaluating" && !question?.retry_allowed;
  const unsaved = !!answer.trim() && question?.answer == null && !busy;

  useEffect(() => {
    if (!unsaved) return;
    const warn = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = true;
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [unsaved]);

  async function fetchLatest() {
    const version = ++request.current;
    try {
      const data = await api<Row>(path);
      if (version !== request.current) return;
      const current = data.questions.find((q: Row) => q.question_id === data.current_question_id);
      if (nextQuestion.current !== data.current_question_id || current?.answer != null)
        setAnswer(current?.answer ?? "");
      nextQuestion.current = data.current_question_id;
      setRecord(data);
      setError("");
      return data;
    } catch (e) {
      if (version === request.current) setError(message(e));
    }
  }
  useEffect(() => {
    void fetchLatest();
    return () => {
      request.current++;
    };
  }, [path]);
  useEffect(() => {
    if (!waiting || error || busy) return;
    const timer = setTimeout(() => void fetchLatest(), 3000);
    return () => clearTimeout(timer);
  }, [record, waiting, error, busy]);

  async function finalizeSavedAnswers() {
    if (!record || busy) return;
    setBusy(true);
    setError("");
    try {
      if (ctx.staff) await api("/final-report", "POST", { session_id: id });
      else {
        // Reconfirming the already evaluated final answer recovers a failed report transaction.
        const last = record.questions.at(-1);
        await api("/submit-answer", "POST", {
          session_id: id,
          question_id: last.question_id,
          answer: last.answer,
        });
      }
      await fetchLatest();
      ctx.refresh();
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (busy || waiting || !question || !answer.trim()) return;
    setBusy(true);
    setNotice("");
    setError("");
    try {
      const result = await api<Row>("/submit-answer", "POST", {
        session_id: id,
        question_id: question.question_id,
        answer: question.answer ?? answer.trim(),
      });
      if (result.status === "evaluated") setNotice(result.message);
      await fetchLatest();
      ctx.refresh();
    } catch (e) {
      // A dropped response may follow a successful save. Re-read before offering a retry.
      const latest = await fetchLatest();
      if (
        e instanceof ApiError &&
        e.status === 0 &&
        latest &&
        latest.questions.some(
          (q: Row) =>
            q.question_id === question.question_id && q.answer === (question.answer ?? answer.trim()),
        )
      ) {
        if (latest.current_question_id !== question.question_id)
          setNotice("Answer saved. Continue to the next question.");
        ctx.refresh();
      } else setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  const mode = record?.evaluation_mode || record?.mode;
  const unavailable =
    record?.mode && record.mode !== ctx.user.studio_mode
      ? "This interview requires its original " +
        (record.mode === "demo" ? "simulated" : "live") +
        " ATS mode. Ask the recruiter to restore that mode."
      : mode === "local" && ctx.user.studio_evaluation_mode !== "local"
        ? "This interview requires its original local AI model. Restart My Project with local AI enabled."
        : "";
  return (
    <div className="stack is-focus">
      <div className="between">
        <Back
          onClick={() => {
            if (
              !unsaved ||
              window.confirm("Discard the unsaved answer and return to the interview list?")
            )
              back();
          }}
        >
          Back to interviews
        </Back>
        {!error && (
          <button className="btn sm" disabled={busy} onClick={fetchLatest}>
            <RotateCw size={15} />
            Refresh interview
          </button>
        )}
      </div>
      {error && (
        <div className="stack">
          <ErrorBox message={error} />
          <button className="btn sm is-back" onClick={fetchLatest}>
            <RotateCw size={15} />
            Reload saved interview
          </button>
        </div>
      )}
      {!record && !error && <Loading />}
      {record && (
        <section className="card is-panel">
          <div className="between">
            <div>
              <div className="eyebrow">
                {ctx.staff ? "Recruiter-led interview" : "Assigned interview"}
              </div>
              <h2>{record.role}</h2>
              {ctx.staff && <p className="muted">{record.candidate}</p>}
            </div>
            <Mode value={mode} />
          </div>
          <div
            className="is-progress"
            role="progressbar"
            aria-label="Questions answered"
            aria-valuemin={0}
            aria-valuemax={record.total_questions}
            aria-valuenow={record.answered_questions}
          >
            {Array.from({ length: record.total_questions }, (_, i) => (
              <span
                key={i}
                className={
                  i < record.answered_questions
                    ? "is-checked"
                    : i === record.answered_questions
                      ? "is-current"
                      : ""
                }
              />
            ))}
          </div>
          <p className="muted small">
            {record.answered_questions} of {record.total_questions} answers evaluated
          </p>
          {record.status === "completed" ? (
            <div className="is-finished">
              <CircleCheck size={42} />
              <h2>Interview complete</h2>
              <p>All answers have been saved and shared with the recruiting team.</p>
              {ctx.staff && record.report_id && (
                <button className="btn primary" onClick={() => ctx.openReport(record.report_id)}>
                  <FileText size={16} />
                  Read report
                </button>
              )}
            </div>
          ) : question && unavailable ? (
            <p className="notice" role="status">
              {unavailable}
            </p>
          ) : question ? (
            <form className="stack" onSubmit={submit}>
              <div className="is-question" key={question.question_id} aria-live="polite">
                <div className="eyebrow">
                  Question {question.position} of {record.total_questions}
                </div>
                <h3>{question.question}</h3>
              </div>
              {ctx.staff && (
                <span className="small muted">
                  <Mic2 size={15} /> Record the candidate’s answer in their own words. Keep control of
                  your account.
                </span>
              )}
              <label className="field">
                {ctx.staff ? "Candidate answer" : "Your answer"}
                <textarea
                  value={answer}
                  disabled={busy || waiting}
                  readOnly={question.answer != null}
                  maxLength={30000}
                  rows={7}
                  onChange={(e) => setAnswer(e.target.value)}
                  placeholder="Describe the problem, your approach and how you verified the result."
                />
              </label>
              {busy || waiting ? (
                <Pending>
                  {waiting
                    ? "Answer saved. Checking your evaluation…"
                    : mode === "local"
                      ? "Saving and evaluating on this PC…"
                      : "Saving and evaluating your answer…"}
                </Pending>
              ) : question.error || question.status === "failed" ? (
                <ErrorBox
                  message={
                    question.error || "Evaluation failed. Your answer was saved. Retry when ready."
                  }
                />
              ) : (
                notice && <Saved>{notice}</Saved>
              )}
              <div className="between">
                <p className="small muted is-hint">
                  {question.answer != null
                    ? "Retries use the locked answer."
                    : "You cannot edit a submitted answer."}{" "}
                  {mode === "live"
                    ? "An external AI service will receive the role, question and answer."
                    : ""}
                </p>
                <button className="btn gold" disabled={busy || waiting || !answer.trim() || !!error}>
                  {busy || waiting ? <Spin /> : <ArrowRight size={16} />}
                  {question.retry_allowed
                    ? "Retry saved answer"
                    : record.total_questions === question.position
                      ? "Finish interview"
                      : "Save & continue"}
                </button>
              </div>
            </form>
          ) : (
            <div className="stack">
              <p className="notice">Your answers are saved. The report still needs to be finalized.</p>
              <button className="btn primary" disabled={busy} onClick={finalizeSavedAnswers}>
                {busy ? <Spin /> : <CheckCheck size={16} />}Finish saved interview
              </button>
            </div>
          )}
        </section>
      )}
    </div>
  );
}

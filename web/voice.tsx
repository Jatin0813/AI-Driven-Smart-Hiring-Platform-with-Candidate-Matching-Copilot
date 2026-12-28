"use client";
import { useEffect, useRef, useState } from "react";
import { AudioLines, CheckCircle2, CircleStop, Mic, RotateCcw, Sparkles, X } from "lucide-react";
import { api, type PageProps, type Row } from "./api";
import { ErrorBox, Meter } from "./ui";

export function AudioPreview({ audio }: { audio: Blob }) {
  const [src, setSrc] = useState("");
  useEffect(() => {
    const u = URL.createObjectURL(audio);
    setSrc(u);
    return () => URL.revokeObjectURL(u);
  }, [audio]);
  return src ? <audio controls src={src} className="sf-audio" aria-label="Screening recording" /> : null;
}

type Recognition = {
  continuous: boolean;
  interimResults: boolean;
  lang: string;
  start(): void;
  stop(): void;
  abort(): void;
  onresult: (event: { results: ArrayLike<{ 0: { transcript: string } }> }) => void;
  onerror: (event: { error: string }) => void;
  onend: () => void;
};
type SpeechWindow = Window & {
  SpeechRecognition?: new () => Recognition;
  webkitSpeechRecognition?: new () => Recognition;
};

const QUESTIONS = [
  "Describe a project you worked on. What did you do and how did you verify the result?",
  "Which approach did you choose for a difficult problem, and what alternatives did you consider?",
  "Tell me about a time you explained a complex concept to someone. How did you check their understanding?",
];
type FormProps = PageProps & {
  candidate: number;
  job: number;
  canTranscribe: boolean;
  done: () => void;
  setSaving: (value: boolean) => void;
};

export default function VoiceForm(p: FormProps) {
  const mine = p.user.role === "candidate";
  const local = p.user.studio_evaluation_mode === "local";
  const [question, setQuestion] = useState(QUESTIONS[0]);
  const [consent, agree] = useState(false);
  const [ai, setAi] = useState(false);
  const [browserSpeech, enableSpeech] = useState(false);
  const [provider, setProvider] = useState(false);
  const [source, setSource] = useState("manual");
  const [audio, setAudio] = useState<File>();
  const [recording, setRecording] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [pending, wait] = useState("");
  const [notes, setNotes] = useState("");
  const [error, fail] = useState("");
  const [notice, inform] = useState("");
  const recorder = useRef<MediaRecorder | null>(null);
  const speech = useRef<Recognition | null>(null);
  const alive = useRef(false);
  const win = window as SpeechWindow;
  const Speech = win.SpeechRecognition || win.webkitSpeechRecognition;
  const locked = recording || transcribing || !!pending;
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
      const mic = recorder.current;
      if (mic?.state === "recording") mic.stop();
      mic?.stream.getTracks().forEach((t) => t.stop());
      speech.current?.abort();
      speech.current = null;
    };
  }, []);
  useEffect(() => {
    if (!recording) return;
    const timer = window.setInterval(() => setElapsed((v) => v + 1), 1000);
    return () => window.clearInterval(timer);
  }, [recording]);
  useEffect(() => {
    if (recording && elapsed >= 180) stop();
  }, [elapsed, recording]);
  useEffect(() => {
    if (!transcribing || recording) return;
    const timer = window.setTimeout(() => {
      speech.current?.abort();
      speech.current = null;
      setTranscribing(false);
      inform("Check the transcript and fill in any missing words before saving.");
    }, 5000);
    return () => window.clearTimeout(timer);
  }, [transcribing, recording]);

  function choose(file?: File) {
    setAudio(undefined);
    fail("");
    setProvider(false);
    if (file && (!file.size || file.size > 10 * 1024 * 1024)) {
      fail("Choose a nonempty audio file up to 10 MB.");
      return;
    }
    setAudio(file);
  }
  function startDictation() {
    if (!Speech || !browserSpeech) return;
    const before = notes.trim();
    const dictation = new Speech();
    speech.current = dictation;
    dictation.continuous = true;
    dictation.interimResults = false;
    dictation.lang = navigator.language || "en-IN";
    dictation.onresult = (e) => {
      if (!alive.current || speech.current !== dictation) return;
      const phrase = Array.from(e.results, (x) => x[0].transcript)
        .join(" ")
        .trim();
      if (phrase) {
        setNotes([before, phrase].filter(Boolean).join(" "));
        setSource("browser");
      }
    };
    dictation.onerror = () => {
      if (alive.current && speech.current === dictation)
        inform(
          "Dictation was interrupted. Your microphone recording is separate. Check or enter your transcript.",
        );
    };
    dictation.onend = () => {
      if (alive.current && speech.current === dictation) {
        setTranscribing(false);
        speech.current = null;
      }
    };
    try {
      dictation.start();
      setTranscribing(true);
    } catch {
      speech.current = null;
      inform("Dictation did not start. Enter your transcript manually.");
    }
  }
  function stop() {
    const mic = recorder.current;
    if (mic?.state === "recording") mic.stop();
    speech.current?.stop();
  }
  async function record() {
    fail("");
    inform("");
    wait("Waiting for microphone permission…");
    let stream: MediaStream | undefined;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (!alive.current) {
        stream.getTracks().forEach((t) => t.stop());
        return;
      }
      const mic = new MediaRecorder(stream);
      recorder.current = mic;
      const clips: Blob[] = [];
      mic.ondataavailable = (e) => {
        if (e.data.size) clips.push(e.data);
      };
      mic.onerror = () => {
        if (alive.current) inform("Recording interrupted. Check playback before submitting.");
      };
      mic.onstop = () => {
        mic.stream.getTracks().forEach((t) => t.stop());
        if (!alive.current) return;
        speech.current?.stop();
        const suffix = mic.mimeType.includes("mp4")
          ? "m4a"
          : mic.mimeType.includes("ogg")
            ? "ogg"
            : "webm";
        choose(new File(clips, "answer." + suffix, { type: mic.mimeType }));
        setRecording(false);
        recorder.current = null;
      };
      mic.start();
      setElapsed(0);
      setRecording(true);
      startDictation();
    } catch {
      stream?.getTracks().forEach((t) => t.stop());
      fail("Microphone unavailable. Check permission or upload an audio file.");
    } finally {
      if (alive.current) wait("");
    }
  }
  function payload() {
    const data = new FormData();
    data.set("candidate_id", String(p.candidate));
    if (p.job) data.set("job_id", String(p.job));
    if (audio) data.set("file", audio);
    data.set("consent", String(consent));
    return data;
  }
  async function transcribe() {
    if (!audio || !provider || !consent || locked) return;
    fail("");
    wait("Transcribing recording…");
    p.setSaving(true);
    try {
      const response = await api("/api/voice/transcribe", "POST", payload());
      setNotes(response.transcript);
      setSource("provider");
      inform("Review the draft transcript before saving.");
    } catch (e: any) {
      fail(e.message);
    } finally {
      wait("");
      p.setSaving(false);
    }
  }
  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!consent || locked) return;
    const data = payload();
    data.set("question", question.trim());
    data.set("transcript", notes.trim());
    data.set("source", source);
    data.set("allow_local_ai", String(ai));
    const confidence = new FormData(e.currentTarget).get("confidence");
    if (confidence) data.set("confidence", confidence);
    fail("");
    wait("Saving answer…");
    p.setSaving(true);
    try {
      const saved = await api("/api/voice/answers", "POST", data);
      let retry = false;
      if (ai) {
        wait("Saved. Local AI is reviewing the transcript…");
        try {
          await api("/api/voice/" + saved.screening_id + "/evaluate", "POST");
        } catch {
          retry = true;
        }
      }
      p.done();
      p.notify(
        retry
          ? "Answer saved. Retry local feedback from the screening record."
          : "Answer saved for human review.",
        retry ? "info" : "success",
      );
    } catch (e: any) {
      fail(e.message);
    } finally {
      wait("");
      p.setSaving(false);
    }
  }
  return (
    <form className="stack vc-form" onSubmit={submit}>
      <label className="field">
        Question
        <select
          disabled={locked}
          value={QUESTIONS.includes(question) ? question : ""}
          onChange={(e) => setQuestion(e.target.value)}
        >
          {QUESTIONS.map((q, i) => (
            <option key={q} value={q}>
              {["Project and impact", "Problem solving", "Communication"][i]}
            </option>
          ))}
          <option value="">Custom question</option>
        </select>
      </label>
      {QUESTIONS.includes(question) ? (
        <p className="vc-question">{question}</p>
      ) : (
        <label className="field">
          Custom question
          <textarea
            required
            rows={2}
            maxLength={500}
            disabled={locked}
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
          />
        </label>
      )}
      <label className="sf-check">
        <input
          type="checkbox"
          checked={consent}
          disabled={locked}
          onChange={(e) => agree(e.target.checked)}
        />
        {mine
          ? "I agree to save my answer and any attached audio for review by moderators" +
            (p.job ? " and this job’s recruiter." : ".")
          : "The candidate agreed to recording and sharing their answer with reviewers. They can see the saved transcript and feedback."}
      </label>
      <div className="vc-capture stack">
        {audio ? (
          <>
            <div className="between">
              <strong>{audio.name}</strong>
              <button
                type="button"
                className="btn sm"
                disabled={locked}
                onClick={() => {
                  choose();
                  inform("");
                  setSource("manual");
                }}
              >
                <X size={15} />
                Remove
              </button>
            </div>
            <AudioPreview audio={audio} />
            {p.canTranscribe && !notes.trim() && (
              <>
                <label className="sf-check">
                  <input
                    type="checkbox"
                    checked={provider}
                    disabled={locked || !consent}
                    onChange={(e) => setProvider(e.target.checked)}
                  />
                  {mine ? "I agree" : "The candidate agreed"} to send this recording to the configured
                  transcription service.
                </label>
                <button
                  type="button"
                  className="btn"
                  disabled={locked || !provider || !consent}
                  onClick={transcribe}
                >
                  Transcribe recording
                </button>
              </>
            )}
          </>
        ) : recording ? (
          <div className="between">
            <strong role="status" className="row">
              <i className="sf-dot" />
              Recording {Math.floor(elapsed / 60)}:{String(elapsed % 60).padStart(2, "0")}
            </strong>
            <button type="button" className="btn" onClick={stop}>
              <CircleStop size={17} />
              Stop recording
            </button>
          </div>
        ) : (
          <>
            {Speech ? (
              <label className="sf-check">
                <input
                  type="checkbox"
                  checked={browserSpeech}
                  disabled={locked || !consent}
                  onChange={(e) => enableSpeech(e.target.checked)}
                />
                {mine ? "I allow" : "The candidate allows"} live dictation. The browser may send speech
                to its recognition service.
              </label>
            ) : (
              <p className="muted small">
                Live dictation is unavailable in this browser. Enter a transcript below.
              </p>
            )}
            <div className="between">
              <button type="button" className="btn" disabled={!consent || locked} onClick={record}>
                <Mic size={17} />
                Record answer
              </button>
              <span className="muted small">3 minutes maximum</span>
            </div>
            <label className="field">
              Or upload audio · up to 10 MB
              <input
                type="file"
                accept=".mp3,.wav,.m4a,.ogg,.webm"
                disabled={locked || !consent}
                onChange={(e) => choose(e.target.files?.[0])}
              />
            </label>
          </>
        )}
        {notice && (
          <p className="small" role="status">
            {notice}
          </p>
        )}
      </div>
      <label className="field">
        Review transcript
        <textarea
          rows={4}
          maxLength={20000}
          placeholder="Type or correct the answer before sending."
          value={notes}
          disabled={locked}
          onChange={(e) => setNotes(e.target.value)}
        />
      </label>
      {mine && (
        <label className="field">
          Your confidence in this answer (optional)
          <select name="confidence" disabled={locked} defaultValue="">
            <option value="">Skip self-rating</option>
            {[1, 2, 3, 4, 5].map((v) => (
              <option key={v} value={v}>
                {v} / 5 {v === 1 ? "· Unsure" : v === 5 ? "· Very confident" : ""}
              </option>
            ))}
          </select>
        </label>
      )}
      {local ? (
        <>
          <label className="sf-check">
            <input
              type="checkbox"
              checked={ai}
              disabled={locked}
              onChange={(e) => setAi(e.target.checked)}
            />
            {mine ? "I’d like" : "The candidate requested"} local AI feedback on the reviewed transcript.
            The model evaluates text only. Reviewers will see the feedback.
          </label>
          {ai && (
            <span className="small muted">
              Reviewed transcript required · {notes.trim().length.toLocaleString()} / 3,000 characters
            </span>
          )}
        </>
      ) : (
        <p className="small muted">
          Human review is available. Local AI feedback requires the model on the project computer.
        </p>
      )}
      <ErrorBox message={error} />
      {pending && (
        <div className="row small" role="status">
          <AudioLines size={18} />
          {pending}
        </div>
      )}
      <button
        className="btn primary"
        disabled={
          locked ||
          !consent ||
          !question.trim() ||
          (!audio && !notes.trim()) ||
          (ai && (!notes.trim() || notes.trim().length > 3000)) ||
          notes.length > 20000
        }
      >
        {ai ? "Save and get feedback" : "Save for human review"}
      </button>
    </form>
  );
}

export function VoiceAssessment({
  record,
  reload,
  local,
}: {
  record: Row;
  reload: () => void;
  local: boolean;
}) {
  const [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  const a = record.assessment || {},
    result = a.evaluation;
  async function retry() {
    setError("");
    setBusy(true);
    try {
      await api("/api/voice/" + record.screening_id + "/evaluate", "POST");
      reload();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      {a.self_reported_confidence && (
        <div className="small muted">
          Candidate’s own confidence rating · {a.self_reported_confidence}/5
        </div>
      )}
      {result ? (
        <section className="vc-assessment stack">
          <div className="between">
            <h3 className="row">
              <Sparkles size={18} /> Local AI feedback
            </h3>
            <strong className="vc-total">{result.overall} / 100</strong>
          </div>
          <div className="vc-scores">
            {[
              ["Technical reasoning", "technical"],
              ["Communication", "communication"],
              ["Supporting evidence", "evidence"],
            ].map(([title, key]) => (
              <div key={key}>
                <div className="between small">
                  <span>{title}</span>
                  <b>{result[key]}</b>
                </div>
                <Meter value={result[key]} />
              </div>
            ))}
          </div>
          {result.quote && <blockquote>“{result.quote}”</blockquote>}
          <p>{result.feedback}</p>
          <p className="small muted">
            Based on the transcript alone. The overall score averages the three dimensions. Check the
            original answer before making a decision.
          </p>
        </section>
      ) : a.allow_local_ai && record.my_submission && local ? (
        <div>
          <button className="btn" disabled={busy} onClick={retry}>
            <RotateCcw size={15} />
            {busy ? "Reviewing transcript…" : "Retry local feedback"}
          </button>
          <ErrorBox message={error} />
        </div>
      ) : null}
      {a.human_score && (
        <div className="sf-note">
          <strong className="row">
            <CheckCircle2 size={16} />
            Human review · {a.human_score}/5
          </strong>
          <p>{a.human_feedback}</p>
        </div>
      )}
    </>
  );
}

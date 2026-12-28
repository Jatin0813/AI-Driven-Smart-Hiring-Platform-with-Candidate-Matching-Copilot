"use client";

import { useState } from "react";
import { FileText, ScanText, CircleCheck, GraduationCap } from "lucide-react";
import type { PageProps, Row } from "./api";
import { Badge, ErrorBox, PageTitle } from "./ui";

export default function SampleResume({
  data,
  go,
}: {
  data: Row;
  go: PageProps["go"];
}) {
  const [id, choose] = useState(1);
  const [format, select] = useState("pdf");
  const [result, show] = useState<Row | null>(null);
  const [busy, wait] = useState(false);
  const [error, report] = useState("");
  const person = data.profiles.find((row: Row) => row.candidate_id === id);
  const labels = ["Education", "Experience", "Skills"];
  const details = [
    person.education,
    person.experience_years +
      (person.experience_years === 1 ? " year" : " years") +
      " of experience",
    person.skills.join(", "),
  ];
  function reset() {
    show(null);
    report("");
  }
  async function parse() {
    reset();
    wait(true);
    try {
      const response = await fetch("/api/demo/resumes/" + id + "/" + format);
      if (!response.ok) throw Error();
      show(await response.json());
    } catch {
      report("The sample could not be parsed. Please try again.");
    } finally {
      wait(false);
    }
  }
  return (
    <div className="stack sample-parser">
      <PageTitle
        title="Resume parsing"
        subtitle="Choose a fictional resume to see how the parser turns it into a candidate profile."
      />
      <div className="grid2">
        <section className="stack card">
          <div className="between">
            <h2>Sample resume</h2>
            <FileText aria-hidden="true" />
          </div>
          <div className="row">
            <label className="field">
              Candidate
              <select
                disabled={busy}
                value={id}
                onChange={(e) => {
                  choose(Number(e.target.value));
                  reset();
                }}
              >
                {data.profiles.map((p: Row) => (
                  <option key={p.candidate_id} value={p.candidate_id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              Document
              <select
                disabled={busy}
                value={format}
                onChange={(e) => {
                  select(e.target.value);
                  reset();
                }}
              >
                <option value="pdf">PDF</option>
                <option value="docx">DOCX</option>
              </select>
            </label>
          </div>
          <div className="sample-paper">
            <h2>{person.name}</h2>
            <span className="muted">candidate{id}@copilot.example</span>
            {labels.map((label, i) => (
              <div key={label}>
                <strong>{label}</strong>
                <p>{details[i]}</p>
              </div>
            ))}
          </div>
          <button className="btn primary" disabled={busy} onClick={parse}>
            <ScanText size={18} />
            {busy ? "Parsing…" : "Parse " + format.toUpperCase()}
          </button>
        </section>
        <section className="card stack" aria-live="polite" aria-busy={busy}>
          <div className="between">
            <h2>Extracted profile</h2>
            {result && <Badge tone="green">Parsed</Badge>}
          </div>
          {error ? (
            <ErrorBox message={error} />
          ) : result ? (
            <>
              <div className="row">
                <CircleCheck color="var(--blue)" />
                <h3>{result.name || "Name missing"}</h3>
              </div>
              <div>
                <strong>Email</strong>
                <p>{result.email || "Missing"}</p>
              </div>
              <div>
                <strong>Education</strong>
                <p>{result.education || "Missing"}</p>
              </div>
              <div>
                <strong>Experience</strong>
                <p>
                  {result.experience_years == null
                    ? "Missing"
                    : result.experience_years +
                      (result.experience_years === 1 ? " year" : " years")}
                </p>
              </div>
              <div className="stack">
                <strong>Skills found</strong>
                <div className="row">
                  {result.skills.map((s: string) => (
                    <Badge tone="blue" key={s}>
                      {s}
                    </Badge>
                  ))}
                  {!result.skills.length && "No skills found"}
                </div>
              </div>
              <p className="muted">
                Compare the extracted fields with the sample. The learning plan
                uses the original profile so you can explore all its skills.
              </p>
              <div className="row">
                <button
                  className="btn primary"
                  onClick={() => go("learning", { candidate_id: id })}
                >
                  <GraduationCap size={18} />
                  View learning plan
                </button>
                <button
                  className="btn"
                  onClick={() => go("jobs", { candidate_id: id })}
                >
                  Job matches
                </button>
              </div>
            </>
          ) : (
            <div className="sample-placeholder">
              <ScanText size={44} />
              <h3>{busy ? "Reading the document…" : "Ready to extract"}</h3>
              <p className="muted">
                Select Parse {format.toUpperCase()} to see the name, email,
                education, experience and skills found in the document.
              </p>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}

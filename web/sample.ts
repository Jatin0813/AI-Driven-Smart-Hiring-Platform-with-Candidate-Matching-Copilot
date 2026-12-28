// The private hosted walkthrough uses only exported, fictional fixtures.
// No endpoint here can write to the installed project or send a visitor's answers.
import type { Row } from "./api";
let cached: Promise<Row> | null = null;
export function samples() {
  return (cached ??= fetch("/showcase.json")
    .then((r) => {
      if (!r.ok) throw Error("Couldn't load the sample workspace.");
      return r.json();
    })
    .catch((e) => {
      cached = null;
      throw e;
    }));
}
let next = 1;
const questions = new Map<number, Row>(),
  attempts = new Map<number, Row>();
function shuffled<T>(rows: T[]) {
  const copy = [...rows];
  for (let i = copy.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [copy[i], copy[j]] = [copy[j], copy[i]];
  }
  return copy;
}
export async function sampleRequest(path: string, method: string, body?: Row): Promise<Response> {
  const fixture = await samples();
  const url = new URL(path, location.origin),
    params = url.searchParams;
  const job = Number(params.get("job_id")),
    id = Number(params.get("candidate_id"));
  const json = (v: unknown) => Response.json(v);
  if (method === "GET")
    switch (url.pathname) {
      case "/api/candidates":
        return json(fixture.profiles);
      case "/api/jobs":
        return json(fixture.jobs);
      case "/api/skill_gap":
        return json(fixture.plans[id + "-" + job]);
      case "/api/analytics":
        return json(fixture.analytics[job]);
      case "/api/analytics/rankings.csv": {
        const columns = [
          "candidate_name",
          "job_title",
          "status",
          "skill_score",
          "experience_score",
          "education_score",
          "interview_score",
          "final_score",
          "coverage",
        ];
        const rows = fixture.analytics[job].rankings.map((r: Row) =>
          columns.map((k) => JSON.stringify(r[k] ?? "")).join(","),
        );
        return new Response([columns.join(","), ...rows].join("\r\n"), {
          headers: { "Content-Type": "text/csv" },
        });
      }
      case "/api/integrations/status":
        return json({ llm_configured: false });
      case "/api/interview/sessions":
        return json(Array.from(attempts.values()).reverse());
    }
  if (path.startsWith("/api/interview/sessions/"))
    return json(attempts.get(Number(url.pathname.split("/").pop())));
  if (method === "POST" && body && path === "/api/interview_questions") {
    const skills = fixture.profiles.find((p: Row) => p.candidate_id === body.candidate_id)?.skills ?? [];
    const target = fixture.jobs.find((j: Row) => j.job_id === body.job_id);
    const required = target?.required_skills || [];
    function rank(q: Row) {
      const has = (values: string[]) => values.some((v) => q.tags.includes(v.toLowerCase()));
      return has(required) ? 3 : has(skills) ? 2 : !q.tags.length ? 1 : 0;
    }
    const pool = shuffled<Row>(fixture.quiz)
      .sort((a, b) => rank(b) - rank(a))
      .slice(0, body.count);
    return json(
      pool.map((q) => {
        const key = next++;
        questions.set(key, { ...q, profile: body.candidate_id, job: body.job_id });
        return {
          question: q.prompt,
          options: shuffled(q.options),
          category: "Multiple choice",
          question_type: "mcq",
          question_id: key,
        };
      }),
    );
  }
  if (method === "POST" && path === "/api/interview_simulation" && body) {
    const q = questions.get(body.question_id);
    if (q && q.options.includes(body.answer)) {
      const key = body.session_id || next++;
      const attempt = attempts.get(key) || {
        session_id: key,
        question_type: "mcq",
        job_id: q.job,
        candidate_id: q.profile,
        created_at: new Date().toISOString(),
        answers: [],
        correct_count: 0,
        answer_count: 0,
      };
      const result = {
        question: q.prompt,
        answer: body.answer,
        correct_answer: q.answer,
        is_correct: q.answer === body.answer,
        explanation: q.explanation,
        session_id: key,
        result_id: next++,
      };
      attempt.answers.push(result);
      attempt.answer_count++;
      if (result.is_correct) attempt.correct_count++;
      attempts.set(key, attempt);
      questions.delete(body.question_id);
      return json(result);
    }
  }
  throw Error("This action requires the installed application.");
}

# Resume parser evaluation data

The parser is heuristic, so use a human-reviewed set of resumes to measure it. Keep this directory private if it contains real resumes or extracted personal data; the evaluation script itself prints aggregate metrics only.

Create a UTF-8 JSON Lines file with one object per resume:

```json
{"resume":"resume_001.docx","expected":{"name":"Alex Example","email":"alex@example.test","phone":"+1 555 010 0110","education":"BSc Computer Science, Example University","experience":"Backend engineer building Python services","experience_years":4,"skills":["Python","SQL"]}}
```

Each `resume` path is resolved relative to the label file's directory by default. You can use `--resumes-dir` to point at a separate private folder. Include whichever `expected` fields you have reliably labelled; `name`, `email`, and `phone` use normalized exact-match accuracy, education and experience use word-token overlap, and skills use exact normalized skill-name precision/recall/F1. Numeric experience reports mean absolute error only where the parser returned a number.

Run from the project root:

```powershell
.\.venv\Scripts\python.exe scripts\evaluate_parser.py --labels C:\private\resume-labels.jsonl --resumes-dir C:\private\resumes
```

Do not use a tiny or unrepresentative sample to claim a general accuracy percentage. Split the labelled data into development and held-out evaluation sets, document the resume sources and consent basis, and report sample size plus field-specific metrics. “Fields found” in the app is a completeness check, not accuracy. Scanned-image PDFs are not OCR processed.

# Ryze Hacks 2026 | Revision by solving method

Draft for joint review · 15 December 2026 · local Claude pilot implemented on the integration branch

## Decisions and scope

**Agreed in the team brief.** Serve students across countries, subjects and education levels revising from exams and tests. Support both quantitative and qualitative tasks. Identify subjects and topics from evidence, rank methods by observed frequency and let students filter, review and practise related questions. Students upload their own PDF papers and answer schemes in pairs. No scraping. AI extracts and groups questions by reusable reasoning. The public web app exchanges JSON, shows evidence from each student's uploads and keeps analyses private. Zach owns the student experience and frontend deployment. Developer B owns extraction, classification, counts, API and backend deployment. Both test the integrated experience.

**Limitations.** No subjects, languages, scan formats or inference accuracy have been validated yet. Preserve accuracy by showing source references and withholding doubtful answers. Neither document defines a numerical accuracy target. Agree on a reviewed test set before making accuracy claims. The repository name does not authorise scraping. The Python-oriented ignore file omits PDFs, upload folders, frontend build dependencies and some local env variants. Agree on exclusions before using real files. Keep secrets and private fixtures outside Git.

**Everything below is proposed.** Follow [AGENTS.md](../AGENTS.md). Maintain persistent agent responses in AGENTS.md. Link them and record formal approvals in [issue #1](https://github.com/pigzania/answers-scrapper/issues/1). Use [PR #2](https://github.com/pigzania/answers-scrapper/pull/2) for this review. Put verification and implementation review in PRs. This proposed document records durable decisions alongside that discussion. Recheck the thread before editing. Never change a shared field on one side alone.

## Joint approval checklist

- [ ] A. Scope, ownership and stack below, including whether a missing scheme is allowed.
- [ ] B. Result v1, mixed-subject metadata, rubric representation, nulls, provenance, classification states, duplicate and counting rules.
- [ ] C. Multipart pairing, asynchronous lifecycle, private access, errors and limits.
- [ ] D. Hosting, provider data handling, retention, budget and diagram support.
- [ ] E. Test corpus, accuracy thresholds, demo criteria and owners of shared files.

Both developers record accept or amend for A–E on the issue. Record any amendment with rationale, affected clients, migration and tests. Update this draft and obtain both approvals before dependent work. Proposed shared files after approval are `contracts/result.schema.json`, `contracts/openapi.yaml` and synthetic `contracts/examples/`. B drafts the contracts, Zach drafts examples, both review. Zach maintains this plan. Use separate task branches and link overlapping changes.

## Architecture and student journey

| Owner | Boundary | First release |
|---|---|---|
| Zach | `frontend/` | React, Vite, TypeScript, lightweight CSS, KaTeX with trust disabled, accessible bars with numeric tables. One analysis client with separate fixture and HTTP sources. |
| B | `backend/` | Python FastAPI, Pydantic validation, PDF text/layout extraction, Claude for structured reasoning and selected visual pages. Deterministic reconciliation and aggregation after model output. |
| Both | `contracts/`, deployment | Serve the built UI and API under one HTTPS origin on one long-running instance. Start with a bounded in-process queue and private temporary storage. No account system or database. |

1. **Upload.** Accept mixed subjects and levels in one batch without a mandatory selector. Infer labels from the paper, scheme and question context. Add, replace or remove explicitly paired rows. Show per-file validation and totals. Allow a missing scheme with a warning. Distinguish upload progress from processing stages. Preserve selected rows on recoverable errors. Never silently substitute examples on failure. Label every fixture view “Demo data · synthetic examples” and keep uploads out of demo mode.
2. **Dashboard.** Show analysed vs submitted papers, extracted question units, confirmed patterns and warnings. Rank by occurrences and show coverage alongside. Show subject and topic breakdowns. Derive topic counts, known marks with missing count, and per-paper/year trends from the same units. Keep unknown years separate. Label results “Across your uploaded papers” and avoid predictions.
3. **Logic explorer.** Open a ranked method to see its topic, description, ordered steps, occurrences, coverage and linked questions. Preserve the selected method when opening the bank.
4. **Question bank.** Search text, method and question number. Combine subject, education level, topic, method, paper, year, school and mark filters. Show shared stem, part, marks, source filename/page, method links and independently revealable worked answer or source rubric with its source. Distinguish marking criteria from a worked answer. Explain unavailable content. Include empty, partial, expired and retry states. Test keyboard use and narrow layouts with long equations, prose, source extracts, tables and rubrics.
5. **Practice.** Reuse the question view with steps and answers hidden independently. Add session-only completion and mastery after the core demo works.

## Result v1 candidate

Synthetic complete example for one paper. The enclosing HTTP job carries status separately. All listed keys are required except `template_groups`. IDs are opaque nonempty strings unique within their collection. Text is plain Unicode with optional inline `\\(...\\)` or display `\\[...\\]` math in JSON. Render unsupported expressions as text. Never render raw HTML.

```json
{
  "schema_version": "1.0",
  "papers": [
    {
      "id": "P1", "subject": "Mathematics",
      "school": null, "year": 2025, "filename": "paper.pdf",
      "answer_scheme_filename": "scheme.pdf", "status": "analysed",
      "duplicate_of": null
    }
  ],
  "questions": [
    {
      "id": "Q1", "paper_id": "P1", "question_number": "5(a)",
      "subject": "Mathematics", "answer_kind": "worked_solution",
      "stem": "Consider y = x² and y = 2x.", "topic": "Integration",
      "question": "Find the enclosed area.", "question_status": "readable",
      "answer": "Solve x² = 2x to get 0 and 2. Integrate 2x − x² from 0 to 2 to obtain 4/3.",
      "answer_status": "matched", "marks": 5, "logic_ids": ["L1"],
      "classification_status": "confirmed", "source_page": 4, "answer_source_page": 6
    }
  ],
  "logic_patterns": [
    {
      "id": "L1", "name": "Area between curves", "topic": "Integration",
      "description": "Find the area enclosed by two graphs.",
      "steps": ["Equate the functions", "Solve for the bounds", "Identify the upper graph", "Integrate upper minus lower"],
      "question_ids": ["Q1"], "frequency": 1, "distinct_paper_count": 1
    }
  ],
  "warnings": []
}
```

| Field group | Types and constraints |
|---|---|
| Root | `schema_version` literal string “1.0”. Four arrays of objects as shown. Reject unsupported versions with an explicit UI message. |
| Papers | One row per submission. `id` echoes the client row ID. Filename is a string. Education level and subject are nullable free-text strings, null for mixed or unknown values. School and scheme filename are string or null, year integer or null. Status is `analysed`, `duplicate` or `failed`. Only duplicates have a non-null `duplicate_of` pointing to the canonical paper ID. |
| Questions | ID, paper reference and original number including part path are strings. Subject, stem, primary topic, question and answer are string or null. Marks are nonnegative integer or null. Pages are one-based PDF start pages or null. Optional `source_pages`, `stem_source_pages` and `answer_source_pages` retain full page references, and optional `section` distinguishes restarted numbering. Unknown never means zero. |
| Evidence | `question_status` is `readable` or `unreadable` (null question). `answer_status` is `matched`, `mismatched`, `missing`, `unreadable` or `uncertain`. Only matched answers have non-null text. Required `answer_kind` is `worked_solution`, `model_response`, `answer_key` or `rubric` when matched and null otherwise. Paper-level `answer_scheme_status` reports `matched`, `mismatched`, `unverified` or `missing`; mismatch warnings identify papers and protect the question bank from unsupported answers. Preserve source criteria and alternatives verbatim where possible. Never generate a missing answer. Unreadable units require a known locator. Otherwise issue a paper warning. |
| Methods | `classification_status` is `confirmed`, `uncertain` or `unclassified`. Only confirmed units carry nonempty `logic_ids` (unique string references). Withhold doubtful links and warn. Pattern ID, name and description are strings. Topic is a nullable string for methods spanning topics. Steps are ordered strings. Question IDs are unique strings. Both counts are nonnegative integers. |
| Templates | Optional `template_groups` uses the [shared schema](../contracts/template-groups.schema.json). Omit the field when classification is unavailable. Return `[]` when it ran and confirmed no groups. Question IDs are unique per group and across groups. Each group contains readable questions in one subject and topic from at least two distinct analysed, nonduplicate papers. Derive question and paper counts separately from membership. A question can also have method links and still counts once in the bank. |
| Warnings | Each has `code` and safe `message` strings plus nullable string `paper_id` and `question_id`. Examples include `diagram_unavailable`, `duplicate_paper`, `missing_scheme` and `unreadable_page`. No raw provider errors. |

### Subject inference and method equivalence

Use document headings and explicit level labels first. Check each question against its stem, section, wording and matched scheme. Return the question's own primary subject and topic for filtering, even when the paper is mixed. Use consistent free-text labels within the batch without a fixed curriculum. Leave ambiguous fields null and emit scoped warnings such as `mixed_subjects`, `uncertain_subject`, `unknown_level` or `uncertain_topic`. Keep unknowns visible. Level is paper-wide in v1, so mixed-level papers cannot be filtered by individual part level. A single primary label also loses secondary disciplines. Review these tradeoffs under B.

Compare the goal, necessary evidence, operations and success criteria. For example, history and literature tasks may share a method if both require identifying a claim, contrasting two passages, weighing counterevidence and justifying a judgement. A task about source reliability requiring provenance checks needs a separate method. Broad verbs like “evaluate” are insufficient. Retain meaningful domain constraints and flag uncertain links. A rubric can permit several valid approaches. Avoid imposing a single order on optional alternatives or counting every permitted approach as required.

### Counting and classification

- Count each independently answerable leaf once. For 5(a)(i), 5(a)(ii) and 5(b), count three. Carry shared context in stem. Count an unsplit question once. Never add parent marks to child marks or guess a split. Count readable units even without an answer. Show unreadable placeholders separately and exclude them from totals and patterns.
- Deduplicate identical paper bytes within a job before extraction. Prefer a paired copy, warn on conflicting schemes and withhold disputed matches. Flag suspected rescans for review. Collapse repeated extraction of the same source part, preserving distinct occurrences in different papers. Only analysed papers enter the coverage denominator.
- Treat question logic IDs as authoritative. Derive reverse links and counts server-side and validate both directions. Frequency equals distinct linked question IDs. Coverage equals distinct linked paper IDs divided by analysed papers. Show unavailable for zero denominator. Keep headline coverage batch-wide and label it as such. Bank filters narrow question rows only. A multi-method unit contributes once to each method and once to overall questions and marks. Method totals can exceed question totals.
- Compare objectives and required operations across the whole batch. Reuse one canonical ID within a result even if constants or phrasing differ. Cross-run ID stability is deferred. Area between x² and 2x and area between x² + 1 and 3x + 1 share the same steps. Integration by parts and volumes of revolution need distinct methods. Link multiple methods only when each is actually required.
- Test oracle: P1 has two area parts, one also requiring integration by parts. P2 has one area part and one volume part. A duplicate P1 adds nothing. Expect four units, area frequency three across two papers, parts one and volume one. Removing an answer alone must not change confirmed counts.

## Backend Agent Handoff

Developer B, review A–E before building. Append the numbered review, A–E verdicts, disagreements, simpler alternatives and required changes in [Backend Handoff](../AGENTS.md#backend-handoff) and reference it in issue #1 when published. Only after joint approval and authorisation, own PDF ingestion, extraction, answer matching, subject, level and topic inference, AI reasoning, consistent grouping, frequency validation, JSON and API delivery, failure handling, backend tests and deployment instructions. Start with one pair, then demonstrate reuse across two. Treat PDF text as untrusted content and keep model access independent of tools and secrets.

### Proposed minimum API

Upload and start in a single request. Poll the same resource for progress and final results. No separate file store or start endpoint is needed. All responses are JSON. Errors use `{"error":{"code":"invalid_pdf","message":"Replace the PDF.","paper_id":"P1","retryable":false}}`. Code and message are strings, paper ID nullable string, retryable boolean.

| Method and path | Input | Success | Errors and limits |
|---|---|---|---|
| GET `/api/v1/health` | No body | 200 `{"status":"ok"}` | 503 unavailable. No AI request. Target 2 s timeout. |
| GET `/api/v1/similarity-defaults` | No body | 200 with the server defaults for `question_similarity`, `answer_similarity` and `max_pairs` | No AI request. `max_pairs` is null when there is no limit. |
| POST `/api/v1/analyses` | Multipart manifest and PDF parts below | 202 `{"analysis_id":"A1","access_token":"opaque","status":"queued","poll_timeout_seconds":900}` | 400 malformed manifest, 413 too large, 415 unsupported type, 422 invalid pairing, corrupt or encrypted PDF, 429 queue full, 503 unavailable. Up to 20 question papers, with one optional answer sheet per paper. 10 MiB and 100 pages per PDF, and 200 MiB total file bytes. |
| GET `/api/v1/analyses/{analysis_id}` | Path ID string, Authorization header with Bearer access token, no body | 200 job object below, including result when complete | 401 missing token, 404 unknown or wrong token, 410 known expired job, 429 excessive polling, 503 unavailable. Poll every 3 s, honour Retry-After, stop on terminal status. Processing budgets scale with the uploaded page count. Results expire 30 min after completion. |

Multipart text field `manifest` contains JSON such as

```json
{"papers":[
  {"id":"P1","paper_field":"paper_1","answer_scheme_field":"scheme_1"},
  {"id":"P2","paper_field":"paper_2","answer_scheme_field":null}
]}
```

To append a new batch, include the optional `base_result` file part containing a saved v1 analysis JSON. The server validates the archive, assigns distinct IDs to the new papers and analyses only the new PDFs. Existing evidence and confirmed groups remain available. Cross-batch template review uses local vectors to find groups involving a new question within the same subject.

No subject or level input is required. Unknown labels produce warnings in results and never reject an otherwise valid PDF. Each non-null field reference names exactly one unique binary part. Reject missing, reused or extra parts and duplicate row IDs. Validate file contents server-side. Sanitize display names. Do not pair by filename.

For a PDF containing both questions and answers, send `"answers_in_paper": true` and `"answer_scheme_field": null` on that row. Upload the PDF once. A row may use either the combined mode or a separate answer sheet. Both extraction stages use the PDF's original page numbers in combined mode.

```json
{"analysis_id":"A1","status":"processing","stage":"matching","result":null,"error":null}
```

Status is `queued`, `processing`, `completed` or `failed`. Stage is `locating_sections`, `extracting`, `extracting_schemes`, `matching`, `classifying`, `aggregating`, `grouping_topics`, `embedding` or `reviewing_templates` during processing and null otherwise. The processing clock starts when the job leaves the queue. The upload response includes a polling allowance that covers both queueing and processing. Completed jobs have the v1 result, including warnings for partial success. If all papers fail or time expires, return failed with the inner error object and null result. All other errors/results in job objects are null. Retry polling on transient failures without resubmitting. After a lost upload response require an explicit retry to avoid duplicate AI costs.

Use an unpredictable per-job token held in browser memory only. No tokens in URLs, shared caches or logs. Set no-store on private responses. Delete source files after processing or failure and clean abandoned jobs. Warn that refresh loses access and instance restarts lose jobs. Verify host request limits, concurrency, model quotas, provider retention and student consent before public use. Configure the Claude model and Anthropic API key on the server. The upload manifest contains paper and scheme pairing information and may include a `similarity` object with per-analysis overrides. Supported keys are `question_similarity` and `answer_similarity` from −1 through 1 and optional `max_pairs` from 1 through 1000. The default search includes every pair that meets either similarity cutoff. Omitted values use the server defaults. Use synthetic data until privacy and cost decisions are settled.

### Questions for B

1. Which stack and worker model do you recommend for the deployment target?
2. Can you produce and validate v1 exactly as written? List field-level changes.
3. How will you preserve formulas, handle scans and flag diagrams that cannot be displayed?
4. How will you align nested parts with scheme numbering and detect ambiguous matches?
5. How will you reconcile equivalent procedures and distinguish similar-looking methods across subjects? Explain subject, level and topic inference, rubric evidence and multi-method links.
6. How will you detect duplicate papers, rescans and repeated extraction of a part? Verify frequency and paper coverage.
7. Can upload/start and status/result stay combined? Provide an example if you prefer another flow.
8. How will partial failures, absent answers and uncertain classifications map to the states above?
9. Where will the backend run, and how will you configure secrets, cleanup and the frontend origin?
10. What file limits, latency, estimated API cost per pair, pricing assumptions or rendering constraints must Zach expose?

## Prioritised delivery and verification

| Priority | Zach | Developer B | Joint exit check |
|---|---|---|---|
| P0 Coordination | Review display fields and synthetic cases | Review API feasibility and provider limits | Both approve A–E and validate shared examples against the contract before dependent work. |
| P1 Parallel | Build mixed-subject synthetic practice flow, pair validation, stages, dashboard, explorer and bank | Extract one pair with source evidence, then reconcile two across disciplines, validate counts and expose endpoints | Both clients use identical keys and types. Check quantitative and qualitative examples, the counting oracle, missing answers, invalid PDFs and distinct same-topic methods. |
| P2 Integration | Connect HTTP client, handle failures and empty states, check mobile and math | Verify isolation, cleanup, duplicate handling, timeouts and partial results | Upload two pairs through the UI. Verify actual counts, linked steps, filters, question and solution against sources. A second session cannot read the first job. |
| P3 Release | Build production UI, test keyboard and mobile, prepare demo | Document environment, deployment, limits, restart behaviour and health check | Run on public URL without manual JSON. Manually review unseen permitted papers for extraction, answer matches and false groupings against agreed targets. Record results in PR. |
| P4 Optional | Completion and mastery tracking | Enhanced diagram support and rescan detection | Add only after release checks. |

### Proposed release acceptance criteria

- Upload two or more permitted pairs in a single session on the deployed site. Include different subjects and levels, a numerical answer and an open response with a rubric. Require no preset subject or manual JSON transfer.
- Check matched text, references, metadata and missing values against human labels. Test a mixed paper, ambiguous level, scans and conflicting schemes. Review extraction and grouping errors separately by subject and response type. Agree on thresholds before release.
- Demonstrate one valid recurring method, a same-topic counterexample and a multi-method part. Check duplicate and missing-answer counts against the example above.
- Filter by subject, topic and method, inspect steps and sources, practise and reveal the correct evidence. Verify private access, failed uploads and recovery on desktop and mobile. Record actual results and observed limitations in the PR.

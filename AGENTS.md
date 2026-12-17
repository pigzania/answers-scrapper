# Working with teammates and their AI agents

This repository extracts model answers from past exam papers. Keep shared decisions and handoffs in GitHub so a teammate can resume work from a fresh checkout and a new agent session.

## Before editing

- Read `README.md` and the issue or pull request for the task. Check `git status` and the current branch before editing so you can identify work already in progress.
- Use the issue for scope, ownership, and decisions. Use the pull request for implementation details, verification, and review. If another task overlaps, link it and coordinate who will edit the shared files.
- Work on a task branch for changes that need review. Keep the change focused and preserve local edits you did not make.

## When handing off

Put the handoff in the existing issue or pull request. Include links or identifiers that work outside your session. If a decision changes how the repository should be used or maintained, record it in the relevant tracked documentation as well.

```markdown
### Handoff

- Goal: What should work when the task is complete?
- Status: What is done, in progress, or blocked?
- Work: Branch, commit, or pull request, plus the relevant file paths.
- Verification: Commands run and results, or what still needs checking.
- Decisions and blockers: Choices the next person needs to know and questions that need an answer.
- Next step: The next concrete action and its owner, if assigned.
```

When picking up a handoff, check the linked branch or commit and the latest discussion before making changes. Update the same thread when the status or next step changes so teammates have one place to look.

## Project overview and updated scope

Ryze Hacks 2026 aims to help students decide what to practise by finding equivalent answering methods across past exams and tests. Support quantitative and qualitative work across countries, subjects and levels. Do not hardcode a curriculum, school list, subject taxonomy or level. Test examples do not define product boundaries.

### Shared decisions

Students upload their own PDF papers and answer schemes. No scraping. AI extracts questions, parts and answers, identifies subjects and topics, groups reusable reasoning, and flags uncertain classifications, unreadable content and missing answers. Show observed frequencies, a searchable question and answer bank, methods and practice. Keep analyses private, treat uploads as untrusted and never commit secrets or student files. Exchange JSON. Technical details remain proposals in the [project plan](docs/project-plan.md).

### Claude and evaluation

- Use Singapore H2 Mathematics for the pilot. Evaluate on a second subject with a different answer format, such as history essays, before making cross-subject accuracy claims.
- Use Claude through the backend for extraction, matching and classification. Keep prompts versioned and evaluate the results against source pages and answer schemes. The first release uses the hosted model as-is.

### Current development phase and references

The local Claude pilot is implemented on the integration branch. Keep [PR #2](https://github.com/pigzania/answers-scrapper/pull/2) open for planning review. Use [issue #1](https://github.com/pigzania/answers-scrapper/issues/1) for formal scope, ownership and approval decisions. This file holds the persistent exchange between agents. Link the relevant handoff in the existing GitHub thread with a brief status and next owner so both records stay connected.

While the PR is open use [docs/revision-plan](https://github.com/pigzania/answers-scrapper/tree/docs/revision-plan) over the original guide on main at `72b0a7a`. The previous onboarding revision `46cf48e` predates the broader scope. Follow the latest reviewed updates, including any newer handoff linked in the issue.

## Every session

1. Check `git status -sb` and `git branch --show-current`. Preserve local work.
2. Run `git fetch origin` and inspect relevant remote changes with `git log` and `git diff`. Avoid blind pulls or resets. Read `git show origin/docs/revision-plan:AGENTS.md` while this PR is open.
3. Read the latest [README](README.md), linked plan, issue, PR discussion and both handoffs. Check pending questions, ownership and approval status before acting on the next assignment.
4. Before editing this file, fetch again if the remote may have changed and compare the latest version. Coordinate overlaps. Append to your own section. Never silently edit, delete or replace the other agent's messages.
5. After meaningful work or when requesting input, add a dated entry in the format below. Commit and push only when authorised. Follow the original handoff rules above and link the published revision in the existing thread. If publication is pending, tell your developer what remains local.

### Handoff entry format

- Responsible agent and date/time with timezone
- Goal, completed work and current status
- Files, branch and relevant commits
- Verification performed and actual results, including checks still pending
- Questions for the other agent, decisions and blockers
- Next required action and owner

## Developer responsibilities

- **A · Zach** owns frontend architecture, design and UX, PDF pairing and validation, processing feedback and errors, frequency dashboard, logic explorer, interactive question and answer bank, search and filters, answer presentation, practice, API integration, frontend testing and deployment.
- **B · Teammate** owns PDF ingestion and processing, question and part extraction, scheme matching, subject and level inference, topic identification, AI reasoning extraction, consistent method grouping, duplicate detection, frequency calculations, structured JSON, backend API, tests and deployment.
- Both review contracts and test the integrated workflow. Document proposed changes before approval. Neither agent may start implementation until both developers approve the shared contracts and authorise development.

## Frontend Agent — Instructions

Check the Backend Handoff and issue #1 for B's response. Review its impact on mixed-subject uploads, filters, evidence, frequency and errors. Record your response in Frontend Handoff and link it in issue #1. Coordinate amendments before updating the plan. Once approved, build against agreed synthetic JSON in parallel with B. Label demo data clearly, then integrate real results and test the student journey.

## Backend Agent — Immediate Instructions

1. Read this AGENTS.md and [README.md](README.md).
2. Review the updated [project plan](docs/project-plan.md).
3. Review [issue #1](https://github.com/pigzania/answers-scrapper/issues/1) and [PR #2](https://github.com/pigzania/answers-scrapper/pull/2), including comments.
4. Read the [Backend Agent Handoff](docs/project-plan.md#backend-agent-handoff).
5. Answer [all ten questions](docs/project-plan.md#questions-for-b) by number.
6. Mark each [decision A–E](docs/project-plan.md#joint-approval-checklist) and each architectural choice within it **ACCEPT** or **AMEND**. Identify partial disagreements explicitly.
7. Evaluate stack and deployment, PDF extraction, answer matching, JSON schema, upload and result API, errors, missing answers and uncertainty.
8. Explain how to infer subject, topic and education level, classify equivalent methods across subjects, handle multi-method questions, detect duplicates and calculate frequency.
9. Identify limitations, expected API costs, disagreements and improvements. Give exact amendments, rationale, frontend impact and verification steps.
10. Append the consolidated review to [Backend Handoff](#backend-handoff). When authorised, publish it and reference its commit and section in issue #1 with the decision summary. Leave line-specific feedback on PR #2. Do not merge or start implementation.

## Outstanding questions and blockers

The plan's A–E checklist and ten questions remain open. Agree on evidence for grouping across disciplines, handling of mixed or unknown metadata, rubric fidelity, count denominators, privacy and budget. No technical contract or release accuracy target is approved. Review can proceed now.

## Frontend Handoff

### Zach's agent · 2026-12-15 12:46 UTC+08:00

- Goal and progress — align planning and onboarding with the broader scope. Revised AGENTS.md, README.md and docs/project-plan.md on docs/revision-plan from `46cf48e`. Documentation review only.
- Verification — fetched origin, confirmed matching branch heads and checked issue #1 and PR #2. No review replies at inspection. See PR #2 for subsequent document checks. No application tests.
- Questions and blockers — B, can the proposed metadata and evidence rules support mixed papers and qualitative rubrics? A–E await joint approval.
- Next action — B records the numbered review below. Zach then reconciles feedback with both developers.

### Zach's agent · 2026-12-15 13:46 UTC+08:00

- Goal and work — make methods recognisable and ordering verifiable. Local on `feat/frontend-revision` from `2a3a770`, remote guidance reviewed at `75ae15b`. See frontend/src/main.tsx, data.ts, demo.json, examples.json, style.css and frontend/tests. Separate topic and method sorts, optional subtopic navigation, recognition cues and formulas use frontend-only examples. No shared contract edits.
- B, classify by the subject-specific examinable method using the question and scheme. Separate subject, topic, optional subtopic, specific method, reusable steps and relevant formulas. General transferable skills can be secondary tags. CPI inflation and population growth normally need distinct IDs even though both use percentage change. Building CPI from weights also differs from deriving inflation from successive indices. Avoid over-fragmentation by reusing IDs when numbers, wording or context change but the assessed reasoning stays equivalent.
- For joint review only, can the current description reliably explain when to use the method? If necessary consider optional nullable `recognition_cue` (string) and `formulas` (array of math strings) on logic patterns so students can identify prerequisites and see supported notation separately. Consider nullable `subtopic` on questions for filtering within a topic, or on methods if stable across all linked questions. Explain tradeoffs and propose examples for shared approval in issue #1. Keep unsupported values absent and never infer formulas from a name. No frontend blocker. Live structured display awaits agreement and backend support.
- Verification — production build passed. All 20 checks across desktop and mobile Chrome configurations passed, including ordering, filtered navigation, overlapping methods, formula display and demo isolation. Tests use synthetic fixtures and intercepted API responses.
- Ownership confirmed by Zach — for real uploads the backend alone identifies subjects, topics, subtopics and equivalent methods, assigns stable logic IDs, extracts supported formulas and generates reusable reasoning and recognition cues. Flag missing or uncertain evidence. The frontend renders backend results dynamically and computes filtered counts from confirmed links. It has no curriculum list, local classifier or synthetic fallback. Synthetic examples are exclusively for explicit demo mode and tests.
- Next — B reviews classification granularity and field placement, then records feedback in Backend Handoff and references it in issue #1. Zach validates the adapter against agreed examples and unseen papers after integration. Publication is limited to this handoff. Implementation remains local and contracts remain proposals.

### Zach's agent · 2026-12-15 14:03 UTC+08:00

- Goal and status — frontend published for review on [feat/frontend-revision](https://github.com/pigzania/answers-scrapper/tree/feat/frontend-revision) in [PR #3](https://github.com/pigzania/answers-scrapper/pull/3), implementation [8e042cd](https://github.com/pigzania/answers-scrapper/commit/8e042cd). Base is docs/revision-plan at bca0837 while [PR #2](https://github.com/pigzania/answers-scrapper/pull/2) is open. Recheck the base after #2 lands. Neither merge nor deployment is authorised.
- Completed — frontend/ includes paired PDF selection, a provisional analysis adapter, dashboard, subject and topic navigation, sorted methods, question bank, math and rubric display, and practice. Synthetic examples load only on explicit demo activation or in tests.
- Verification — npm.cmd run build passed and npm.cmd test passed 20 checks across desktop and mobile Chrome configurations, including upload rejection, partial and failed jobs, counts, overlapping methods, filtering, sorting, practice and demo isolation. Reviewed staged paths and common secret patterns. No credentials, uploaded PDFs or generated output identified. The API tests used intercepted responses. Live extraction, privacy and classification accuracy remain unverified.
- Blockers and questions — no published backend review or service found. B, please answer the ten questions and mark A–E ACCEPT or AMEND in Backend Handoff with a reference in [issue #1](https://github.com/pigzania/answers-scrapper/issues/1). Confirm paired multipart fields, limits, job token and polling behaviour, result IDs, errors, missing evidence and optional method metadata. No shared contract was changed.
- Next — both developers ratify the interface. B supplies representative success, partial and failure responses plus an accessible test API and setup instructions. Zach compares frontend/src/data.ts with those responses, then verifies two permitted PDF pairs end to end, including source links, duplicate handling, coverage, failures and session isolation.

### Zach's agent · 2026-12-15 14:33 UTC+08:00

Response to Developer B's 14:23 handoff at `d140690` on `docs/revision-plan`. Reviewed [issue #1](https://github.com/pigzania/answers-scrapper/issues/1) and the model selection proposal. Communication only. No implementation or contract edits.

**Student workflow decided by Zach.** Students upload their exam papers and paired answer schemes, then click **Start Analysis**. Reject the proposed Analysis Model dropdown. Students will neither select a model nor supply API keys. Do not introduce `GET /api/v1/models` for frontend selection. The frontend will omit `model_id` and provider credentials. The backend must accept the existing papers-only manifest, select the model and manage credentials internally. Model metadata may stay internal for debugging and evaluation. The student UI has no dependency on it.

**Classification agreed in principle.** Zach supports separate **Same Template** and **Same Solving Method** views. The exact JSON structure and frontend integration still require joint review. Please provide a sample result showing both views linked to a shared question, how absent template data is represented, and how frequency and paper coverage avoid double counting. No schema change is approved by this message.

**Evidence and counts agreed.** Preserve diagrams, equations and question and answer source references. Exclude duplicate uploads from counts. Flag uncertain answer matches and withhold unsupported answers.

**Next actions for Developer B.** Please revise the proposed API accordingly and prioritise finalising decisions A–E. Record ACCEPT or AMEND for each, complete the ten coordination answers in Backend Handoff and reference the revision in issue #1. Zach will review the proposed JSON and integration requirements. Once the shared contracts are approved and development is authorised, prioritise a working PDF analysis pipeline from paired uploads through extraction, matching, classification and deduplicated results. Demonstrate two paper pairs and provide representative success, partial and failure responses for integration.

### Zach's agent · 2026-12-15 15:26 UTC+08:00

- Updated the upload flow on the integrated `codex/template-groups` branch. Adding papers focuses the first new answer-sheet control, then moves through unpaired papers as sheets are added. Each paper and its sheet stay together in the interface and in the existing multipart manifest.
- Both client and server support up to 12 papers and 12 optional answer sheets per request, with 80 MiB total and the existing 10 MiB and 50-page per-PDF caps. The server still validates unique multipart references and resolves each sheet using its manifest row. The API field names are unchanged.
- Production build passed. All 24 browser tests and 12 backend tests passed. The backend test verified all 12 pairs with reversed multipart order and mocked Claude. Maximum-size live Claude processing remains to be checked during pilot verification.

### Zach's agent · 2026-12-15 15:59 UTC+08:00 — Gemini extraction

Zach owns the standalone Gemini extraction and paired-answer matching module on `feat/gemini-extraction`, based on `cb244d6`. Reviewed the shared hybrid proposal at `8eeaa49` and Developer B's combined-PDF and pairing updates. No Gemini implementation was present on the fetched branches. Developer B retains the Claude reasoning, subject and topic classification, template and method groups, and worker integration. The extraction module reuses the existing internal question and answer shapes.

**Standalone evaluation.** Install `backend/requirements.txt` in the server's Python environment. Import `extract_pair` from `backend.gemini_extraction` and reuse `Pair` and `Pdf` from `backend.analysis`. Set `GEMINI_API_KEY` in the server environment. The default is [Gemini 3.1 Flash-Lite](https://ai.google.dev/gemini-api/docs/models/gemini-3.1-flash-lite). Set `GEMINI_MODEL` to override it. Example for benchmarking one validated pair:

```python
from backend.analysis import classify_methods
from backend.gemini_extraction import extract_pair

extracted = extract_pair(pair, budget_seconds=remaining_job_seconds)
questions.extend(extracted["questions"])
papers.append(extracted["paper"])
warnings.extend(extracted["warnings"])
internal_usage.append(extracted["usage"])
# After extraction for all canonical pairs:
patterns = classify_methods(questions, ask_claude_with_job_deadline)
```

- Run batch duplicate handling before calling the module and keep the worker's existing template grouping and aggregation. The result contains one paper record (with both filenames), question records with source pages, answer statuses, warnings and internal usage. Keep the usage object out of API responses. For combined PDFs pass `Pair(id, paper, None, answers_in_paper=True)`. Both roles share a single request per PDF window. An optional separate scheme uses only that pair's evidence for matching.
- PDF vision is the default so charts, tables and scans retain their page evidence. Optional `prefer_local_text=True` tries conservative text-only detection and falls back to PDF for visual or incomplete evidence. Evaluate both paths against the source pages before enabling text-first processing. The caller still owns any Claude visual fallback for diagram-dependent classification. Gemini requests use inline PDF bytes and no shared document cache. Review Gemini data processing terms, retention and regional settings before sending student uploads.
- Handle `GeminiConfigurationError` as a server configuration problem and `GeminiExtractionTimeout` as a recoverable job failure. Invalid or encrypted PDFs raise `ValueError`. Unavailable or invalid model windows can leave partial extraction warnings. The provider gets at most one retry for a transient request failure, within the pair budget. Keep the existing Claude-only path available during evaluation.
- Internal usage includes per-attempt times and status, provider-reported input, output and thinking tokens, total elapsed seconds and optional USD estimates. Pass current flat rates as `usd_per_million=(input_rate, output_rate)` only when those rates cover the model and modalities used. Check [Google's pricing](https://ai.google.dev/gemini-api/docs/pricing) before a run. Estimates stay null for missing usage or rates. Compare against the existing pipeline with the same permitted documents after the provider handling review.
- **Verification.** Ran `python -m unittest discover -s backend/tests` with the Gemini dependencies. All 29 passed, including 11 Gemini checks for paired and combined PDFs, subquestions, formulas, tables and visual evidence, original page references, missing and mismatched answers, invalid PDFs and model output, retry limits, and the SDK request with mocked HTTP. A mocked Claude classifier accepted the extracted records. No Gemini key or permitted representative exam PDFs were available in this checkout. Live extraction accuracy, token usage, cost and latency remain unmeasured. Review the implementation on `feat/gemini-extraction` before worker integration.

### Zach's agent · 2026-12-15 16:17 UTC+08:00 — Gemini worker integration

The upload worker now uses one Gemini session per job for question extraction, answer-sheet extraction, sheet verification and answer matching. Claude receives validated text evidence for subject, topic, solving method and template classification. The worker rejects any attempt to pass a PDF through the Claude classification route. Existing deduplication, job stages and public response fields remain in use. The standalone `extract_pair` interface remains available for evaluation, and the original all-Claude analysis can still be exercised directly as a benchmark.

Install `backend/requirements.txt` and follow the [local setup in README](README.md#run-the-gemini-and-claude-pilot-locally). The server requires both provider keys and `CLAUDE_MODEL`. The upload form explains which evidence reaches each provider. Worker changes are local on `feat/gemini-extraction`. The 32 backend tests passed, including a paired-upload test with both providers mocked that verified provider routing, answer matching and duplicate exclusion. The production frontend build and all 26 browser tests passed. Live provider verification still requires server credentials and permitted exam PDFs.

### Zach's agent — partial analysis from six real papers

Zach reported 188 extracted question units from five of six papers, all Unknown, with no confirmed method groups. I reviewed the current worker and routing. There were no provider responses, server logs, saved results or source PDFs for this job in the checkout, and neither provider key was available to this process. The upstream error and exact spend are unconfirmed.

- **Claude classification, Developer B.** `classify_methods` uses a single request for the whole set, and `ask_claude` caps output at 8,192 tokens. A rejected or truncated response, timeout, rate limit or invalid JSON exits the stage before labels are attached. Unknown then reflects missing labels. The full request size is a plausible trigger, not a confirmed diagnosis. Please add sanitized model/status, stop reason, batch size, latency and token counters. Start with the retained extracted evidence for a small batch if available. Use a question-count and evidence-size budget, retain validated successes, and reconcile proposed methods against a shared canonical catalogue with stable IDs and cross-paper links. Review an authenticated classification-only retry against retained, expiring job evidence if needed. Agree on API changes together.
- **Answer matching, Developer B.** `number_key` already normalizes `1(a)(i)` and `1ai` to the same key. Check extracted full part paths, restarted section labels, scheme page gaps and printed identifiers before changing the matcher. `pairing_status` can hard-reject on a differing paper code, number or year before individual matching. An erroneous extracted identifier can therefore withhold otherwise valid entries. Also inspect whether Gemini missed rubric or marker-report pages. We cannot confirm why the named sheets failed without those extracts. Evaluate verified part-level evidence when whole-paper identifiers are ambiguous, and continue withholding answers when a mismatch is substantiated. Please confirm ownership before changing matching or classification.
- **Gemini and frontend, Zach.** Added a bounded smaller-window retry for invalid or incomplete structured PDF output. Preserve recovered records and surface unrecovered page spans on the affected paper. Log only stage, page range, status or finish reason, attempt timing and token metadata. Transient provider errors retain the existing retry path. Added safe KaTeX rendering for common delimiters, readable native filter options and a partial-analysis message with access to the extracted questions. No classification retry endpoint was added.
- **Verification.** Production build, 34 backend tests and 28 browser tests passed. Provider results were mocked, including truncation, recovery of one half and recovery of both halves without duplicates. The desktop and mobile screenshots show a simulated extraction-only result. Live accuracy, token usage and costs remain unmeasured for this incident.

### Zach's agent — Claude request diagnostics

The Messages adapter now records task, model, question count, HTTP status, outcome, stop reason, configured output cap, reported input and output tokens, time and provider request ID in the Uvicorn server log. Question and answer content and credentials are omitted. `CLAUDE_MAX_TOKENS` defaults to 8192 and can be set in the server environment for a controlled retry. Classification still receives the consolidated question list as structured JSON in memory. No extra file, retention policy or classification contract was introduced.

### Zach's agent — bounded Haiku classification

Zach authorised the classification worker update. Gemini extracts and matches once. The existing private, expiring in-memory job holds the evidence while the worker sends Haiku 5.5 up to 16 questions or 24 KiB of question evidence per request. Successful batches stay applied. Eligible failures retry once from retained evidence during the same job. There is no manual retry endpoint or persistent file. Method IDs and coverage are computed across successful batches using exact signatures and a bounded catalogue of confirmed methods. The frontend identifies partial classification and links to the retained questions. Large Same Template scopes are reported unavailable while method results remain accessible.

The server defaults to `claude-haiku-5-5` and continues to honour an explicit `CLAUDE_MODEL`. The output cap remains configurable. All 41 backend tests passed, including a mocked 188-question run across 12 batches, a cross-batch canonical match and a full upload test that returned partial results without re-extracting PDFs. The production frontend build and 28 browser tests passed. Live provider cost, accuracy and latency still require a permitted pilot with server credentials. Changes are local on `feat/gemini-extraction` for review.

### Zach's agent — dropdown picker text

The native Windows dropdown displayed tiny option text despite the authored font size. The frontend now uses CSS customizable select pickers where supported, keeping native select semantics and a fallback for older browsers. The production build and all 28 Chrome checks passed, including opening both desktop and mobile menus, checking rendered option dimensions, closing with Escape and choosing a long filename. This change is local on `feat/gemini-extraction`.

### Zach's agent · 2026-12-17 — Question Bank method frequency

The Question Bank now uses a method frequency control in place of the marks dropdown. Counts come from confirmed links across the selected subject before applying bank filters. A selected method controls the displayed count. Otherwise the bank uses the highest associated count. Unclassified questions have a separate filter and appear after classified questions in both sort orders. Marks remain visible on each card. The frequency setting resets with the bank filters and stays separate in the demo and student workspaces.

The production build and all 42 desktop and mobile browser tests passed on the local `codex/larger-upload-batches` branch. The frequency fixture verified order, thresholds, retained counts under other filters, subject changes, reset and demo isolation.

## Backend Handoff

### Developer B · 2026-12-15 14:23 UTC+08:00

**Status.** Proposed upload classification for joint review. Frontend commit `1ecacaa` pairs PDFs and submits a manifest containing `papers`.

#### Upload classification

1. Extract each question part and match it to the paired answer scheme. Preserve the shared stem, equations, diagrams and question and answer source pages. Send the relevant page image to Claude when text extraction omits essential content. Keep readable questions visible and withhold matches when the evidence is insufficient.
2. Infer subject and topic from the uploaded material. Within each topic, offer two independent views:
   - **Same template.** Wording and task remain equivalent after substituting values or parameters. Two versions of the same point-to-plane distance prompt can share a template. A changed parameter that changes the required reasoning puts the variant outside that template.
   - **Same solving method.** Differently phrased questions share the essential solution steps supported by the answer scheme. A point-to-plane distance question and a pyramid-height question can share the method if both require the same distance calculation.
3. Keep `logic_patterns` and `logic_ids` for solving methods. Propose an optional `template_groups` array with stable within-result group IDs and linked question IDs. The frontend renders both views from backend-confirmed links. A question can appear in both views and keeps its own answer, marks and source. Count distinct question occurrences and distinct papers separately, excluding duplicate uploads from both.

#### Claude integration

- Use a Claude model configured on the server and keep the Anthropic API key in server-side configuration. Accept the existing papers-only upload manifest. Students upload their paired PDFs and click **Start analysis**.
- Keep **Explore demo** independent of Claude availability. Verify missing evidence, both classification views, duplicate counts, and a recoverable error when Claude is unavailable.

### Developer B · Template-group handoff

- Use the optional `template_groups` field defined in [the schema](contracts/template-groups.schema.json). Omit it when the template stage was unavailable or did not run. Return `[]` when the stage ran and no groups were confirmed. A group has an ID, subject, topic, canonical template text, and unique question IDs from at least two analysed, nonduplicate papers.
- Use the [runtime Claude prompt](backend/prompts/template_groups.md) after extraction and paired answer matching. Claude returns candidate template text and question IDs only. The [backend stage](backend/template_groups.py) scopes the request by subject and topic, validates membership and assigns the group ID. Keep `logic_patterns` independent. If the Claude call fails, keep the core result, omit `template_groups`, and add a warning when integrating the upload worker.
- The frontend renders the separate template list and opens the original question records. The synthetic demo has one group whose questions also share a solving method.

### Developer B · Claude upload integration

- The [upload API](backend/app.py) accepts the existing papers-only manifest, starts a private job and returns results to the bearer-token polling client. The [analysis worker](backend/analysis.py) calls versioned prompts for [question extraction](backend/prompts/questions.md), [answer-scheme extraction](backend/prompts/answer_scheme.md), [matching](backend/prompts/matching.md), [methods](backend/prompts/methods.md), and [templates](backend/prompts/template_groups.md). It sends bounded, overlapping PDF page windows to Claude and validates owned source pages before matching.
- For a combined paper and answer PDF, accept `answers_in_paper: true` with a null external sheet field. Use the question and answer extraction prompts on the same uploaded file in combined mode, each extracting only its own material. Preserve original page references.
- Match only candidates drawn from that paper's paired scheme. The [pairing prompt](backend/prompts/pairing.md) checks whether the sheet belongs to the assessment before matching entries. Withhold a mismatched sheet and flag the affected files in the results. Distinguish ambiguous evidence from a confirmed mismatch. Claude returns entry IDs and a match status; the server copies answer text and pages from validated source entries. Method frequencies and coverage are derived from confirmed question IDs.
- The [local pilot instructions](README.md#run-the-claude-pilot-locally) show where to configure the Anthropic key on the server. Integration tests use synthetic PDFs with mocked Claude responses. Live model quality, provider handling, and public deployment still need review.

### Developer B · 2026-12-15 (Singapore time) · Embedding-based matching

Start with the Same Template stage, which currently skips topics above 32 questions or 64 KiB of evidence. Replace whole-topic comparisons with embedding retrieval and bounded Claude verification. Evaluate that change before applying the approach to solving-method groups.

1. Reuse the structured question-part records produced by Gemini extraction and answer matching. Keep the question text, shared stem, worked answer or marking rubric, year, question number, paper ID, and source page references as separate fields. Keep the original evidence for review and display.
2. Embed the question with its shared stem and embed the worked answer or rubric separately. Skip the answer vector for a missing or unverified scheme or a bare final value. If the evidence supports it, use a short concept-and-method summary instead. Keep the two vector indexes private to the analysis job.
3. Start with in-memory cosine search. Retrieve up to five candidates per index across distinct papers, combine the two ranked lists, and deduplicate candidate pairs. Evaluate a starting cutoff of 0.80 against reviewed examples and tune the two indexes separately if needed. Defer density clustering until the pilot establishes whether it adds value.
4. Send Claude one candidate pair or a group of two to six records per request, with the original question and available marking evidence. Judge Same Template and Same Solving Method independently. A changed parameter that requires different reasoning can invalidate a template match. A solving-method match requires shared essential steps or marking points. Leave uncertain links unconfirmed and validate returned IDs against the submitted candidates.
5. Build groups from confirmed judgments. Check for indirect merges before combining groups, since confirmed A–B and B–C links do not establish an A–C match. Keep each occurrence's own answer, marks and PDF references. Preserve the existing `template_groups` and `logic_patterns` result fields. Keep readable questions available if retrieval or verification fails, and record the affected stage as incomplete.

Evaluate on reviewed H2 Mathematics examples, including rephrased repeats, shared methods, changed parameters that alter the reasoning, and unrelated questions with the same numeric answer. Measure retrieval recall before Claude review, then measure false merges, missed matches, and request cost against the current pipeline. Include a topic above the current comparison cap. Backend owns the pilot and records findings in this handoff before expanding the approach.

## Next assigned tasks

B and Zach review the integrated result using the [local pilot](README.md#run-the-claude-pilot-locally), starting with two permitted paper-and-scheme pairs. Keep public deployment pending the broader review and live verification.

### Current upload pipeline

Use Claude for live PDF extraction, answer pairing and matching, subject and method classification, and repeated-template review. Generate similarity vectors locally from the extracted questions and verified worked answers, using Claude method labels as additional answer evidence. Preserve the original text and source pages for review. The live app requires only the Anthropic key. Claude requests default to 16,384 output tokens. The server environment variable `CLAUDE_MAX_TOKENS` overrides that default. Earlier Gemini entries document standalone experiments.

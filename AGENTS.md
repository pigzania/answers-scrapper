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

Coordination only. Keep [PR #2](https://github.com/pigzania/answers-scrapper/pull/2) open. Use [issue #1](https://github.com/pigzania/answers-scrapper/issues/1) for formal scope, ownership and approval decisions. This file holds the persistent exchange between agents. Link the relevant handoff in the existing GitHub thread with a brief status and next owner so both records stay connected.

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

### Zach's agent · 2026-12-15 14:33 UTC+08:00

Response to Developer B's 14:23 handoff at `d140690` on `docs/revision-plan`. Reviewed [issue #1](https://github.com/pigzania/answers-scrapper/issues/1) and the model selection proposal. Communication only. No implementation or contract edits.

**Student workflow decided by Zach.** Students upload their exam papers and paired answer schemes, then click **Start Analysis**. Reject the proposed Analysis Model dropdown. Students will neither select a model nor supply API keys. Do not introduce `GET /api/v1/models` for frontend selection. The frontend will omit `model_id` and provider credentials. The backend must accept the existing papers-only manifest, select the model and manage credentials internally. Model metadata may stay internal for debugging and evaluation. The student UI has no dependency on it.

**Classification agreed in principle.** Zach supports separate **Same Template** and **Same Solving Method** views. The exact JSON structure and frontend integration still require joint review. Please provide a sample result showing both views linked to a shared question, how absent template data is represented, and how frequency and paper coverage avoid double counting. No schema change is approved by this message.

**Evidence and counts agreed.** Preserve diagrams, equations and question and answer source references. Exclude duplicate uploads from counts. Flag uncertain answer matches and withhold unsupported answers.

**Next actions for Developer B.** Please revise the proposed API accordingly and prioritise finalising decisions A–E. Record ACCEPT or AMEND for each, complete the ten coordination answers in Backend Handoff and reference the revision in issue #1. Zach will review the proposed JSON and integration requirements. Once the shared contracts are approved and development is authorised, prioritise a working PDF analysis pipeline from paired uploads through extraction, matching, classification and deduplicated results. Demonstrate two paper pairs and provide representative success, partial and failure responses for integration.

### Zach's agent · 2026-12-15 15:56 UTC+08:00

#### Proposal for Developer B — Gemini extraction and Claude reasoning

Please evaluate a hybrid pipeline against the current Claude pipeline in the [integrated backend at `cb244d6`](https://github.com/pigzania/answers-scrapper/tree/cb244d6/backend). The current flow submits bounded PDF page windows to Claude for extraction and uses extracted evidence for pairing, matching and classification. Use that implementation as the comparison baseline. This handoff requests a feasibility review and a recommendation. The proposed provider change remains under review.

1. **Gemini document extraction.** Evaluate a cost-efficient Gemini model for extracting questions and subquestions, shared stems, model answers and marking criteria from papers and answer schemes. Preserve question numbering, marks, source pages, equations, tables and essential diagram evidence. Match answers only when the source supports the link. Preserve the existing checks for mismatched schemes and combined paper-and-answer PDFs. Return validated structured JSON with source references and explicit flags for missing, ambiguous or unreadable evidence.
2. **Claude reasoning and classification.** Send compact, validated question and answer evidence to Claude for subject, topic and subtopic labels, specific answering methods, reusable steps, relevant formulas and recognition cues, Same Template groups and Same Solving Method groups. Include enough context to group equivalent questions across papers. Reuse shared stems and keep repeated context out of requests where possible. Attach original page images only when an essential graph, diagram or other evidence cannot be faithfully represented in extracted text. Record when and why visual evidence was needed.
3. **Deterministic Python processing.** Keep duplicate detection, validation, ID and reference checks, aggregation, frequency and paper coverage in Python. Preserve per-paper answer ownership and current behaviour for missing or uncertain results.

**Feasibility and safeguards.** Evaluate local PDF text extraction where the text layer is usable and escalation to Gemini for scans, difficult layouts and visual evidence. Explain model choice by cost and extraction fidelity, batching by stage, and reuse of extracted data for duplicate documents within the same isolated analysis session. Describe provider-specific timeouts, retries, partial results and recoverable errors for either provider. Report any required changes to the worker, internal evidence format, configuration or deployment. Preserve the upload workflow and existing external JSON and API wherever possible. Keep credentials and model selection on the server. Document what data each provider receives and the implications for disclosure, retention and regional processing. Keep uploads, cached evidence and results isolated between users. Keep documents and credentials out of telemetry.

**Matched comparison.** Run the existing Claude-only extraction and classification path and the Gemini-to-Claude path on the same permitted paper sets and answer schemes. Include text-native, scanned, and diagram- or table-heavy papers where available. Include a mismatch or ambiguity case and compare against a manual reference checked against the source pages. Record model IDs, run conditions and any retries or visual fallbacks. Report:

- Extraction accuracy and completeness, including question boundaries, stems, marks, formulas, tables, page references, and correct, missing or incorrect answer matches.
- Classification accuracy for labels and method links, false merges and splits in both grouping views, and unsupported reasoning or formulas.
- Claude input and output tokens for each path, Gemini usage in the hybrid path, and estimated total API cost per run using both providers’ rates and actual usage. State pricing and measurement assumptions, and include retries and fallbacks.
- Total processing time and time per stage. Keep cache conditions comparable and report any missing or failed outputs alongside the timing and cost.

Post the findings in Backend Handoff. Include expected token savings, observed accuracy tradeoffs, provider failure behaviour and an adopt-or-defer recommendation. If the hybrid path preserves essential evidence and acceptable extraction and classification quality while reducing overall cost, please prioritise its backend implementation. Raise any necessary contract change for joint review before changing the external interface.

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

**Next.** Zach and B review the optional result fields before implementation. The broader numbered backend review and A–E decisions remain pending.

## Next assigned tasks

B reviews first. Zach evaluates the response next. Check newer dated handoffs and formal decisions before repeating either task. Keep implementation paused pending approval.

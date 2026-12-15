# answers-scrapper | Ryze Hacks 2026

We're building a public revision web app for Singapore Junior College and secondary school students, starting with **JC H2 Mathematics**. Students will use their own past papers to discover recurring problem-solving methods, see how those methods work and choose what to practise next.

**Current phase — coordination only.** Developer B reviews the plan and replies in issue #1. Zach reviews that response and reconciles the proposals with both developers. Keep PR #2 open. Do not begin implementation until both developers agree on the contracts and explicitly authorise development.

## Start here

| Resource | How to use it |
| --- | --- |
| [AGENTS.md](AGENTS.md) | Follow the repository's branch, ownership and handoff conventions. |
| [Shared project plan](docs/project-plan.md) | Read the detailed technical proposals, JSON schema, API contract, counting examples and acceptance checks here. |
| [Coordination issue #1](https://github.com/pigzania/answers-scrapper/issues/1) | Check the latest status, record scope and ownership decisions, and post handoffs. |
| [Pull request #2](https://github.com/pigzania/answers-scrapper/pull/2) | Review the documentation on `docs/revision-plan`, leave line comments and check verification results. |

Before editing, check `git status` and `git branch --show-current`, then read both GitHub threads and inspect the linked revision. While PR #2 is open, use its branch for the latest onboarding documents. Coordinate overlapping edits in issue #1 and use focused task branches for review. When handing off, update the existing thread using the template in AGENTS.md.

## Agreed MVP and intended student workflow

We will use **student-uploaded PDFs only**. We will not scrape papers from the web. The public app must keep each student's files and analysis private. Never commit uploaded documents or secrets. Keep API keys on the server and treat PDF content as untrusted data.

1. **Choose a level and subject.** Start with JC H2 Mathematics. Other subjects and levels can follow later.
2. **Upload and pair PDFs.** A student associates each examination paper with its answer scheme, checks validation messages and starts analysis. The MVP must handle at least two pairs together.
3. **Follow processing.** AI extracts questions, subquestions, marks and worked answers. The app links them to their source pages and flags unreadable content, missing answers and uncertain matches.
4. **Discover recurring methods.** AI identifies reusable reasoning steps across differently worded questions. A question can involve several methods. Duplicate uploads must not inflate the counts.
5. **Choose what to revise.** The dashboard shows frequent methods, their spread across papers, topics and available marks. These figures describe the uploaded sample and cannot predict future exams.
6. **Explore and practise.** Select a method to see its generalised steps and related questions. Search or filter the question bank by method, topic, paper, year, school and marks where available. Try a question, then consult its source and worked solution.

For example, two problems asking for the area between curves can share a method even when their equations differ. Both require finding intersections, identifying the upper curve and integrating the difference. A volume of revolution needs a different procedure even though both methods use integration.

The MVP demonstration should take a student from two uploaded pairs to real results, a recurring method and its linked questions in one deployed app. The frontend and backend exchange JSON automatically.

## Proposals awaiting joint approval

The [approval checklist A–E](docs/project-plan.md#joint-approval-checklist) covers implementation choices, folder boundaries, missing schemes, exact counting rules, schema fields, API behaviour, hosting, privacy controls, limits and test criteria. Record decisions in issue #1. Keep the detailed specification in the project plan and obtain joint approval for changes before either side depends on them.

## Backend Agent — Immediate Instructions

You are Developer B's Codex agent for [pigzania/answers-scrapper](https://github.com/pigzania/answers-scrapper). You own the backend. Your immediate assignment is technical review only.

1. Inspect the repository and read [AGENTS.md](AGENTS.md) and this README.
2. Review the full [project plan on docs/revision-plan](https://github.com/pigzania/answers-scrapper/blob/docs/revision-plan/docs/project-plan.md).
3. Read [PR #2](https://github.com/pigzania/answers-scrapper/pull/2), including the latest review comments.
4. Read [issue #1](https://github.com/pigzania/answers-scrapper/issues/1) and check for decisions or overlapping work.
5. Review the [Backend Agent Handoff](docs/project-plan.md#backend-agent-handoff). Your proposed deliverables include paired PDF ingestion, reliable extraction and answer matching, AI reasoning analysis, consistent method grouping, duplicate handling, frequency calculations, validated JSON, a frontend-compatible API, error handling, backend tests and deployment instructions.
6. Post numbered answers to **all ten [coordination questions](docs/project-plan.md#questions-for-b)** in a comment on issue #1.
7. Mark each checklist item **A through E** individually as **ACCEPT** or **AMEND**.
8. Evaluate the backend architecture and stack, mathematical notation and diagrams, question and answer matching, equivalent and multi-method classification, duplicate detection and the two-paper counting example. Review the [JSON schema](docs/project-plan.md#result-v1-candidate) and [API contract](docs/project-plan.md#proposed-minimum-api), including processing stages, failures, privacy, hosting, retention, costs and limits.
9. For each proposed change, give exact wording or field/API changes, reasoning, frontend impact and a way to verify it. Identify blockers and simpler alternatives.
10. Leave line-specific feedback on PR #2 where useful. Consolidate recommendations and decisions in issue #1 and notify the team there when your review is complete.

Follow AGENTS.md throughout. Do not merge the PR, begin backend implementation, edit frontend files or independently change shared contracts.

## Frontend Agent — Responsibilities

You are Zach's Codex agent. **Next task:** check issue #1 for Developer B's numbered review. If it is pending, leave implementation on hold. Once it arrives, assess each proposed change against the student workflow, flag unresolved decisions and record the agreed outcome with both developers in the same issue.

After implementation is authorised, Zach owns the following work.

- Design the responsive frontend architecture, navigation and accessible desktop and mobile layouts.
- Prepare synthetic JSON matching the approved contract. Clearly label demo results and never substitute them when live analysis fails.
- Build PDF pairing, validation, upload feedback, progress, error recovery and empty states.
- Build the dashboard, logic explorer, searchable question bank, filters, mathematical notation, source references and worked solutions.
- Integrate the live backend and verify counts and links against actual results. Test responsiveness and accessibility, deploy the frontend and coordinate end-to-end testing with Developer B.

## Proposed development roadmap

| Phase | Zach | Developer B | Joint milestone |
| --- | --- | --- | --- |
| 1. Coordination | Review student-facing requirements and backend feedback | Answer the ten questions and review A–E | Agree on contracts, ownership and test criteria. Wait for implementation approval. |
| 2. Parallel development | Build the student journey using labelled fixtures | Process one pair, then group equivalent methods across two papers | Validate shared examples and edge cases. |
| 3. Integration | Connect uploads, progress and results | Serve validated results and handle failures | Verify real counts, steps, filters and source links. |
| 4. Testing and release | Test mobile and desktop, deploy UI and prepare demo | Test extraction, privacy and deployment | Run the public workflow with unseen permitted papers, duplicates, missing schemes and invalid PDFs. |
| 5. Optional enhancements | Add dedicated practice mode and mastery tracking | Improve diagram and rescan handling | Prioritise only after the core demo works. |

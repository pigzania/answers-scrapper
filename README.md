# answers-scrapper | Ryze Hacks 2026

A planned public revision app for students across subjects, education levels and countries. Students bring their own past examination papers, tests and answer schemes as PDFs. We do not scrape papers from the web. Each student's files and results stay private.

## How students will revise

1. Upload and pair papers with their answer schemes.
2. Review extracted questions, subquestions and answers alongside their sources. The AI identifies subjects, topics and reasoning, flagging missing or uncertain material.
3. See how often each answering method occurs in the uploaded papers. These counts describe the sample and do not predict future exams.
4. Filter an interactive question and answer bank by subject, topic, method and source. Study the reusable steps and practise related questions before revealing the answer.

Two questions about different historical events might both ask students to assess a claim by comparing sources. Two numerical problems might both require a weighted average. In either case the shared reasoning determines the group. A shared topic alone is insufficient.

## Project status

The integrated branch has a local React and FastAPI app with a Claude-powered analysis pipeline. The frontend and backend integration tests use synthetic responses. Verify extraction and matching with two permitted paper-and-scheme pairs before making accuracy claims.

## Run the Claude pilot locally

From the repository root in PowerShell, with Python 3.12 and Node installed:

```powershell
python -m venv .venv
& ./.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
$env:CLAUDE_MODEL = 'claude-sonnet-5-5'
$env:ANTHROPIC_API_KEY = Read-Host 'Anthropic API key' -MaskInput
& ./.venv/Scripts/python.exe -m uvicorn backend.app:app --host 127.0.0.1 --port 8000
```

Open [the local app](http://127.0.0.1:8000), choose two small question papers, and attach each scheme. If a paper and its answers share one file, select **Questions and answers are in the same PDF** for that upload. Click **Start analysis**. The results identify answer sheets that do not match or could not be verified.

Use a Claude model available to your Anthropic project. Enter the secret in the server terminal only. The demo works without a key. Live analysis sends PDF windows and extracted evidence to the Claude API and can incur usage charges.

Check the question and answer page references, a missing or ambiguous answer, and both grouping views. This pilot uses one worker and in-memory job state. For public use, review provider data handling, quotas, hosting limits and upload protections first.

To run the mocked backend and browser test suites:

```powershell
& ./.venv/Scripts/python.exe -m pip install httpx
& ./.venv/Scripts/python.exe -m unittest discover -s backend/tests -v
npm.cmd --prefix frontend test
```

**Developers and Codex agents should start with [AGENTS.md](AGENTS.md)** for assignments, current handoffs and session instructions. While [PR #2](https://github.com/pigzania/answers-scrapper/pull/2) is open, use the latest [coordination document on docs/revision-plan](https://github.com/pigzania/answers-scrapper/blob/docs/revision-plan/AGENTS.md). See the [project plan](docs/project-plan.md) for technical proposals and [issue #1](https://github.com/pigzania/answers-scrapper/issues/1) for formal decisions.

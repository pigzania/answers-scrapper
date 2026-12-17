# answers-scrapper | Ryze Hacks 2026

A planned public revision app for students across subjects, education levels and countries. Students bring their own past examination papers, tests and answer schemes as PDFs. We do not scrape papers from the web. Each student's files and results stay private.

## How students will revise

1. Upload and pair papers with their answer schemes.
2. Review extracted questions, subquestions and answers alongside their sources. The AI identifies subjects, topics and reasoning, flagging missing or uncertain material.
3. See how often each answering method occurs in the uploaded papers. These counts describe the sample and do not predict future exams.
4. Filter an interactive question and answer bank by subject, topic, method and source. Study the reusable steps and practise related questions before revealing the answer.

Two questions about different historical events might both ask students to assess a claim by comparing sources. Two numerical problems might both require a weighted average. In either case the shared reasoning determines the group. A shared topic alone is insufficient.

## Project status

The local React and FastAPI app uses Claude to extract and match question and answer evidence and identify subjects, topics, solving methods and shared templates. It computes similarity vectors locally. The integration tests use synthetic responses. Verify extraction and matching with two permitted paper-and-scheme pairs before making accuracy claims.

<a id="run-the-claude-pilot-locally"></a>

<a id="run-the-gemini-and-claude-pilot-locally"></a>

## Run the Claude app locally

From the repository root in PowerShell, with Python 3.12 and Node installed:

```powershell
python -m venv .venv
& ./.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
$env:CLAUDE_MODEL = 'claude-haiku-5-5'
$env:ANTHROPIC_API_KEY = Read-Host 'Anthropic API key' -MaskInput
& ./.venv/Scripts/python.exe -m uvicorn backend.app:app --host 127.0.0.1 --port 8000
```

Open [the local app](http://127.0.0.1:8000), choose two small question papers, and attach each scheme. If a paper and its answers share one file, select **Questions and answers are in the same PDF** for that upload. The app looks for a printed solutions divider or asks Claude to map the page roles before extraction. Each pass uses its own pages and keeps the original PDF numbering. Click **Start analysis**. The results identify answer sheets that do not match or could not be verified.

After an analysis, use **Download results** to save the question bank, worked answers, methods, source references and warnings as a local JSON file. Select **Open saved results** from the home page or a results view to reopen that file without an API call. The file contains the analysis. The original PDFs and progress from the practice session are separate.

To build one question bank across batches, open a saved result and choose **Add papers to these results**. Upload the new batch and choose **Analyse and combine batches**. The app extracts the new PDFs, rebuilds local indexes from both batches, and sends Claude shortlisted groups involving a new question. It retains the earlier records and confirmed groups and can link questions assigned different topics within the same subject. Download the combined result to continue with another batch. New archives include question-PDF fingerprints so exact copies of previously analysed papers can be skipped. Earlier archives can be appended, with cross-batch duplicate detection available for papers that have fingerprints.

Set the Anthropic key in the server terminal. Live analysis sends relevant PDF pages and extracted evidence to Claude and can incur usage charges. Claude skips unrelated PDF text, collects school, year and paper number once per document when available, and retries empty or incomplete pages. Graphs and figures that carry question or answer evidence get concise descriptions with their original page references. The demo works without keys.

The worker extracts question papers before scanning answer sheets. Extraction, answer matching, classification and similarity each receive a separate time allowance based on upload size. Larger uploads can run beyond ten minutes. If one stage runs out of time, the app keeps completed work and reports the affected files or stages.

The worker defaults to Haiku 5.5. The app requests at most 16,384 output tokens by default. Set `CLAUDE_MAX_TOKENS` before starting Uvicorn to override this cap. It holds extracted question and answer records in the private in-memory analysis job and classifies at most 16 questions or 24 KiB of question evidence per request, plus a small catalogue of earlier methods. It retries eligible failed batches once without re-extracting PDFs. Individual records larger than the evidence budget are flagged instead of truncated. Saved classifications remain available with partial results. Evidence expires with the job and does not survive a server restart.

The topic picker uses concise labels within each subject. The worker consolidates related topic labels before searching for templates and keeps the original detail searchable. When reopening an older result, the browser can roll explicitly named subdivisions up to their existing parent topic.

The backend prepares private similarity vectors after extraction, answer matching and method classification. Local word and word-pair vectors use the question and shared stem in one index and the verified worked solution with Claude method labels in the other. Numerical literals are normalized for candidate search. Each analysis holds separate question and answer arrays in memory until expiry.

For Same Template, local cosine search links questions from different papers in the same subject and topic when either cutoff is met. Qualifying links from the verified worked-answer index get a ranking boost when the app chooses which groups to review first. Claude reviews each group together using the original evidence and can return several templates or leave out unrelated questions. Each request holds up to eight questions and 48 KiB of evidence. Larger groups can be reviewed in overlapping requests. Incomplete vector generation or review produces a warning alongside the available results.

Open **Similarity settings** on the upload screen to tune the current analysis. Both similarity sliders run from 0.20 to 1.00. Enable **Set a custom pair limit** to choose 2 to 20 pairs. The app remembers your settings in this browser. Untouched sliders use the server defaults, which can be set once per server process with the optional environment variables below. Use **Reset to server defaults** to remove saved overrides. Lowering a cutoff admits less similar candidates. Six mutually similar questions can fit in one review request.

| Variable | Default | Range |
| --- | --- | --- |
| `QUESTION_SIMILARITY_MIN` | `0.50` | `-1` to `1` |
| `ANSWER_SIMILARITY_MIN` | `0.50` | `-1` to `1` |
| `TEMPLATE_REVIEW_MAX_PAIRS` | No count limit | `1` to `1000` |

The worker prioritizes the strongest similarity links and stops when it runs out of time. The optional pair limit controls how many links may be used to build groups. Solve-method frequencies still come from the earlier classification stage.

Check the question and answer page references, a missing or ambiguous answer, and both grouping views. This pilot uses one worker and in-memory job state. For public use, review provider data handling, quotas, hosting limits and upload protections first.

## Test Claude PDF extraction on EJC

This pilot sends the source PDF pages directly to Claude and prints extracted question parts and worked solutions with their original page numbers. For every solution page after the first, Claude can consult the previous PDF page for the question label. When an answer still lacks a full label, the retry can include up to three previous pages, even outside the pilot selection. Continuations with ambiguous labels stay unlinked. The pilot records parts from one target page per request. Each response follows a strict JSON schema with a page audit. Empty or incomplete pages receive one retry. The report lists pages that still need review.

Run in PowerShell from this checkout. Use an Anthropic key in the same window. The JSON includes extracted exam content, so keep the report private.

```powershell
$env:ANTHROPIC_API_KEY = Read-Host 'Anthropic API key' -MaskInput
$ejc = 'C:\Users\zhaoz\day17\answers-scrapper\H2 Mathematics Papers\2025\EJC'
$report = Join-Path $env:TEMP ('ejc-claude-full-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.json')
& ./.venv/Scripts/python.exe -m backend.claude_extraction_pilot `
  --paper (Join-Path $ejc 'EJC_9758_2025_Prelim_P1.pdf') --paper-pages 1 2 3 4 5 6 7 `
  --scheme (Join-Path $ejc 'EJC_9758_2025_Prelim_P1_Solutions.pdf') --scheme-pages 1 2 3 4 5 6 7 8 9 10 11 12 13 `
  --output $report
```

Compare the five Question 11 subpart labels, the square roots and fractions on page 12, and the figures 63.25, 126.08 and 1.99 on page 13 against the printed source.

## Compare Mathpix OCR on a verified pair

This earlier pilot compares direct Gemini PDF extraction with Mathpix page OCR followed by Gemini structuring and answer matching. The report lists readable question parts, match statuses, and source pages. Confirm any claimed improvement against the PDFs, since a higher match count can include incorrect links.

From the Gemini checkout, set your Gemini key and Mathpix credentials, then run the pilot on EJC 2025 Paper 1. Run the same command with another verified question paper and solutions before deciding whether to adopt Mathpix. The pilot transmits the PDFs to Mathpix and requests deletion after downloading OCR. Only use files you are permitted to send to the providers.

```powershell
$env:GEMINI_API_KEY = Read-Host 'Gemini API key' -MaskInput
$env:MATHPIX_APP_ID = Read-Host 'Mathpix app ID'
$env:MATHPIX_APP_KEY = Read-Host 'Mathpix app key' -MaskInput
$ejc = 'C:\Users\zhaoz\day17\answers-scrapper\H2 Mathematics Papers\2025\EJC'
& ./.venv/Scripts/python.exe -m backend.mathpix_pilot `
  --paper (Join-Path $ejc 'EJC_9758_2025_Prelim_P1.pdf') `
  --scheme (Join-Path $ejc 'EJC_9758_2025_Prelim_P1_Solutions.pdf') --inspect 11
```

For EJC Question 11, check the question on PDF page 7 and the worked solution on pages 12–13. Compare whether each path recovers the subparts and whether its linked answer text and pages match the scheme. `--inspect` prints the selected question and answer text locally.

## Evaluate H2 Maths similarity

The [starter reference](docs/h2-similarity-reference.json) records five reviewed pairs from three 2025 Paper 2 sets. It identifies question parts by original PDF page and question number and includes marking-scheme page references. The reference contains source pointers and judgments. Keep extracted evidence and reports private.

Run these commands in the Gemini checkout. Set `$papers` to the existing H2 Mathematics folder. The source check works without API keys. Preparation uses Claude extraction, answer matching and topic classification, as the app does. It saves a private snapshot so later threshold runs can reuse the extracted evidence.

```powershell
$papers = 'C:\Users\zhaoz\day17\answers-scrapper\H2 Mathematics Papers'
$reference = 'docs/h2-similarity-reference.json'
$snapshot = Join-Path $env:TEMP 'h2-similarity-snapshot.json'
& ./.venv/Scripts/python.exe -m backend.evaluate_similarity --reference $reference --check-sources $papers
& ./.venv/Scripts/python.exe -m backend.evaluate_similarity --reference $reference --prepare $papers --output $snapshot
& ./.venv/Scripts/python.exe -m backend.evaluate_similarity --reference $reference --analysis $snapshot --thresholds 0.50 0.55 0.65 --review-at 0.50 0.50
```

The sweep generates local vectors once per run and checks each combination of question and answer cutoffs. It reports total candidates, known template recall among resolved parts, and recall including extraction misses. `--review-at` runs the group review at one cutoff combination and scores the labeled pairs Claude saw together. It reports false accepts and false rejects by reference ID. A shared solving method alone counts as a negative for this template benchmark. Leave `--review-at` out for a retrieval-only run.

Compare recall against candidate count before changing the defaults. A pair excluded by topic scope, missing evidence, or either stage of extraction cannot be recovered by changing the cutoff alone. The starter set covers one topic and should be expanded with independently checked matches, close negatives and ambiguous cases. Hold out entire paper sets before estimating how well a chosen cutoff generalizes.

To run the mocked backend and browser test suites:

```powershell
& ./.venv/Scripts/python.exe -m pip install httpx
& ./.venv/Scripts/python.exe -m unittest discover -s backend/tests -v
npm.cmd --prefix frontend test
```

**Developers and Codex agents should start with [AGENTS.md](AGENTS.md)** for assignments, current handoffs and session instructions. While [PR #2](https://github.com/pigzania/answers-scrapper/pull/2) is open, use the latest [coordination document on docs/revision-plan](https://github.com/pigzania/answers-scrapper/blob/docs/revision-plan/AGENTS.md). See the [project plan](docs/project-plan.md) for technical proposals and [issue #1](https://github.com/pigzania/answers-scrapper/issues/1) for formal decisions.

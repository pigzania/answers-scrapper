import { useEffect, useState, useRef } from 'react'
import { CloudUpload, FileText, X, Paperclip, ArrowRight } from 'lucide-react'
import {
  analyse,
  validate,
  MAX_PAPERS,
  FILE_MIB,
  BATCH_MIB,
  type Row,
  type Result,
  type SimilarityOptions,
} from './data'

type PairRow = Row & { key: number }

const similarityFields = [
  { key: 'question_similarity', label: 'Question similarity cutoff', min: 0.20, max: 1, step: 0.01 },
  { key: 'answer_similarity', label: 'Answer similarity cutoff', min: 0.20, max: 1, step: 0.01 },
  { key: 'max_pairs', label: 'Optional total pair limit', min: 2, max: 20, step: 1 },
] as const

const similarityStorageKey = 'answers-scrapper.similarity.v1'
type SimilarityDraft = Partial<Record<(typeof similarityFields)[number]['key'], string>>
type SimilarityDefaults = Required<Omit<SimilarityOptions, 'max_pairs'>> & { max_pairs: number | null }

function loadSimilarity(): SimilarityDraft {
  try {
    const saved = JSON.parse(localStorage.getItem(similarityStorageKey) ?? '{}')
    const draft: SimilarityDraft = {}
    for (const { key, min, max, step } of similarityFields) {
      const entry = saved?.[key]
      if (typeof entry !== 'string' || !entry.trim()) continue
      const stored = Number(entry)
      if (!Number.isFinite(stored)) continue
      const clamped = Math.min(max, Math.max(min, stored))
      draft[key] = String(step === 1 ? Math.round(clamped) : clamped)
    }
    return draft
  } catch {
    return {}
  }
}

function readSimilarity(draft: SimilarityDraft): SimilarityOptions {
  const options: SimilarityOptions = {}
  for (const { key, label, min, max, step } of similarityFields) {
    const entry = draft[key]
    if (!entry) continue
    const value = Number(entry)
    if (!Number.isFinite(value) || value < min || value > max || (step === 1 && !Number.isInteger(value))) {
      throw Error(label + ' must be ' + (step === 1 ? 'a whole number' : 'a number') + ' from ' + min + ' to ' + max + '.')
    }
    options[key] = value
  }
  return options
}

export function Upload({
  done,
  preview,
  onAnalysisRunning,
  baseResult,
}: {
  done: (r: Result) => void
  preview: () => void
  onAnalysisRunning: (running: boolean) => void
  baseResult: Result | null
}) {
  const [rows, setRows] = useState<PairRow[]>([])
  const [error, setError] = useState('')
  const [stage, setStage] = useState('')
  const [checking, check] = useState(false)
  const [similarity, setSimilarity] = useState(loadSimilarity)
  const [similarityDefaults, setSimilarityDefaults] = useState<SimilarityDefaults | null>(null)
  const controller = useRef<AbortController | null>(null)
  const nextKey = useRef(0)
  const focusScheme = useRef<number | null>(null)
  const pickerRefs = useRef(new Map<number, HTMLInputElement>())
  const addPapers = useRef<HTMLInputElement>(null)
  const [drag, setDrag] = useState(false)
  const paired = rows.filter((row) => row.scheme || row.answersInPaper).length
  const files = rows.flatMap((r) =>
    r.scheme ? [r.paper, r.scheme] : [r.paper],
  )
  useEffect(() => {
    if (checking || stage || focusScheme.current === null) return
    const picker =
      pickerRefs.current.get(focusScheme.current) ?? addPapers.current
    picker?.focus()
    focusScheme.current = null
  }, [checking, rows, stage])

  async function select(list: FileList | null, key?: number) {
    if (!list?.length || stage || checking) return
    const batch = Array.from(list)
    check(true)
    setError('')
    try {
      if (key === undefined && rows.length + batch.length > MAX_PAPERS)
        throw Error(
          'Choose up to ' + MAX_PAPERS + ' question papers per batch.',
        )
      if (key !== undefined && batch.length !== 1)
        throw Error('Attach one answer sheet per paper.')
      await validate(batch, files)
      if (key === undefined) {
        const added = batch.map((paper) => ({ paper, key: nextKey.current++ }))
        focusScheme.current = added[0].key
        setRows([...rows, ...added])
      } else {
        const updated = rows.map((row) =>
          row.key === key ? { ...row, scheme: batch[0] } : row,
        )
        focusScheme.current = updated.find((row) => !row.scheme && !row.answersInPaper)?.key ?? key
        setRows(updated)
      }
    } catch (e) {
      setError((e as Error).message)
    } finally {
      check(false)
    }
  }
  function input(row?: PairRow) {
    return (
      <input
        aria-label={row ? 'Scheme for ' + row.paper.name : 'Choose papers'}
        ref={
          row
            ? (node) => {
                if (node) pickerRefs.current.set(row.key, node)
                else pickerRefs.current.delete(row.key)
              }
            : addPapers
        }
        type="file"
        multiple={!row}
        accept="application/pdf,.pdf"
        onChange={(e) => {
          select(e.target.files, row?.key)
          e.target.value = ''
        }}
      />
    )
  }
  function file(f: File, key: number, scheme = false) {
    return (
      <div className="file">
        <FileText size={18} />
        <strong>{f.name}</strong>
        <small>{(f.size / 1024).toFixed(1)} KB</small>
        <button
          aria-label={'Remove ' + f.name}
          onClick={() => {
            setError('')
            if (scheme) focusScheme.current = key
            setRows(
              scheme
                ? rows.map((row) =>
                    row.key === key ? { ...row, scheme: undefined } : row,
                  )
                : rows.filter((row) => row.key !== key),
            )
          }}
        >
          <X size={17} />
        </button>
      </div>
    )
  }
  function saveSimilarity(next: SimilarityDraft) {
    setSimilarity(next)
    try {
      localStorage.setItem(similarityStorageKey, JSON.stringify(next))
    } catch {
      // Keep the settings usable when browser storage is unavailable.
    }
  }

  async function start() {
    setError('')
    onAnalysisRunning(true)
    const c = new AbortController()
    controller.current = c
    try {
      const result = await analyse(rows, setStage, c.signal, readSimilarity(similarity), baseResult)
      setRows([])
      done(result)
    } catch (e) {
      setError(
        c.signal.aborted
          ? String(c.signal.reason)
          : e instanceof TypeError
            ? 'Connection failed. Check your network and try again.'
            : e instanceof DOMException && e.name === 'TimeoutError'
              ? 'The upload timed out. Check your connection and try again.'
              : (e as Error).message,
      )
    } finally {
      setStage('')
      onAnalysisRunning(false)
    }
  }
  return (
    <section className="upload wrap">
      <h1>{baseResult ? 'Add papers to these results' : 'Upload papers'}</h1>
      {baseResult && (
        <p>
          Add new PDFs to the saved question bank, which has{' '}
          {baseResult.papers.filter((paper) => paper.status === 'analysed').length} analysed papers.
          Claude reviews likely matches between batches using the saved question and answer text.
        </p>
      )}
      <p>
        Add question papers, then attach a separate answer sheet or indicate
        that the same PDF contains the answers.
      </p>
      <fieldset disabled={!!stage || checking}>
        <label
          className={'drop ' + (drag ? 'drag' : '')}
          onDragOver={(e) => {
            e.preventDefault()
            setDrag(true)
          }}
          onDragLeave={() => setDrag(false)}
          onDrop={(e) => {
            e.preventDefault()
            setDrag(false)
            select(e.dataTransfer.files)
          }}
        >
          <CloudUpload size={36} />
          <b>
            {rows.length ? 'Add more question papers' : 'Add question papers'}
          </b>
          <small>Drop PDFs here or browse files</small>
          <small>
            Up to {MAX_PAPERS} papers and {MAX_PAPERS} answer sheets ·{' '}
            {FILE_MIB} MiB and 100 pages per PDF · {BATCH_MIB} MiB total
          </small>
          {input()}
        </label>
        <details
          className="similarity-settings pair"
          onToggle={(event) => {
            if (event.currentTarget.open && !similarityDefaults) {
              fetch('/api/v1/similarity-defaults')
                .then(async (response) => {
                  if (response.ok) setSimilarityDefaults(await response.json())
                })
                .catch(() => {
                  // Leaving a slider untouched still uses the server default.
                })
            }
          }}
        >
          <summary>Similarity settings</summary>
          <p>Lower cutoffs send more candidate groups to Claude for review.</p>
          <div className="similarity-fields">
            {similarityFields.map(({ key, label, min, max, step }) => {
              const pairLimit = key === 'max_pairs'
              const override = similarity[key]
              const defaultValue = similarityDefaults?.[key]
              const initial = Math.min(max, Math.max(min, defaultValue ?? (pairLimit ? max : 0.50)))
              const value = override ?? initial
              const selected = override ? Number(override) : defaultValue
              const readout = selected === undefined ? 'Server default'
                : selected === null ? 'No limit'
                  : pairLimit ? selected + (selected === 1 ? ' pair' : ' pairs')
                    : String(selected)
              const description = !override && selected !== undefined ? readout + ' (default)' : readout
              return (
                <div key={key} className="similarity-slider">
                  <div className="similarity-slider-label">
                    <label htmlFor={key}>{label}</label>
                    <span aria-hidden="true">{description}</span>
                  </div>
                  <input
                    id={key}
                    type="range"
                    min={min}
                    max={max}
                    step={step}
                    value={value}
                    disabled={pairLimit && !override}
                    aria-valuetext={description}
                    onChange={(event) =>
                      saveSimilarity({ ...similarity, [key]: event.currentTarget.value })
                    }
                  />
                  <div className="similarity-slider-ends" aria-hidden="true">
                    <span>{pairLimit ? '2 pairs' : 'Looser'}</span>
                    <span>{pairLimit ? '20 pairs' : 'Stricter'}</span>
                  </div>
                  {pairLimit && (
                    <label className="similarity-slider-toggle">
                      <input
                        type="checkbox"
                        checked={!!override}
                        onChange={(event) => {
                          const next = { ...similarity }
                          if (event.currentTarget.checked) next[key] = String(initial)
                          else delete next[key]
                          saveSimilarity(next)
                        }}
                      />
                      Set a custom pair limit
                    </label>
                  )}
                </div>
              )
            })}
          </div>
          <button className="secondary" type="button" onClick={() => saveSimilarity({})}>
            Reset to server defaults
          </button>
        </details>
        {rows.length > 0 && (
          <p className="upload-count" aria-live="polite">
            {rows.length} of {MAX_PAPERS} papers added · {paired} with an answer
            sheet
          </p>
        )}
        {rows.map((row, i) => (
          <article className="pair upload-pair" key={row.key}>
            <h2>Question paper {i + 1}</h2>
            {file(row.paper, row.key)}
            {row.scheme ? (
              <div className="scheme">
                Answer sheet {file(row.scheme, row.key, true)}
              </div>
            ) : (
              <>
                <label className="combined-upload">
                  <input
                    type="checkbox"
                    aria-label={'Answers are in the same PDF as ' + row.paper.name}
                    checked={!!row.answersInPaper}
                    onChange={(e) => {
                      const answersInPaper = e.currentTarget.checked
                      setError('')
                      setRows((previous) =>
                        previous.map((item) =>
                          item.key === row.key ? { ...item, answersInPaper } : item,
                        ),
                      )
                    }}
                  />
                  Questions and answers are in the same PDF
                </label>
                {!row.answersInPaper && (
                  <label
                    className="attach"
                    onDragOver={(e) => e.preventDefault()}
                    onDrop={(e) => {
                      e.preventDefault()
                      select(e.dataTransfer.files, row.key)
                    }}
                  >
                    <Paperclip size={16} />
                    <span>
                      Add the answer sheet for <strong>{row.paper.name}</strong>
                    </span>
                    {input(row)}
                  </label>
                )}
              </>
            )}
          </article>
        ))}
      </fieldset>
      {paired < rows.length && (
        <p>
          Papers without an answer sheet can still be analysed. Some answers may
          be unavailable.
        </p>
      )}
      {error && (
        <p role="alert" className="warning">
          {error}
        </p>
      )}
      {stage ? (
        <div role="status" className="pair">
          <b className="stage">{stage}</b>
          <p>Large batches can take longer because each PDF page is checked individually.</p>
          <button
            className="secondary"
            onClick={() =>
              controller.current?.abort(
                'Stopped waiting. A submitted job may still run.',
              )
            }
          >
            Stop waiting
          </button>
        </div>
      ) : (
        <>
          <p className="note">
            Starting analysis sends PDF pages to Claude for extraction and
            answer matching, classification and repeated-question review. Similarity vectors are generated locally.
            The demo uses separate synthetic examples.
          </p>
          <div className="actions">
            <button
              className="primary"
              disabled={!rows.length || checking}
              onClick={start}
            >
              {baseResult ? 'Analyse and combine batches' : 'Start analysis'} <ArrowRight />
            </button>
            <button className="secondary" onClick={preview}>
              Explore demo
            </button>
          </div>
        </>
      )}
    </section>
  )
}

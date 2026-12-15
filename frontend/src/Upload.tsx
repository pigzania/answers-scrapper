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
} from './data'

type PairRow = Row & { key: number }

export function Upload({
  done,
  preview,
}: {
  done: (r: Result) => void
  preview: () => void
}) {
  const [rows, setRows] = useState<PairRow[]>([])
  const [error, setError] = useState('')
  const [stage, setStage] = useState('')
  const [checking, check] = useState(false)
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
  async function start() {
    setError('')
    const c = new AbortController()
    controller.current = c
    const timeout = setTimeout(() => c.abort('Analysis timed out.'), 610000)
    try {
      done(await analyse(rows, setStage, c.signal))
    } catch (e) {
      setError(
        c.signal.aborted
          ? String(c.signal.reason)
          : e instanceof TypeError
            ? 'Connection failed. Check your network and try again.'
            : (e as Error).message,
      )
    } finally {
      clearTimeout(timeout)
      setStage('')
    }
  }
  return (
    <section className="upload wrap">
      <h1>Upload papers</h1>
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
            {FILE_MIB} MiB and 50 pages per PDF · {BATCH_MIB} MiB total
          </small>
          {input()}
        </label>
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
          <p>
            Upload → Queue → Extraction → Matching → Classification → Summary
          </p>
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
            Starting analysis sends PDF pages to Gemini for extraction and
            extracted question and answer evidence to Claude for classification.
            The demo uses separate synthetic examples.
          </p>
          <div className="actions">
            <button
              className="primary"
              disabled={!rows.length || checking}
              onClick={start}
            >
              Start analysis <ArrowRight />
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

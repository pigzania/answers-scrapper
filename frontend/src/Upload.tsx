import { useState, useRef } from 'react'
import { CloudUpload, FileText, X, Paperclip, ArrowRight } from 'lucide-react'
import { analyse, validate, type Row, type Result } from './data'

export function Upload({
  done,
  preview,
}: {
  done: (r: Result) => void
  preview: () => void
}) {
  const [rows, setRows] = useState<Row[]>([])
  const [error, setError] = useState('')
  const [stage, setStage] = useState('')
  const [checking, check] = useState(false)
  const controller = useRef<AbortController | null>(null)
  const [drag, setDrag] = useState(false)
  const files = rows.flatMap((r) =>
    r.scheme ? [r.paper, r.scheme] : [r.paper],
  )
  async function select(list: FileList | null, index?: number) {
    if (!list?.length || stage || checking) return
    const batch = Array.from(list)
    check(true)
    setError('')
    try {
      if (index === undefined && rows.length + batch.length > 5)
        throw Error('Choose up to five papers.')
      if (index !== undefined && batch.length !== 1)
        throw Error('Attach one answer scheme per paper.')
      await validate(batch, files)
      setRows(
        index === undefined
          ? [...rows, ...batch.map((paper) => ({ paper }))]
          : rows.map((r, i) => (i === index ? { ...r, scheme: batch[0] } : r)),
      )
    } catch (e) {
      setError((e as Error).message)
    } finally {
      check(false)
    }
  }
  function input(index?: number) {
    return (
      <input
        aria-label={
          index === undefined
            ? 'Choose papers'
            : 'Scheme for ' + rows[index].paper.name
        }
        type="file"
        multiple={index === undefined}
        accept="application/pdf,.pdf"
        onChange={(e) => {
          select(e.target.files, index)
          e.target.value = ''
        }}
      />
    )
  }
  function file(f: File, i: number, scheme = false) {
    return (
      <div className="file">
        <FileText size={18} />
        <strong>{f.name}</strong>
        <small>{(f.size / 1024).toFixed(1)} KB</small>
        <button
          aria-label={'Remove ' + f.name}
          onClick={() => {
            setError('')
            setRows(
              scheme
                ? rows.map((r, j) => (j === i ? { paper: r.paper } : r))
                : rows.filter((_, j) => i !== j),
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
      <p>Add your papers first, then attach each answer scheme to its paper.</p>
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
          <b>Drop exam papers here or browse files</b>
          <small>Up to 5 PDFs · 10 MiB and 50 pages each · 40 MiB total</small>
          {input()}
        </label>
        {rows.map(({ paper, scheme }, i) => (
          <article className="pair" key={i}>
            {file(paper, i)}
            {scheme ? (
              <div className="scheme">
                Answer scheme {file(scheme, i, true)}
              </div>
            ) : (
              <label
                className="attach"
                onDragOver={(e) => e.preventDefault()}
                onDrop={(e) => {
                  e.preventDefault()
                  select(e.dataTransfer.files, i)
                }}
              >
                <Paperclip size={16} /> Attach answer scheme {input(i)}
              </label>
            )}
          </article>
        ))}
      </fieldset>
      {rows.some((r) => !r.scheme) && (
        <p>Without a scheme, some answers may be unavailable.</p>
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
            Live analysis needs a connected server. Files are sent only when you
            start analysis. The demo uses separate synthetic examples.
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

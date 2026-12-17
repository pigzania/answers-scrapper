// Local view types for the proposed result format, independent of demo content.
type Paper = {
  id: string
  filename: string
  status: string
  school: string | null
  education_level?: string | null
  year: number | null
  subject: string | null
  answer_scheme_filename: string | null
  answer_scheme_status?: 'matched' | 'mismatched' | 'unverified' | 'missing'
  answers_in_paper?: boolean
  duplicate_of: string | null
}
export type Question = {
  id: string
  paper_id: string
  question_number: string
  question_status: string
  answer: string | null
  answer_status: string
  answer_kind: string | null
  answer_source_page: number | null
  answer_source_pages?: number[]
  logic_ids: string[]
  classification_status: string
  stem: string | null
  marks: number | null
  topic: string | null
  topic_group?: string | null
  subject: string | null
  question: string | null
  source_page: number | null
  source_pages?: number[]
  stem_source_pages?: number[]
  section?: string | null
}
type Pattern = {
  id: string
  name: string
  description: string
  steps: string[]
  question_ids: string[]
  frequency: number
  distinct_paper_count: number
  topic: string | null
  guide?: { subtopic: string | null; formula: string | null }
}
export type TemplateGroup = {
  id: string
  subject: string
  topic: string
  template: string
  question_ids: string[]
}
export type Result = {
  schema_version: string
  papers: Paper[]
  questions: Question[]
  logic_patterns: Pattern[]
  template_groups?: TemplateGroup[]
  warnings: {
    code?: string
    message: string
    paper_id?: string | null
    question_id?: string | null
  }[]
}
export async function loadDemo(): Promise<Result> {
  const [{ default: data }, { default: guides }] = await Promise.all([
    import('./demo.json'),
    import('./examples.json'),
  ])
  // Frontend-only teaching notes. Never match live method IDs to the fixture.
  return {
    ...data,
    logic_patterns: data.logic_patterns.map((p) => ({
      ...p,
      guide: guides[p.id as keyof typeof guides],
    })),
  }
}
export const unique = <T>(values: T[]) => Array.from(new Set(values))
export const subjectOf = (q: Question) => q.subject?.trim() || 'Unknown'
export const topicOf = (q: Question) => q.topic_group?.trim() || q.topic?.trim() || 'Unclassified'
function relatedTemplates(
  data: Result,
  questions: Question[],
  subject: string,
) {
  if (!Array.isArray(data.template_groups)) return []
  const byId = new Map(questions.map((q) => [q.id, q]))
  const duplicatePapers = new Set(
    data.papers.filter((p) => p.duplicate_of).map((p) => p.id),
  )
  return data.template_groups.flatMap((group) => {
    if (
      !group ||
      (subject && group.subject !== subject) ||
      typeof group.id !== 'string' ||
      !group.id ||
      typeof group.template !== 'string' ||
      !group.template.trim() ||
      !Array.isArray(group.question_ids) ||
      new Set(group.question_ids).size !== group.question_ids.length
    )
      return []
    const related = group.question_ids
      .map((id) => byId.get(id))
      .filter(
        (q): q is Question =>
          !!q &&
          !duplicatePapers.has(q.paper_id) &&
          q.subject?.trim() === group.subject,
      )
    const coverage = new Set(related.map((q) => q.paper_id)).size
    return related.length === group.question_ids.length && coverage >= 2
      ? [{ ...group, related, count: related.length, coverage }]
      : []
  })
}

export function summarise(data: Result, subject = '') {
  const analysed = new Set(
    data.papers.filter((p) => p.status === 'analysed').map((p) => p.id),
  )
  const source = data.questions.filter((q) => analysed.has(q.paper_id))
  const subjects = unique(source.map(subjectOf)).sort()
  const all = subject ? source.filter((q) => subjectOf(q) === subject) : source
  const ids = new Set(all.map((q) => q.paper_id))
  const papers = data.papers.filter(
    (p) => analysed.has(p.id) && (!subject || ids.has(p.id)),
  )
  const warnings = data.warnings.filter(
    (w) =>
      !subject ||
      (w.question_id
        ? all.some((q) => q.id === w.question_id)
        : !w.paper_id || ids.has(w.paper_id)),
  )
  const questions = all.filter((q) => q.question_status === 'readable')
  const patterns = data.logic_patterns
    .map((m) => {
      const related = questions.filter(
        (q) =>
          q.classification_status === 'confirmed' && q.logic_ids.includes(m.id),
      )
      return {
        ...m,
        related,
        count: related.length,
        coverage: unique(related.map((q) => q.paper_id)).length,
      }
    })
    .filter((m) => m.count)
    .sort((a, b) => b.count - a.count)
  const templates = relatedTemplates(data, questions, subject)
  return {
    papers,
    questions,
    patterns,
    templates,
    all,
    subject,
    subjects,
    warnings,
    hasTemplateData: Array.isArray(data.template_groups),
  }
}
export type Summary = ReturnType<typeof summarise>
export type Row = { paper: File; scheme?: File; answersInPaper?: boolean }
export type SimilarityOptions = {
  question_similarity?: number
  answer_similarity?: number
  max_pairs?: number
}
export const MAX_PAPERS = 20
export const FILE_MIB = 10
export const BATCH_MIB = 200
const MIB = 1024 ** 2
export async function validate(files: File[], existing: File[]) {
  const seen = [...existing]
  for (const f of files) {
    if (!/\.pdf$/i.test(f.name) || !f.size)
      throw Error(f.name + ' must be a non-empty PDF.')
    if (f.size > FILE_MIB * MIB)
      throw Error(f.name + ' exceeds ' + FILE_MIB + ' MiB.')
    if (!(await f.slice(0, 5).text()).startsWith('%PDF-'))
      throw Error(f.name + ' has no PDF header.')
    if (
      seen.some(
        (x) =>
          x.name === f.name &&
          x.size === f.size &&
          x.lastModified === f.lastModified,
      )
    )
      throw Error(f.name + ' is already selected.')
    seen.push(f)
  }
  if (seen.reduce((n, f) => n + f.size, 0) > BATCH_MIB * MIB)
    throw Error('Select up to ' + BATCH_MIB + ' MiB in total.')
}
const base = '/api/v1/analyses'
export async function analyse(
  rows: Row[],
  report: (s: string) => void,
  signal: AbortSignal,
  similarity: SimilarityOptions = {},
  baseResult: Result | null = null,
): Promise<Result> {
  const form = new FormData()
  const papers = rows.map(({ paper, scheme, answersInPaper }, i) => {
    const paper_field = 'paper_' + i,
      answer_scheme_field = scheme && !answersInPaper ? 'scheme_' + i : null
    form.append(paper_field, paper)
    if (scheme && answer_scheme_field) form.append(answer_scheme_field, scheme)
    return {
      id: 'P' + (i + 1),
      paper_field,
      answer_scheme_field,
      ...(answersInPaper ? { answers_in_paper: true } : {}),
    }
  })
  form.append('manifest', JSON.stringify({ papers, ...(Object.keys(similarity).length ? { similarity } : {}) }))
  if (baseResult) {
    form.append('base_result', new Blob([JSON.stringify(baseResult)], { type: 'application/json' }), 'saved-results.json')
  }
  const unavailable =
    'Analysis service unavailable. Your selection is still here. Retry later or open the separate demo.'
  async function read(r: Response) {
    if (r.status === 410) throw Error('Analysis expired. Please submit again.')
    const body = await r.json().catch(() => null)
    if (!r.ok || !body) throw Error(body?.error?.message || unavailable)
    return body
  }
  report('Uploading papers')
  const job = await read(
    await fetch(base, {
      method: 'POST',
      body: form,
      signal: AbortSignal.any([signal, AbortSignal.timeout(600000)]),
      redirect: 'error',
    }),
  )
  if (!job.analysis_id || !job.access_token) throw Error(unavailable)
  const timeoutSeconds = Number.isSafeInteger(job.poll_timeout_seconds) && job.poll_timeout_seconds > 0
    ? job.poll_timeout_seconds : 610
  const polling = AbortSignal.any([signal, AbortSignal.timeout(timeoutSeconds * 1000)])
  const url = base + '/' + encodeURIComponent(job.analysis_id)
  let delay = 3000
  report('Queued')
  while (!polling.aborted) {
    await new Promise<void>((resolve) => {
      const done = () => {
        clearTimeout(timer)
        polling.removeEventListener('abort', done)
        resolve()
      }
      const timer = setTimeout(done, delay)
      polling.addEventListener('abort', done, { once: true })
    })
    if (polling.aborted) break
    const r = await fetch(url, {
      signal: polling,
      headers: { Authorization: 'Bearer ' + job.access_token },
      cache: 'no-store',
      redirect: 'error',
    }).catch(() => null)
    if (polling.aborted) break
    if (!r || [429, 502, 503, 504].includes(r.status)) {
      const retry = r?.headers.get('Retry-After')
      delay = Math.max(
        3000,
        Number(retry) * 1000 ||
          (retry ? Date.parse(retry) - Date.now() : 0) ||
          0,
      )
      report('Waiting to reconnect')
      continue
    }
    delay = 3000
    const state = await read(r)
    if (state.status === 'failed')
      throw Error(state.error?.message || 'Analysis failed.')
    if (state.status === 'completed') {
      const d = state.result
      if (
        d?.schema_version !== '1.0' ||
        ![d.papers, d.questions, d.logic_patterns, d.warnings].every(
          Array.isArray,
        )
      )
        throw Error('Unsupported analysis format.')
      try {
        summarise(d)
      } catch {
        throw Error('Incomplete analysis data.')
      }
      return d
    }
    if (!['queued', 'processing'].includes(state.status))
      throw Error('Unknown analysis status.')
    const stages: Record<string, string> = {
      locating_sections: 'Separating questions and answer sheets',
      extracting: 'Extracting question papers',
      extracting_schemes: 'Extracting answer sheets',
      matching: 'Matching answers',
      classifying: 'Classifying questions',
      grouping_topics: 'Grouping topics',
      aggregating: 'Preparing results',
      embedding: 'Preparing similarity vectors',
      reviewing_templates: 'Checking repeated questions',
    }
    report(stages[state.stage] ?? 'Queued')
  }
  signal.throwIfAborted()
  throw Error('Stopped waiting for analysis. The server may still be processing the upload.')
}

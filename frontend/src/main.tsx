import { useState, useRef } from 'react'
import { createRoot } from 'react-dom/client'
import {
  ArrowRight,
  ArrowUpRight,
  UploadCloud,
  Download,
  FolderOpen,
  Layers,
  BookOpen,
  Files,
  Search,
  Check,
  Lightbulb,
  Eye,
  ChevronRight,
  LayoutDashboard,
  Network,
  LibraryBig,
} from 'lucide-react'
import { MathText } from './MathText'
import '@fontsource-variable/dm-sans'
import './style.css'
import { Art } from './Art'
import { Upload } from './Upload'
import { downloadResult, openSavedResult } from './savedResults'
import {
  loadDemo,
  summarise,
  subjectOf,
  topicOf,
  unique,
  type Summary,
  type Result,
  type Question,
} from './data'

type Method = Summary['patterns'][number]
type View = 'Home' | 'Dashboard' | 'Logic explorer' | 'Question bank' | 'Upload'
const tabs = ['Dashboard', 'Logic explorer', 'Question bank'] as const
function Filter({
  name,
  items,
  value,
  set,
}: {
  name: string
  items: string[]
  value: string
  set: (v: string) => void
}) {
  return (
    <select
      aria-label={name}
      value={value}
      onChange={(e) => set(e.target.value)}
    >
      <option value="">All {name}</option>
      {unique(items)
        .sort()
        .map((x) => (
          <option key={x}>{x}</option>
        ))}
    </select>
  )
}
function SearchBox({
  query,
  set,
}: {
  query: string
  set: (s: string) => void
}) {
  return (
    <label className="search">
      <Search size={18} />
      <input
        aria-label="Search"
        placeholder="Search…"
        value={query}
        onChange={(e) => set(e.target.value)}
      />
    </label>
  )
}
function Ranking({ s, open }: { s: Summary; open: (m: Method) => void }) {
  return (
    <div className="panel rank">
      <div className="line">
        <h3>Most frequent patterns</h3>
        <small>Questions · Paper coverage</small>
      </div>
      {s.patterns.slice(0, 6).map((m, i) => (
        <button className="bar" key={m.id} onClick={() => open(m)}>
          <span className="num">{i + 1}</span>
          <strong>{m.name}</strong>
          <span className="track">
            <i style={{ width: (100 * m.count) / s.questions.length + '%' }} />
          </span>
          <b>{m.count}</b>
          <small>
            {m.coverage}/{s.papers.length} papers
          </small>
          <ChevronRight size={16} />
        </button>
      ))}
      {!s.patterns.length && <p>No confirmed patterns yet.</p>}
    </div>
  )
}
function Dashboard({
  s,
  open,
  visit,
}: {
  s: Summary
  open: (m: Method) => void
  visit?: (group: string, name: string) => void
}) {
  const [group, set] = useState(s.subject ? 'Topic' : 'Subject')
  const { papers, questions, patterns } = s
  const key = (q: Question) =>
    group === 'Subject'
      ? subjectOf(q)
      : group === 'Topic'
        ? topicOf(q)
        : papers.find((p) => p.id === q.paper_id)?.filename
  const groups = unique(questions.map(key))
    .map((k) => ({
      name: k || 'Unknown',
      count: questions.filter((q) => key(q) === k).length,
    }))
    .sort((a, b) => b.count - a.count)
  return (
    <>
      <div className="metrics">
        {[
          { label: 'Papers analysed', value: papers.length, Icon: Files },
          { label: 'Questions extracted', value: questions.length, Icon: BookOpen },
          { label: 'Logic patterns', value: patterns.length, Icon: Layers },
        ].map(({ label, value, Icon }) => (
          <div className="panel metric" key={label}>
            <Icon />
            <div>
              <small>{label}</small>
              <strong>{value}</strong>
            </div>
          </div>
        ))}
      </div>
      {papers.length > 0 && (
        <>
          <div className="columns">
            <Ranking s={s} open={open} />
            <div className="panel">
              <div className="line">
                <h3>Questions</h3>
                <select
                  aria-label="Distribution"
                  value={group}
                  onChange={(e) => set(e.target.value)}
                >
                  {(s.subject
                    ? ['Topic', 'Paper']
                    : ['Subject', 'Topic', 'Paper']
                  ).map((v) => (
                    <option key={v}>{v}</option>
                  ))}
                </select>
              </div>
              {groups.map(({ name, count }, i) => (
                <button
                  key={name}
                  className="dist"
                  onClick={() => visit?.(group, name!)}
                >
                  <div className="line">
                    {name}
                    <b>{count}</b>
                  </div>
                  <div className="track">
                    <i
                      style={{
                        width: (100 * count) / questions.length + '%',
                        background: [
                          '#3c5ce7',
                          '#16846a',
                          '#f4ab39',
                          '#9767ce',
                        ][i % 4],
                      }}
                    />
                  </div>
                </button>
              ))}
            </div>
          </div>
          <p className="note">
            Frequency counts questions using each method. One question can use
            several. Coverage counts distinct analysed papers{' '}
            {s.subject
              ? 'with questions in this subject'
              : 'across all subjects'}
            . Past frequency does not predict future exams.
          </p>
        </>
      )}
    </>
  )
}
function Steps({ m }: { m: Method }) {
  return (
    <ol>
      {m.steps.map((v, i) => (
        <li key={i}>
          <MathText value={v} />
        </li>
      ))}
    </ol>
  )
}
const frequencyOptions = {
  all: 'All frequencies',
  most: 'Most frequent first',
  least: 'Least frequent first',
  twice: 'Appears at least twice',
  five: 'Appears at least 5 times',
  once: 'Appears only once',
  unclassified: 'Unclassified questions',
} as const
type FrequencyMode = keyof typeof frequencyOptions

function matchesFrequency(mode: FrequencyMode, count: number | null) {
  switch (mode) {
    case 'twice': return count !== null && count >= 2
    case 'five': return count !== null && count >= 5
    case 'once': return count === 1
    case 'unclassified': return count === null
    default: return true
  }
}

function compareFrequencies(left: number | null, right: number | null, mode: 'most' | 'least') {
  if (left === right) return 0
  if (left === null) return 1
  if (right === null) return -1
  return mode === 'most' ? right - left : left - right
}

type Route = {
  subject: string
  topic: string
  logic: string
  template: string
  subtopic: string
  filters: Record<string, string>
  query: string
  frequency: FrequencyMode
}
const initial: Route = {
  subject: '',
  topic: '',
  logic: '',
  template: '',
  subtopic: '',
  filters: {},
  query: '',
  frequency: 'all',
}
type Visit = (
  topic: string,
  logic?: string,
  filters?: Record<string, string>,
  frequency?: FrequencyMode,
) => void
const quantity = (n: number) => n + ' question' + (n === 1 ? '' : 's')
const pageLabel = (pages: number[] | undefined, first?: number | null) => {
  if (pages && pages.length > 1) return 'pp. ' + pages.join(', ')
  const page = pages?.[0] ?? first
  return page ? 'p. ' + page : ''
}
const orders = {
  Frequency: 'Frequency · high to low',
  Low: 'Frequency · low to high',
  Coverage: 'Paper coverage · high to low',
  Name: 'Alphabetical · A–Z',
  Reverse: 'Alphabetical · Z–A',
}
type Order = keyof typeof orders
function Sort({
  label,
  value,
  set,
}: {
  label: string
  value: Order
  set: (o: Order) => void
}) {
  return (
    <label className="sort">
      {label}
      <select
        value={value}
        aria-label={label}
        onChange={(e) => set(e.target.value as Order)}
      >
        {Object.entries(orders).map(([k, v]) => (
          <option key={k} value={k}>
            {v}
          </option>
        ))}
      </select>
    </label>
  )
}
type Ranked = { name: string; count: number; coverage: number }
function compare(order: Order) {
  return (a: Ranked, b: Ranked) => {
    const alpha = a.name.localeCompare(b.name)
    switch (order) {
      case 'Name':
        return alpha
      case 'Reverse':
        return -alpha
      case 'Low':
        return a.count - b.count || alpha
      case 'Frequency':
        return b.count - a.count || alpha
      case 'Coverage':
        return b.coverage - a.coverage || b.count - a.count || alpha
    }
  }
}
function Explorer({
  s,
  visit,
  openTemplate,
  mastered,
}: {
  s: Summary
  visit: Visit
  openTemplate: (group: Summary['templates'][number]) => void
  mastered: string[]
}) {
  const [query, set] = useState('')
  const [order, sort] = useState<Order>('Frequency')
  const [topicOrder, sortTopics] = useState<Order>('Frequency')
  const [selected, select] = useState('')
  const search = query.trim().toLowerCase()
  const topics = unique(s.questions.map(topicOf))
    .filter((t) => !selected || selected === t)
    .map((topic) => {
      const questions = s.questions.filter((q) => topicOf(q) === topic)
      const patterns = s.patterns
        .map((p) => {
          const related = p.related.filter((q) => topicOf(q) === topic)
          return {
            ...p,
            related,
            count: related.length,
            coverage: unique(related.map((q) => q.paper_id)).length,
          }
        })
        .filter(
          (p) =>
            p.count &&
            [
              topic,
              p.name,
              p.description,
              p.guide?.subtopic,
              ...p.steps,
              ...p.related.map(subjectOf),
            ]
              .join(' ')
              .toLowerCase()
              .includes(search),
        )
      patterns.sort(compare(order))
      const templates = s.templates
        .filter(
          (group) =>
            group.topic === topic &&
            [group.template, group.subject, topic]
              .join(' ')
              .toLowerCase()
              .includes(search),
        )
        .sort((a, b) => b.count - a.count || a.template.localeCompare(b.template))
      return {
        topic,
        questions,
        patterns,
        templates,
        name: topic,
        count: questions.length,
        coverage: unique(questions.map((q) => q.paper_id)).length,
      }
    })
    .filter(
      (t) =>
        !search ||
        t.patterns.length ||
        t.templates.length ||
        t.topic.toLowerCase().includes(search),
    )
    .sort(compare(topicOrder))
  return (
    <>
      <div className="filters explorer-tools">
        <SearchBox query={query} set={set} />
        <Filter
          name="topics"
          items={unique(s.questions.map(topicOf))}
          value={selected}
          set={select}
        />
        <Sort label="Sort topics" value={topicOrder} set={sortTopics} />
        <Sort label="Sort methods" value={order} set={sort} />
      </div>
      <div className="line">
        <h3>Topics</h3>
        <small>
          {topics.length} {topics.length === 1 ? 'topic' : 'topics'} ·{' '}
          {quantity(topics.reduce((n, t) => n + t.count, 0))}
        </small>
      </div>
      {topics.map(({ topic, questions, patterns, templates, coverage }) => (
        <details open key={topic} className="panel topic">
          <summary>
            <ChevronRight />
            <strong>{topic}</strong>
            <small>
              {quantity(questions.length)} · {coverage}/{s.papers.length} papers
            </small>
          </summary>
          {s.hasTemplateData && <h4>Same solving method</h4>}
          {patterns.map((p) => (
            <button
              className="method"
              key={p.id}
              onClick={() => visit(topic, p.id)}
            >
              <span className="icon">
                <Network />
              </span>
              <div>
                {p.guide?.subtopic && (
                  <small className="sub">{p.guide.subtopic}</small>
                )}
                <h3>{p.name}</h3>
                <small>
                  {!s.subject && unique(p.related.map(subjectOf)).join(' · ')}
                  {mastered.includes(p.id) && ' Mastered ✓'}
                </small>
              </div>
              <div>
                <strong>{quantity(p.count)}</strong>
                <small>
                  {p.coverage}/{s.papers.length} papers
                </small>
              </div>
              <ArrowUpRight />
            </button>
          ))}
          {!patterns.length && (
            <p>No matching confirmed methods for this topic.</p>
          )}
          {s.hasTemplateData && (
            <section aria-label="Same template">
              <h4>Same template</h4>
              {templates.map((group) => (
                <button
                  className="method"
                  key={group.id}
                  onClick={() => openTemplate(group)}
                >
                  <span className="icon">
                    <Layers />
                  </span>
                  <div>
                    <h3>{group.template}</h3>
                    {!s.subject && <small>{group.subject}</small>}
                  </div>
                  <div>
                    <strong>{quantity(group.count)}</strong>
                    <small>{group.coverage}/{s.papers.length} papers</small>
                  </div>
                  <ArrowUpRight />
                </button>
              ))}
              {!templates.length && (
                <p>No matching confirmed templates for this topic.</p>
              )}
            </section>
          )}
          <button className="link" onClick={() => visit(topic)}>
            All questions in {topic} <ArrowRight />
          </button>
        </details>
      ))}
      {!topics.length && (
        <p>No patterns found. Try a different search or subject.</p>
      )}
    </>
  )
}
function Bank({
  s,
  route,
  update,
  visit,
  browse,
  mastered,
  mark,
  completed,
  toggle,
}: {
  s: Summary
  route: Route
  update: (r: Route) => void
  visit: Visit
  browse: () => void
  mastered: string[]
  mark: (id: string) => void
  completed: string[]
  toggle: (id: string) => void
}) {
  const { topic, logic, template, filters, query, subtopic, frequency } = route
  const inTopic = s.patterns.filter(
    (p) => !topic || p.related.some((q) => topicOf(q) === topic),
  )
  const subtopics = unique(
    inTopic.flatMap((p) => (p.guide?.subtopic ? [p.guide.subtopic] : [])),
  )
  const available = inTopic.filter(
    (p) => !subtopic || p.guide?.subtopic === subtopic,
  )
  const selectSub = (v: string) =>
    update({ ...initial, subject: s.subject, topic, subtopic: v, frequency })
  const m = available.find((p) => p.id === logic)
  const templateGroup = s.templates.find((g) => g.id === template)
  const rows = s.all.map((q) => {
    const p = s.papers.find((p) => p.id === q.paper_id)!
    const methods = s.patterns.filter((m) => m.related.includes(q))
    const tags: Record<string, string[]> = {
      papers: [p.filename],
      years: [String(p.year ?? 'Unknown')],
      schools: [p.school || 'Unknown'],
      levels: [p.education_level || 'Unknown'],
    }
    // The subject summary orders methods by count before any bank filters apply.
    const frequencyMethod = logic ? methods.find((m) => m.id === logic) : methods[0]
    return { q, p, methods, tags, frequencyMethod, count: frequencyMethod?.count ?? null }
  })
  const scoped = rows.filter(
    ({ q, methods }) =>
      (template ? !!templateGroup?.question_ids.includes(q.id) : !topic || topicOf(q) === topic) &&
      (!subtopic || methods.some((p) => p.guide?.subtopic === subtopic)) &&
      (!logic || methods.some((p) => p.id === logic)),
  )
  const list = scoped.filter(
    ({ q, tags, count }) =>
      matchesFrequency(frequency, count) &&
      Object.entries(filters).every(([k, v]) => !v || tags[k].includes(v)) &&
      [
        q.question_number,
        q.stem,
        q.question,
        subjectOf(q),
        topicOf(q),
        q.topic,
        q.marks,
        ...q.logic_ids.map((id) => s.patterns.find((p) => p.id === id)?.name),
        ...Object.values(tags).flat(),
      ]
        .join(' ')
        .toLowerCase()
        .includes(query.toLowerCase().trim()),
  )
  if (frequency === 'most' || frequency === 'least') {
    list.sort((a, b) => compareFrequencies(a.count, b.count, frequency))
  }
  return (
    <>
      <div className="crumbs">
        <button onClick={browse}>{s.subject || 'All Subjects'}</button>
        {topic && (
          <>
            <ChevronRight />
            <button onClick={() => visit(topic, '', {}, frequency)}>{topic}</button>
          </>
        )}
        {subtopic && (
          <>
            <ChevronRight />
            <button onClick={() => selectSub(subtopic)}>{subtopic}</button>
          </>
        )}
        {m && (
          <>
            <ChevronRight />
            <strong>{m.name}</strong>
          </>
        )}
        {templateGroup && (
          <>
            <ChevronRight />
            <strong>Same template</strong>
          </>
        )}
      </div>
      {templateGroup && (
        <article className="panel detail">
          <div className="line">
            <span className="badge">Same template</span>
            <small>
              {quantity(templateGroup.count)} · {templateGroup.coverage} of{' '}
              {s.papers.length} papers
            </small>
          </div>
          <h2>{templateGroup.template}</h2>
        </article>
      )}
      {m && (
        <article className="panel detail">
          <div className="line">
            <span className="badge">Answering logic</span>
            <small>
              {quantity(m.count)} · {m.coverage} of {s.papers.length} papers in{' '}
              {s.subject || 'all subjects'}
            </small>
          </div>
          <h2>{m.name}</h2>
          <small>
            {unique(m.related.map(subjectOf)).join(' · ')} ·{' '}
            {topic || 'Across topics'} {subtopic && ' / ' + subtopic}
          </small>
          {m.guide && <h3>When to use it</h3>}
          <p>
            <MathText value={m.description} />
          </p>
          {m.guide?.formula && (
            <div className="formula">
              <MathText value={m.guide.formula} />
            </div>
          )}
          <h3>Answering steps</h3>
          <Steps m={m} />
          <div className="actions">
            <button
              className="primary"
              onClick={() => document.getElementById('practice')?.focus()}
            >
              Practise related questions <ArrowRight />
            </button>
            <button
              aria-pressed={mastered.includes(m.id)}
              className="secondary"
              onClick={() => mark(m.id)}
            >
              {mastered.includes(m.id) ? 'Mastered ✓' : 'Mark as mastered'}
            </button>
          </div>
        </article>
      )}
      <h3 tabIndex={-1} id="practice">
        {m || templateGroup ? 'Related questions' : 'Filter questions'}
      </h3>
      <div className="filters">
        <Filter
          name="topics"
          items={s.all.map(topicOf)}
          value={topic}
          set={(v) => visit(v, '', {}, frequency)}
        />
        {topic && subtopics.length > 0 && (
          <Filter
            name="subtopics"
            items={subtopics}
            value={subtopic}
            set={selectSub}
          />
        )}
        <select
          aria-label="patterns"
          value={logic}
          onChange={(e) =>
            e.target.value ? visit(topic, e.target.value, {}, frequency) : selectSub(subtopic)
          }
        >
          <option value="">All patterns</option>
          {available.map((p) => (
            <option value={p.id} key={p.id}>
              {p.name}
            </option>
          ))}
        </select>
        <SearchBox query={query} set={(v) => update({ ...route, query: v })} />
        {Object.keys(rows[0]?.tags || {}).map((k) => {
          const items = unique(scoped.flatMap((r) => r.tags[k]))
          return (
            items.some((i) => i !== 'Unknown') && (
              <Filter
                key={k}
                name={k}
                items={items}
                value={filters[k] || ''}
                set={(v) =>
                  update({ ...route, filters: { ...filters, [k]: v } })
                }
              />
            )
          )
        })}
        <select
          aria-label="Pattern frequency"
          title="Solving method occurrences across analysed questions in the selected subject"
          value={frequency}
          onChange={(event) =>
            update({ ...route, frequency: event.target.value as FrequencyMode })
          }
        >
          {Object.entries(frequencyOptions).map(([value, label]) => (
            <option key={value} value={value}>{label}</option>
          ))}
        </select>
        <button
          className="link"
          onClick={() => {
            visit('')
          }}
        >
          Reset
        </button>
      </div>
      <p>
        {quantity(list.length)} ·{' '}
        {list.filter(({ q }) => completed.includes(q.id)).length} completed this
        session
      </p>
      {!list.length && (
        <p>No questions found. Reset filters or try a different search.</p>
      )}
      {list.map(({ q, p, methods, frequencyMethod }) => (
        <article className="panel question" key={q.id}>
          <div className="line">
            <small>
              {[
                subjectOf(q), topicOf(q), p.filename, q.section,
                pageLabel(q.source_pages, q.source_page),
                q.question_number && 'Q' + q.question_number,
              ].filter(Boolean).join(' · ')}
            </small>
            <strong>{q.marks ?? '—'} marks</strong>
          </div>
          {q.stem && (
            <p>
              <MathText value={q.stem} />
              {!!q.stem_source_pages?.length && (
                <small> · Shared stem {pageLabel(q.stem_source_pages)}</small>
              )}
            </p>
          )}
          <h3>
            <MathText value={q.question || 'Unreadable question'} />
          </h3>
          <div className="question-frequency">
            {frequencyMethod ? (
              <>
                <span>{frequencyMethod.name}</span>
                <span className="badge">
                  Appears {frequencyMethod.count} {frequencyMethod.count === 1 ? 'time' : 'times'}
                </span>
              </>
            ) : (
              <span className="badge">Unclassified</span>
            )}
          </div>
          {q.question && (
            <textarea
              aria-label={'Attempt ' + q.question_number}
              placeholder="Write your attempt here…"
            />
          )}
          {methods.length ? (
            <details>
              <summary>
                <Lightbulb /> Show reasoning hints
              </summary>
              {methods.map((m) => (
                <div key={m.id}>
                  <button
                    className="link"
                    onClick={() => visit(topicOf(q), m.id, {}, frequency)}
                  >
                    {m.name} <ArrowUpRight />
                  </button>
                  <small> · Appears {m.count} {m.count === 1 ? 'time' : 'times'}</small>
                  <Steps m={m} />
                </div>
              ))}
            </details>
          ) : (
            <p>Classification {q.classification_status}</p>
          )}
          {q.answer_status === 'matched' ? (
            <details>
              <summary>
                <Eye /> Reveal{' '}
                {q.answer_kind === 'rubric' ? 'marking rubric' : 'answer'}
              </summary>
              <p>
                <MathText value={q.answer} />
              </p>
              <small>
                {[
                  q.answer_kind?.replaceAll('_', ' '),
                  p.answers_in_paper ? 'Same PDF' : p.answer_scheme_filename,
                  pageLabel(q.answer_source_pages, q.answer_source_page),
                ].filter(Boolean).join(' · ')}
              </small>
            </details>
          ) : q.answer_status === 'mismatched' ? (
            <p>Answer withheld because the answer sheet does not match this question.</p>
          ) : (
            <p>Answer {q.answer_status}</p>
          )}
          <button
            className="link"
            aria-pressed={completed.includes(q.id)}
            onClick={() => toggle(q.id)}
          >
            <Check /> {completed.includes(q.id) ? 'Completed' : 'Mark complete'}
          </button>
        </article>
      ))}
    </>
  )
}
const empty: Result = {
  schema_version: '1.0',
  papers: [],
  questions: [],
  logic_patterns: [],
  warnings: [],
}
const emptyCopy = {
  Dashboard: [
    'No papers analysed yet',
    'Upload your papers to see which answering methods appear most often.',
  ],
  'Logic explorer': [
    'No patterns yet',
    'Analyse your papers to discover shared reasoning steps across questions.',
  ],
  'Question bank': [
    'No questions yet',
    'Upload a paper and its answer scheme to practise questions and reveal answers.',
  ],
}
function useWorkspace() {
  const [route, update] = useState<Route>(initial)
  const [result, setResult] = useState<Result | null>(null)
  const [resultRevision, bumpResultRevision] = useState(0)
  const [completed, complete] = useState<string[]>([])
  const [mastered, master] = useState<string[]>([])
  function reset(next: Result | null) {
    update(initial)
    setResult(next)
    bumpResultRevision((revision) => revision + 1)
    complete([])
    master([])
  }
  return { route, update, result, resultRevision, reset, completed, complete, mastered, master }
}
function App() {
  const [page, view] = useState<View>('Home')
  const [appendMode, setAppendMode] = useState(false)
  const student = useWorkspace()
  const demo = useWorkspace()
  const inDemo = demo.result !== null
  const { route, update, result, resultRevision, completed, complete, mastered, master } =
    inDemo ? demo : student
  const data = result ?? empty
  const [demoError, setDemoError] = useState(false)
  const [savedResultError, setSavedResultError] = useState('')
  const [analysisRunning, setAnalysisRunning] = useState(false)
  const savedResultInput = useRef<HTMLInputElement>(null)
  const pending = useRef(0)
  const s = summarise(data, route.subject)
  const sheetWarnings = s.warnings.filter((w) =>
    ['mismatched_scheme', 'partially_mismatched_scheme', 'unverified_scheme', 'conflicting_schemes'].includes(w.code ?? ''),
  )
  const otherWarnings = s.warnings.filter((w) => !sheetWarnings.includes(w))
  const analysedPapers = data.papers.filter((paper) => paper.status === 'analysed').length
  const classificationUnavailable = s.warnings.some((w) => w.code === 'classification_unavailable')
  const classificationPartial = s.warnings.some((w) => w.code === 'classification_partial')
  const hasPaperGaps = !s.subject && analysedPapers < data.papers.length
  const partial = !!result && !inDemo && (
    s.warnings.some((w) => w.code !== 'duplicate_paper') ||
    (!s.subject && data.papers.some((p) => p.status === 'failed'))
  )
  const go = (v: View, append = false) => {
    pending.current++
    setDemoError(false)
    setSavedResultError('')
    if (v === 'Upload') {
      setAppendMode(append)
      demo.reset(null)
    }
    view(v)
    window.scrollTo(0, 0)
  }
  async function preview() {
    const request = ++pending.current
    try {
      const examples = await loadDemo()
      if (request !== pending.current) return
      demo.reset(examples)
      go('Dashboard')
    } catch {
      if (request === pending.current) setDemoError(true)
    }
  }
  async function openResultFile(file: File) {
    const request = ++pending.current
    setSavedResultError('')
    try {
      const opened = await openSavedResult(file)
      if (request !== pending.current) return
      demo.reset(null)
      student.reset(opened)
      go('Dashboard')
    } catch (error) {
      if (request === pending.current) {
        setSavedResultError(error instanceof Error ? error.message : 'Could not open the saved results.')
      }
    }
  }
  const openSaved = (
    <button className="secondary" disabled={analysisRunning} onClick={() => savedResultInput.current?.click()}>
      <FolderOpen /> Open saved results
    </button>
  )
  const explore = (
    <button className="secondary" onClick={preview}>
      Explore demo <ArrowRight />
    </button>
  )
  const selectSubject = (subject: string) => {
    if (subject !== route.subject) update({ ...initial, subject })
  }
  const visit: Visit = (topic, logic = '', filters = {}, frequency = 'all') => {
    const method = s.patterns.find((p) => p.id === logic)
    const topics = unique(method?.related.map(topicOf) ?? [])
    const subtopic = method?.guide?.subtopic || ''
    update({
      ...initial,
      subject: route.subject,
      topic: topic || (topics.length === 1 ? topics[0] : ''),
      logic,
      filters,
      subtopic,
      frequency,
    })
    go('Question bank')
  }
  const open = (m: Method) => visit('', m.id)
  const openTemplate = (group: Summary['templates'][number]) => {
    update({
      ...initial,
      subject: route.subject,
      topic: group.topic,
      template: group.id,
    })
    go('Question bank')
  }
  const distribution = (group: string, name: string) => {
    if (group === 'Subject') selectSubject(name)
    else if (group === 'Topic') visit(name)
    else visit('', '', { papers: name })
  }
  const flip = (a: string[], k: string) =>
    a.includes(k) ? a.filter((v) => v !== k) : [...a, k]
  const upload = (
    <button className="primary" onClick={() => go('Upload')}>
      <UploadCloud /> Upload papers
    </button>
  )
  return (
    <>
      <header>
        <div className="wrap nav">
          <button className="brand" onClick={() => go('Home')}>
            <span>
              <Layers />
            </span>
            Method
          </button>
          <nav>
            {tabs.map((v, i) => {
              const Icon = [LayoutDashboard, Network, LibraryBig][i]
              return (
                <button
                  key={v}
                  aria-current={v === page ? 'page' : undefined}
                  onClick={() => go(v)}
                >
                  <Icon />
                  {v}
                </button>
              )
            })}
          </nav>
          {upload}
        </div>
      </header>
      <main>
        <input
          type="file"
          hidden
          ref={savedResultInput}
          aria-label="Saved results file"
          accept=".json,application/json"
          onChange={(event) => {
            const file = event.currentTarget.files?.[0]
            event.currentTarget.value = ''
            if (file) void openResultFile(file)
          }}
        />
        {savedResultError && (
          <p role="alert" className="wrap warning">{savedResultError}</p>
        )}
        {demoError && (
          <p role="alert" className="wrap warning">
            Could not load the demo. Please try again.
          </p>
        )}
        {inDemo && (
          <div className="demo-banner">
            <div className="wrap line">
              <strong>Demo mode · Synthetic examples</strong>
              <button
                className="secondary"
                onClick={() => {
                  demo.reset(null)
                  go('Dashboard')
                }}
              >
                Exit Demo
              </button>
            </div>
          </div>
        )}
        <div hidden={page !== 'Upload'}>
          <Upload
            done={(d) => {
              student.reset(d)
              if (!inDemo) go('Dashboard')
            }}
            preview={preview}
            onAnalysisRunning={setAnalysisRunning}
            baseResult={appendMode ? student.result : null}
          />
        </div>
        {page === 'Home' ? (
          <>
            <div className="hero">
              <div className="wrap intro">
                <div>
                  <div className="eyebrow">
                    <span /> AI-powered revision
                  </div>
                  <h1>
                    Spot the patterns.
                    <br />
                    <em>Study smarter.</em>
                  </h1>
                  <p>
                    Turn past papers into a revision plan. Find questions that
                    use the same reasoning, even when the wording and topics
                    change.
                  </p>
                  <div className="actions">
                    {upload}
                    {inDemo ? (
                      <button
                        className="secondary"
                        onClick={() => go('Dashboard')}
                      >
                        View demo
                      </button>
                    ) : (
                      explore
                    )}
                    {openSaved}
                  </div>
                </div>
                <Art />
              </div>
            </div>
            <section className="wrap preview">
              <h2>How it works</h2>
              <div className="cards">
                <article className="panel">
                  <span className="badge">01</span>
                  <h3>Upload your papers</h3>
                  <p>
                    Pair each exam PDF with its answer scheme. You can include
                    different subjects in one batch.
                  </p>
                </article>
                <article className="panel">
                  <span className="badge">02</span>
                  <h3>Find recurring methods</h3>
                  <p>
                    See which questions call for the same reasoning and how
                    often each method appears across your papers.
                  </p>
                </article>
                <article className="panel">
                  <span className="badge">03</span>
                  <h3>Practise by pattern</h3>
                  <p>
                    Choose a method, try related questions and reveal the steps
                    or answer when you need them.
                  </p>
                </article>
              </div>
            </section>
          </>
        ) : (
          page !== 'Upload' && (
            <section
              key={inDemo ? 'demo' : 'student'}
              className="wrap workspace"
            >
              <div className="line">
                <h1>{page}</h1>
                <div className="actions">
                  {result && !inDemo && (
                    <button className="secondary" onClick={() => {
                      try {
                        downloadResult(result)
                      } catch {
                        setSavedResultError('Could not download the results.')
                      }
                    }}>
                      <Download /> Download results
                    </button>
                  )}
                  {result && !inDemo && (
                    <button className="secondary" disabled={analysisRunning} onClick={() => go('Upload', true)}>
                      <UploadCloud /> Add papers to these results
                    </button>
                  )}
                  {openSaved}
                </div>
              </div>
              {result && (
                <div className="subjects" role="group" aria-label="Subjects">
                  {['', ...s.subjects].map((subject) => (
                    <button
                      key={subject}
                      aria-pressed={subject === route.subject}
                      onClick={(e) => {
                        selectSubject(subject)
                        e.currentTarget.scrollIntoView({
                          inline: 'nearest',
                          block: 'nearest',
                        })
                      }}
                    >
                      {subject || 'All Subjects'}
                    </button>
                  ))}
                </div>
              )}
              {(s.warnings.length > 0 || partial || hasPaperGaps) && (
                <details key={resultRevision} className="warning result-warnings">
                  <summary>
                    <ChevronRight size={18} aria-hidden="true" />
                    <span>Analysis warnings</span>
                    {s.warnings.length > 0 && (
                      <small>{s.warnings.length + (s.warnings.length === 1 ? ' warning' : ' warnings')}</small>
                    )}
                  </summary>
                  {sheetWarnings.length > 0 && (
                    <div className="result-warning-section">
                      <strong>Review your answer sheets</strong>
                      <ul>
                        {sheetWarnings.map((warning, i) => {
                          const paper = data.papers.find((p) => p.id === warning.paper_id)
                          return (
                            <li key={i}>
                              {paper && (
                                <strong>
                                  {paper.filename}
                                  {!paper.answers_in_paper && paper.answer_scheme_filename &&
                                    ' / ' + paper.answer_scheme_filename}
                                  {' · '}
                                </strong>
                              )}
                              {warning.message}
                            </li>
                          )
                        })}
                      </ul>
                      <button className="secondary" onClick={() => go('Upload')}>
                        {sheetWarnings.some((warning) => warning.code === 'mismatched_scheme')
                          ? 'Upload corrected files'
                          : 'Review uploaded files'}
                      </button>
                    </div>
                  )}
                  {partial && (
                    <section className="result-warning-section" aria-label="Analysis status">
                      <strong>Partial analysis</strong>
                      <div>
                        {classificationUnavailable
                          ? 'Extracted questions and verified answers are available in the Question Bank. Subject, topic and answering methods could not be classified.'
                          : classificationPartial
                            ? 'Some questions could not be classified. Successful classifications and extracted questions are still available.'
                            : 'Some papers, page ranges or answers need review. Available results are shown below.'}
                      </div>
                      {(classificationUnavailable || classificationPartial) && page !== 'Question bank' && (
                        <button className="link" onClick={() => go('Question bank')}>
                          Open extracted questions
                        </button>
                      )}
                    </section>
                  )}
                  {(otherWarnings.length > 0 ||
                    hasPaperGaps) && (
                    <div className="result-warning-section">
                      {!s.subject && (
                        <strong>
                          {analysedPapers} of {data.papers.length} papers analysed
                        </strong>
                      )}
                      {otherWarnings.map((w, i) => {
                        const paper = data.papers.find((item) => item.id === w.paper_id)
                        const file = w.code === 'unreadable_scheme'
                          ? paper?.answer_scheme_filename
                          : paper?.filename
                        return <div key={i}>{file && <strong>{file} · </strong>}{w.message}</div>
                      })}
                    </div>
                  )}
                </details>
              )}
              {!result ? (
                <>
                  {page === 'Dashboard' && <Dashboard s={s} open={open} />}
                  <div className="panel empty">
                    <h2>{emptyCopy[page][0]}</h2>
                    <p>{emptyCopy[page][1]}</p>
                    <div className="actions">
                      {upload}
                      {explore}
                    </div>
                  </div>
                </>
              ) : page === 'Dashboard' ? (
                <Dashboard
                  key={s.subject}
                  s={s}
                  open={open}
                  visit={distribution}
                />
              ) : page === 'Logic explorer' ? (
                <Explorer
                  s={s}
                  key={s.subject}
                  visit={visit}
                  openTemplate={openTemplate}
                  mastered={mastered}
                />
              ) : (
                <Bank
                  s={s}
                  visit={visit}
                  route={route}
                  update={update}
                  browse={() => go('Logic explorer')}
                  mastered={mastered}
                  mark={(k) => master(flip(mastered, k))}
                  completed={completed}
                  toggle={(k) => complete(flip(completed, k))}
                />
              )}
            </section>
          )
        )}
      </main>
    </>
  )
}
createRoot(document.getElementById('root')!).render(<App />)

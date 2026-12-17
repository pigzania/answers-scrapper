import { subjectOf, topicOf, type Result } from './data'

const record = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null && !Array.isArray(value)
const text = (value: unknown) => typeof value === 'string'
const number = (value: unknown) => typeof value === 'number' && Number.isFinite(value)
const texts = (value: unknown) => Array.isArray(value) && value.every(text)
const pages = (value: unknown) => value === undefined ||
  (Array.isArray(value) && value.every((page) => Number.isSafeInteger(page) && page > 0))
const maybeText = (value: unknown) => value == null || text(value)
const maybeNumber = (value: unknown) => value == null || number(value)

type Shape = Record<string, (value: unknown) => boolean>
function rows(value: unknown, shape: Shape) {
  return Array.isArray(value) && value.every((row) => record(row) &&
    Object.entries(shape).every(([name, valid]) => valid(row[name])),
  )
}

function decode(value: unknown): Result {
  const result = record(value) && value.status === 'completed' ? value.result : value
  if (!record(result) || result.schema_version !== '1.0')
    throw Error('Choose a saved analysis JSON file in result format 1.0.')

  if (
    !rows(result.papers, {
      id: text, filename: text, status: text, school: maybeText, year: maybeNumber,
      subject: maybeText, education_level: maybeText, duplicate_of: maybeText,
      answer_scheme_filename: maybeText, answer_scheme_status: maybeText,
      answers_in_paper: (value) => value === undefined || typeof value === 'boolean',
    }) ||
    !rows(result.questions, {
      id: text, paper_id: text, question_number: text, question_status: text,
      question: maybeText, subject: maybeText, topic: maybeText, topic_group: maybeText, section: maybeText,
      stem: maybeText, marks: maybeNumber, logic_ids: texts, classification_status: text,
      answer: maybeText, answer_status: text, answer_kind: maybeText,
      source_page: maybeNumber, source_pages: pages, stem_source_pages: pages,
      answer_source_page: maybeNumber, answer_source_pages: pages,
    }) ||
    !rows(result.logic_patterns, {
      id: text, name: text, description: text, steps: texts, question_ids: texts,
      topic: maybeText, frequency: number, distinct_paper_count: number,
      guide: (value) => value === undefined || (record(value) &&
        maybeText(value.subtopic) && maybeText(value.formula)),
    }) ||
    !rows(result.warnings, { message: text, code: maybeText, paper_id: maybeText, question_id: maybeText }) ||
    (result.template_groups !== undefined && !rows(result.template_groups, {
      id: text, subject: text, topic: text, template: text, question_ids: texts,
    }))
  ) {
    throw Error('This file contains incomplete or invalid analysis data.')
  }
  return groupSavedTopics(result as Result)
}

function groupSavedTopics(result: Result): Result {
  const catalogues = new Map<string, Map<string, string>>()
  for (const question of result.questions) {
    const label = question.topic_group?.trim() || question.topic?.split(':', 1)[0].trim()
    if (!label) continue
    const subject = subjectOf(question)
    const topics = catalogues.get(subject) ?? new Map<string, string>()
    if (!topics.has(label.toLowerCase())) topics.set(label.toLowerCase(), label)
    catalogues.set(subject, topics)
  }

  const prefixes = new Map([...catalogues].map(([subject, topics]) =>
    [subject, [...topics.entries()].sort(([a], [b]) => a.length - b.length)],
  ))
  const questions = result.questions.map((question) => {
    const label = question.topic?.trim().toLowerCase()
    if (!label || question.topic_group?.trim()) return question
    const group = prefixes.get(subjectOf(question))?.find(([parent]) =>
      label === parent || [':', ' and ', ' (', ' - ', ' – ', ' — '].some((separator) =>
        label.startsWith(parent + separator),
      ),
    )?.[1]
    return group && group !== question.topic ? { ...question, topic_group: group } : question
  })
  const byId = new Map(questions.map((question) => [question.id, question]))
  const template_groups = result.template_groups?.map((group) => {
    const members = group.question_ids.map((id) => byId.get(id))
    const originalTopic = members.find((question) => question?.topic === group.topic)
    return originalTopic ? { ...group, topic: topicOf(originalTopic) } : group
  })
  return { ...result, questions, ...(template_groups && { template_groups }) }
}

export async function openSavedResult(file: File): Promise<Result> {
  const source = await file.text()
  let value: unknown
  try {
    value = JSON.parse(source)
  } catch {
    throw Error('Could not read this file as JSON.')
  }
  return decode(value)
}

export function downloadResult(result: Result) {
  const { schema_version, papers, questions, logic_patterns, warnings, template_groups } = result
  const saved = { schema_version, papers, questions, logic_patterns, warnings, template_groups }
  const file = new Blob([JSON.stringify(saved, null, 2) + '\n'], { type: 'application/json' })
  const url = URL.createObjectURL(file)
  const link = document.createElement('a')
  link.href = url
  const timestamp = new Date().toISOString().slice(0, 19).replace(/:/g, '-')
  link.download = 'method-results-' + timestamp + '.json'
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

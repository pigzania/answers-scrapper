import { expect, test } from '@playwright/test'
import demo from '../src/demo.json' with { type: 'json' }

const papers = [
  { ...demo.papers[0], id: 'local', filename: 'Local.pdf', school: 'Local School', year: 2024 },
  { ...demo.papers[0], id: 'other', filename: 'Other.pdf', school: 'Other School', year: 2025 },
]
const questions = [
  { kind: 'Once', logic_ids: ['once'] },
  { kind: 'Multiple methods', logic_ids: ['twice', 'common'] },
  { kind: 'Twice', logic_ids: ['twice'] },
  { kind: 'Unknown method', logic_ids: ['common'] },
  { kind: 'Common A', logic_ids: ['common'] },
  { kind: 'Common B', logic_ids: ['common'] },
  { kind: 'Common C', logic_ids: ['common'] },
  { kind: 'Common D', logic_ids: ['common'] },
  { kind: 'Economics example', logic_ids: ['common'] },
].map(({ kind, logic_ids }, i) => ({
  ...demo.questions[0],
  id: 'Q' + i,
  question_number: String(i + 1),
  question: kind,
  paper_id: i === 1 || i === 2 ? 'local' : 'other',
  subject: i === 8 ? 'Economics' : 'Mathematics',
  topic: 'Frequency fixture',
  logic_ids,
  classification_status: i === 3 ? 'uncertain' : 'confirmed',
}))

const logic_patterns = [
  { id: 'once', name: 'Single method' },
  { id: 'twice', name: 'Second method' },
  { id: 'common', name: 'Common method' },
].map(({ id, name }) => ({
  ...demo.logic_patterns[0], id, name,
  // The bank should derive its display counts from confirmed question links.
  question_ids: [], frequency: 999, distinct_paper_count: 999,
}))

test('frequency orders and filters confirmed methods within the selected subject', async ({ page }) => {
  await page.goto('/')
  await page.getByLabel('Saved results file').setInputFiles({
    name: 'frequency.json',
    mimeType: 'application/json',
    buffer: Buffer.from(JSON.stringify({
      schema_version: '1.0', papers, questions, logic_patterns, warnings: [],
    })),
  })
  await page.getByRole('button', { name: 'Mathematics', exact: true }).click()
  const bank = page.getByRole('button', { name: 'Question bank', exact: true })
  await bank.click()

  const frequency = page.getByLabel('Pattern frequency')
  const titles = page.locator('.question h3')
  const card = (name: string) => page.locator('.question').filter({ has: page.getByRole('heading', { name, exact: true }) })
  const verifyOrder = async (names: string[]) => expect(titles).toHaveText(names)
  const common = ['Multiple methods', 'Common A', 'Common B', 'Common C', 'Common D']
  await expect(frequency.locator('option')).toHaveText([
    'All frequencies', 'Most frequent first', 'Least frequent first', 'Appears at least twice',
    'Appears at least 5 times', 'Appears only once', 'Unclassified questions',
  ])
  await expect(frequency).toHaveValue('all')
  await expect(page.getByLabel('marks', { exact: true })).toHaveCount(0)
  await verifyOrder(['Once', 'Multiple methods', 'Twice', 'Unknown method', ...common.slice(1)])
  await expect(card('Multiple methods').locator('.question-frequency')).toContainText('Appears 5 times')
  await expect(card('Unknown method').locator('.question-frequency')).toHaveText('Unclassified')

  await frequency.selectOption('most')
  await verifyOrder([...common, 'Twice', 'Once', 'Unknown method'])
  await frequency.selectOption('least')
  await verifyOrder(['Once', 'Twice', ...common, 'Unknown method'])
  await frequency.selectOption('twice')
  await verifyOrder(['Multiple methods', 'Twice', ...common.slice(1)])
  await frequency.selectOption('once')
  await verifyOrder(['Once'])
  await frequency.selectOption('unclassified')
  await verifyOrder(['Unknown method'])
  await frequency.selectOption('five')
  await verifyOrder(common)

  await page.getByLabel('schools').selectOption('Local School')
  await page.getByLabel('papers', { exact: true }).selectOption('Local.pdf')
  await page.getByLabel('years').selectOption('2024')
  await page.getByLabel('Search').fill('Multiple')
  await verifyOrder(['Multiple methods'])
  await expect(card('Multiple methods').locator('.question-frequency')).toContainText('Appears 5 times')

  await page.getByLabel('patterns').selectOption('twice')
  await expect(frequency).toHaveValue('five')
  await expect(titles).toHaveCount(0)
  await frequency.selectOption('twice')
  await verifyOrder(['Multiple methods', 'Twice'])
  await expect(card('Multiple methods').locator('.question-frequency')).toHaveText('Second methodAppears 2 times')

  await page.getByRole('button', { name: 'Reset', exact: true }).click()
  await expect(frequency).toHaveValue('all')
  await page.getByRole('button', { name: 'Economics', exact: true }).click()
  await frequency.selectOption('once')
  await verifyOrder(['Economics example'])
  await expect(card('Economics example').locator('.question-frequency')).toContainText('Appears 1 time')

  await page.getByRole('button', { name: 'Method', exact: true }).click()
  await page.getByRole('button', { name: 'Explore demo' }).click()
  await bank.click()
  await expect(frequency).toHaveValue('all')
  await page.getByRole('button', { name: 'Exit Demo' }).click()
  await bank.click()
  await expect(frequency).toHaveValue('once')
  await verifyOrder(['Economics example'])
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy()
})

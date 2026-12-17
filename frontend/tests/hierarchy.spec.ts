import { test, expect } from '@playwright/test'
import data from '../src/demo.json' with { type: 'json' }
test('subject overview, topics, method, practice and navigation', async ({
  page,
}, info) => {
  await page.goto('/')
  const click = (name: string) =>
    page.getByRole('button', { name, exact: true }).click()
  const capture = async (name: string) => {
    await page.evaluate(() => document.fonts.ready)
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBeTruthy()
    await page.screenshot({
      path: 'test-results/' + info.project.name + '-' + name + '.png',
      fullPage: true,
    })
  }
  await click('Explore demo')
  await expect(page.locator('.subjects button')).toHaveText([
    'All Subjects',
    'Biology',
    'Economics',
    'Mathematics',
  ])
  await click('Mathematics')
  await expect(page.locator('.metric strong')).toHaveText(['2', '5', '3'])
  await expect(page.getByLabel('Distribution')).toHaveValue('Topic')
  await expect(page.locator('.warning')).toHaveCount(0)
  await expect(
    page
      .locator('.bar')
      .filter({ hasText: 'Integrate by parts' })
      .locator('small'),
  ).toHaveText('1/2 papers')
  await capture('dashboard')
  await page.locator('.dist').filter({ hasText: 'Integration' }).click()
  await expect(page.locator('.question')).toHaveCount(3)
  await expect(page.getByLabel('patterns').locator('option')).toHaveText([
    'All patterns',
    'Find area between curves',
    'Integrate by parts',
  ])
  await click('Logic explorer')
  await expect(page.locator('.subjects [aria-pressed=true]')).toHaveText(
    'Mathematics',
  )
  const topic = page.locator('.topic').filter({ hasText: 'Integration' })
  await expect(topic.locator('summary')).toContainText('3 questions')
  await topic.locator('summary').click()
  await expect(topic.locator('.method').first()).toBeHidden()
  await topic.locator('summary').click()
  await page.getByLabel('Sort methods').selectOption('Name')
  await expect(topic.locator(':scope > .method h3')).toHaveText([
    'Find area between curves',
    'Integrate by parts',
  ])
  await capture('explorer')
  await topic.getByText('Find area between curves').click()
  await expect(page.locator('.crumbs')).toContainText(
    'MathematicsIntegrationFind area between curves',
  )
  await expect(page.locator('.question')).toHaveCount(2)
  await page.getByText('Reveal answer').first().click()
  await expect(page.locator('.katex-display').first()).toBeVisible()
  await capture('bank')
  await click('Dashboard')
  await click('Question bank')
  await expect(page.locator('.question')).toHaveCount(2)
  await page.getByLabel('topics').selectOption('Differentiation')
  await expect(page.getByLabel('patterns').locator('option')).toHaveText([
    'All patterns',
    'Classify stationary points with the second derivative',
  ])
  await click('Economics')
  await expect(page.getByLabel('topics')).toHaveValue('')
  await expect(page.getByLabel('patterns')).toHaveValue('')
  await page.getByText('Analysis warnings', { exact: true }).click()
  await expect(page.locator('.warning')).toContainText('Economics')
  await click('Dashboard')
  await page
    .locator('.bar')
    .filter({ hasText: 'Build CPI from a weighted basket' })
    .click()
  await expect(page.locator('.question')).toHaveCount(2)
  await click('Exit Demo')
  await expect(page.locator('.subjects')).toHaveCount(0)
})
test('mixed paper, dynamic and unknown labels, overlapping methods, scoped warnings', async ({
  page,
}) => {
  const paper = data.papers[0]
  const q = {
    ...data.questions[0],
    subject: 'Linguistics',
    topic: 'Semantics',
    logic_ids: ['L0', 'L1'],
  }
  const result = {
    ...data,
    papers: [{ ...paper, subject: null }, data.papers[1]],
    questions: [
      q,
      { ...q, id: 'extra', subject: null, topic: null, logic_ids: ['L1'] },
      { ...q, id: 'another', paper_id: data.papers[1].id, logic_ids: ['L0'] },
    ],
    warnings: [
      { message: 'Only unknown', question_id: 'extra', paper_id: paper.id },
    ],
  }
  await page.route('**/api/v1/analyses', (r) =>
    r.fulfill({
      status: 202,
      json: { analysis_id: 'mix', access_token: 'mock' },
    }),
  )
  await page.route('**/analyses/mix', (r) =>
    r.fulfill({ json: { status: 'completed', result } }),
  )
  await page.goto('/')
  await page.getByRole('button', { name: 'Upload papers' }).first().click()
  await page.getByLabel('Choose papers').setInputFiles({
    name: 'mixed.pdf',
    mimeType: 'application/pdf',
    buffer: Buffer.from('%PDF-1.4'),
  })
  await page.getByRole('button', { name: 'Start analysis' }).click()
  const tab = (name: string) =>
    page.locator('.subjects').getByRole('button', { name, exact: true }).click()
  await tab('Unknown')
  await expect(page.locator('.metric strong')).toHaveText(['1', '1', '1'])
  await page.getByText('Analysis warnings', { exact: true }).click()
  await expect(page.locator('.result-warning-section').filter({ hasText: 'Only unknown' })).toBeVisible()
  await tab('Linguistics')
  await expect(page.locator('.warning')).toHaveCount(0)
  await expect(page.locator('.metric strong')).toHaveText(['2', '2', '2'])
  await expect(page.locator('.bar b')).toHaveText(['2', '1'])
  await expect(page.locator('.bar small')).toHaveText([
    '2/2 papers',
    '1/2 papers',
  ])
  await page.locator('.dist').first().click()
  await expect(page.locator('.question')).toHaveCount(2)
  await page.getByLabel('patterns').selectOption('L1')
  await expect(page.locator('.question')).toHaveCount(1)
  await tab('All Subjects')
  await page.getByLabel('patterns').selectOption('L1')
  await expect(page.getByLabel('topics')).toHaveValue('')
  await expect(page.locator('.question')).toHaveCount(2)
  await expect(page.locator('.formula')).toHaveCount(0)
  await tab('Linguistics')
  await page.getByText('Method', { exact: true }).click()
  await page.getByRole('button', { name: 'Explore demo' }).click()
  await tab('Biology')
  await page.getByText('Exit Demo').click()
  await expect(page.locator('.subjects [aria-pressed=true]')).toHaveText(
    'Linguistics',
  )
  await expect(page.locator('.metric strong')).toHaveText(['2', '2', '2'])
})

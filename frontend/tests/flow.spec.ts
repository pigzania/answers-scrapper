import { test, expect } from '@playwright/test'
import data from '../src/demo.json' with { type: 'json' }
const pdf = (name: string) => ({
  name,
  mimeType: 'application/pdf',
  buffer: Buffer.from('%PDF-1.4 ' + name),
})
test.beforeEach(async ({ page }) => {
  await page.goto('/')
  await page.locator('h1:visible').waitFor()
})
test.afterEach(async ({ page }) => {
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBeTruthy()
})
test('empty workspace loads no examples until explicit demo and exit restores zeros', async ({
  page,
}) => {
  const requests: string[] = []
  page.on('request', (r) => requests.push(r.url()))
  await page.reload()
  await expect(page.getByText('How it works')).toBeVisible()
  await expect(page.locator('.metric')).toHaveCount(0)
  for (const [tab, copy] of [
    ['Dashboard', 'No papers analysed yet'],
    ['Logic explorer', 'No patterns yet'],
    ['Question bank', 'No questions yet'],
  ]) {
    await page.getByRole('button', { name: tab }).click()
    await expect(page.getByText(copy)).toBeVisible()
    await expect(
      page.locator('.question,.method,.bar,.demo-banner'),
    ).toHaveCount(0)
    if (tab === 'Dashboard')
      await expect(page.locator('.metric strong')).toHaveText([
        '0',
        '0',
        '0',
        '0',
      ])
  }
  expect(requests.some((url) => url.includes('/demo-'))).toBe(false)
  await page.getByRole('button', { name: 'Explore demo' }).click()
  await expect(page.getByText('Demo mode · Synthetic examples')).toBeVisible()
  expect(requests.some((url) => url.includes('/demo-'))).toBe(true)
  await page.getByText('Question bank').click()
  await expect(page.locator('.question')).toHaveCount(data.questions.length)
  await page.getByRole('button', { name: 'Exit Demo' }).click()
  await expect(page.locator('.metric strong')).toHaveText(['0', '0', '0', '0'])
  await expect(page.locator('.demo-banner')).toHaveCount(0)
  await page.getByText('Question bank').click()
  await expect(page.getByText('No questions yet')).toBeVisible()
})
test('ranking, practice, maths and mastery', async ({ page }, info) => {
  await page.evaluate(() => document.fonts.ready)
  await page.screenshot({ path: 'test-results/' + info.project.name + '.png' })
  await page.getByRole('button', { name: 'Explore demo' }).click()
  await expect(page.locator('.metric strong')).toHaveCount(4)
  const values = await page.locator('.metric strong').allTextContents()
  expect(values.map(Number)).toEqual([
    data.papers.length,
    data.questions.length,
    data.logic_patterns.length,
    data.questions.reduce((n, q) => n + q.marks, 0),
  ])
  for (const m of [...data.logic_patterns]
    .sort((a, b) => b.frequency - a.frequency)
    .slice(0, 6)) {
    const qs = data.questions.filter((q) => q.logic_ids.includes(m.id))
    const bar = page.locator('.bar').filter({ hasText: m.name })
    await expect(bar.locator('b')).toHaveText(String(qs.length))
    await expect(bar.locator('small')).toHaveText(
      new Set(qs.map((q) => q.paper_id)).size +
        '/' +
        data.papers.length +
        ' papers',
    )
  }
  await page.getByLabel('Distribution').selectOption('Topic')
  await expect(
    page.locator('.dist').filter({ hasText: 'Integration' }),
  ).toHaveText('Integration3')
  await page.getByText('Find area between curves').click()
  await expect(page.locator('.detail li')).toHaveCount(3)
  await page.getByText('Mark as mastered').click()
  await expect(page.getByText('Mastered ✓')).toBeVisible()
  await page.getByText('Practise related questions').click()
  await expect(page.locator('.question')).toHaveCount(2)
  const q = page.locator('.question').first()
  await q.locator('textarea').fill('4/3')
  await q.getByText('Show reasoning hints').click()
  await expect(q.locator('li')).toHaveCount(3)
  await q.getByText('Reveal answer').click()
  await expect(q.locator('.katex-display')).toBeVisible()
  await q.getByText('Mark complete').click()
  await expect(page.getByText(/1 completed this session/)).toBeVisible()
})
test('combined filters, reset, rubric, missing answer and sort', async ({
  page,
}) => {
  await page.getByRole('button', { name: 'Explore demo' }).click()
  await expect(page.locator('.demo-banner')).toBeVisible()
  await page.getByText('Logic explorer').click()
  await page.getByRole('button', { name: 'Economics', exact: true }).click()
  await page.getByLabel('Sort methods').selectOption('Name')
  await expect(page.locator('.method h3')).toHaveText([
    'Build CPI from a weighted basket',
    'Calculate inflation using CPI',
    'Calculate the simple Keynesian multiplier',
    'Convert nominal GDP to real GDP',
    'Trace interest rates through aggregate demand',
    'Calculate price elasticity of demand',
    'Predict fare revenue using demand elasticity',
  ])
  await page.getByLabel('Search').fill('zzzz')
  await expect(page.getByText(/No patterns found/)).toBeVisible()
  await page.getByText('Question bank').click()
  await expect(page.locator('.subjects [aria-pressed=true]')).toHaveText(
    'Economics',
  )
  await page.getByLabel('topics').selectOption('Microeconomics')
  await page
    .getByLabel('papers', { exact: true })
    .selectOption('Economics 2024.pdf')
  await page.getByLabel('Search').fill('FARES')
  await expect(page.locator('.question')).toHaveCount(1)
  await page.getByText('Reveal marking rubric').click()
  await expect(page.getByText(/Credit an explanation/)).toBeVisible()
  await page.getByLabel('Search').fill('zzzz')
  await expect(page.getByText(/No questions found/)).toBeVisible()
  await page.getByRole('button', { name: 'Reset' }).click()
  await expect(page.getByText('Answer missing')).toBeVisible()
})
test('invalid, duplicate, drag drop and removal', async ({ page }) => {
  await page.getByRole('button', { name: 'Upload papers' }).first().click()
  const input = page.getByLabel('Choose papers')
  await input.setInputFiles({
    ...pdf('bad.pdf'),
    buffer: Buffer.from('invalid'),
  })
  await expect(page.getByRole('alert')).toContainText('header')
  const dt = await page.evaluateHandle(() => {
    const d = new DataTransfer()
    d.items.add(new File(['%PDF-1.4'], 'drop.pdf'))
    return d
  })
  await page.locator('.drop').dispatchEvent('drop', { dataTransfer: dt })
  await expect(page.getByLabel('Scheme for drop.pdf')).toBeFocused()
  await page.locator('.drop').dispatchEvent('drop', { dataTransfer: dt })
  await expect(page.getByRole('alert')).toContainText('already')
  await page.getByLabel('Remove drop.pdf').click()
  await expect(
    page.getByRole('button', { name: 'Start analysis' }),
  ).toBeDisabled()
})
test('larger batches immediately prompt for each sheet and submit explicit pairs', async ({ page }) => {
  await page.getByRole('button', { name: 'Upload papers' }).first().click()
  const papers = Array.from({length: 12}, (_, i) => `paper-${i}.pdf`)
  const picker = page.getByLabel('Choose papers')
  await picker.setInputFiles(papers.slice(0, 1).map(pdf))
  await expect(page.getByLabel('Scheme for paper-0.pdf')).toBeFocused()
  await page.getByLabel('Scheme for paper-0.pdf').setInputFiles(pdf('key-0.pdf'))
  await expect(picker).toBeFocused()

  await picker.setInputFiles(papers.slice(1).map(pdf))
  await expect(page.getByLabel('Scheme for paper-1.pdf')).toBeFocused()
  await expect(page.locator('.upload-pair')).toHaveCount(12)
  await picker.setInputFiles(pdf('extra.pdf'))
  await expect(page.getByRole('alert')).toContainText('up to 12')
  for (let i = 11; i > 0; i--) {
    await page.getByLabel('Scheme for ' + papers[i], { exact: true }).setInputFiles(pdf(`key-${i}.pdf`))
  }
  await expect(page.getByText('12 of 12 papers added · 12 with an answer sheet')).toBeVisible()
  await page.route('**/api/v1/analyses', async (route) => {
    const request = route.request()
    const form = await new Response(new Uint8Array(request.postDataBuffer()!), {
      headers: { 'Content-Type': request.headers()['content-type'] },
    }).formData()
    const manifest = JSON.parse(String(form.get('manifest')))
    expect(manifest.papers).toHaveLength(12)
    for (const [i, pair] of manifest.papers.entries()) {
      expect((form.get(pair.paper_field) as File).name).toBe(papers[i])
      expect((form.get(pair.answer_scheme_field) as File).name).toBe(`key-${i}.pdf`)
    }
    await route.fulfill({ status: 503, json: { error: { message: 'Upload inspected' } } })
  })
  await page.getByRole('button', { name: 'Start analysis' }).click()
  await expect(page.getByRole('alert')).toHaveText('Upload inspected')
})

test('combined uploads send one file and a mismatched sheet is flagged in results', async ({ page }) => {
  await page.getByRole('button', { name: 'Upload papers' }).first().click()
  await page.getByLabel('Choose papers').setInputFiles([pdf('combined.pdf'), pdf('paper.pdf')])
  const combined = page.getByRole('checkbox', { name: 'Answers are in the same PDF as combined.pdf' })
  await combined.check()
  await expect(page.getByLabel('Scheme for combined.pdf')).toHaveCount(0)
  await combined.uncheck()
  await expect(page.getByLabel('Scheme for combined.pdf')).toBeAttached()
  await combined.check()
  await page.getByLabel('Scheme for paper.pdf').setInputFiles(pdf('wrong-key.pdf'))
  await expect(page.getByText('2 of 12 papers added · 2 with an answer sheet')).toBeVisible()

  await page.route('**/api/v1/analyses', async (route) => {
    const request = route.request()
    const form = await new Response(new Uint8Array(request.postDataBuffer()!), {
      headers: { 'Content-Type': request.headers()['content-type'] },
    }).formData()
    expect(JSON.parse(String(form.get('manifest'))).papers).toEqual([
      { id: 'P1', paper_field: 'paper_0', answer_scheme_field: null, answers_in_paper: true },
      { id: 'P2', paper_field: 'paper_1', answer_scheme_field: 'scheme_1' },
    ])
    expect(Array.from(form.keys())).toEqual(['paper_0', 'paper_1', 'scheme_1', 'manifest'])
    await route.fulfill({ status: 202, json: { analysis_id: 'combined', access_token: 'test-token' } })
  })
  await page.route('**/analyses/combined', (route) => route.fulfill({
    json: {
      status: 'completed',
      result: {
        schema_version: '1.0',
        papers: [
          { ...data.papers[0], id: 'P1', filename: 'combined.pdf', answers_in_paper: true,
            answer_scheme_filename: 'combined.pdf', answer_scheme_status: 'matched' },
          { ...data.papers[0], id: 'P2', filename: 'paper.pdf',
            answer_scheme_filename: 'wrong-key.pdf', answer_scheme_status: 'mismatched' },
        ],
        questions: [
          { ...data.questions[0], id: 'Q1', paper_id: 'P1', answer_status: 'matched', answer_source_page: 2 },
          { ...data.questions[1], id: 'Q2', paper_id: 'P2', answer_status: 'mismatched', answer: null },
        ],
        logic_patterns: [],
        warnings: [{
          code: 'mismatched_scheme', paper_id: 'P2',
          message: 'This answer sheet does not match the question paper. Its answers were withheld.',
        }],
      },
    },
  }))
  await page.getByRole('button', { name: 'Start analysis' }).click()
  const warning = page.getByRole('alert')
  await expect(warning).toContainText('paper.pdf / wrong-key.pdf')
  await expect(warning).toContainText('answers were withheld')
  await page.getByRole('button', { name: 'Question bank' }).click()
  await expect(page.getByText('Answer withheld because the answer sheet does not match this question.')).toBeVisible()
  await page.getByText('Reveal answer', { exact: true }).click()
  await expect(page.getByText(/Same PDF.*p\. 2/)).toBeVisible()
  await warning.getByRole('button', { name: 'Upload corrected files' }).click()
  await expect(page.getByRole('heading', { name: 'Upload papers' })).toBeVisible()
})

test('pair, retry after rejection and poll partial result', async ({
  page,
}) => {
  await page.getByRole('button', { name: 'Upload papers' }).first().click()
  await page
    .getByLabel('Choose papers')
    .setInputFiles([pdf('a.pdf'), pdf('b.pdf')])
  for (const n of ['a', 'b'])
    await page
      .getByLabel('Scheme for ' + n + '.pdf')
      .setInputFiles(pdf(n + '-key.pdf'))
  let calls = 0
  await page.route('**/api/v1/analyses', async (r) => {
    const body = r.request().postDataBuffer()!.toString()
    expect(body).toContain('"answer_scheme_field":"scheme_1"')
    expect(body).toContain('filename="b-key.pdf"')
    if (!calls++)
      await r.fulfill({
        status: 422,
        json: { error: { message: 'Encrypted file' } },
      })
    else
      await r.fulfill({
        status: 202,
        json: { analysis_id: 'test', access_token: 'test-token' },
      })
  })
  await page.route('**/analyses/test', async (r) => {
    expect(r.request().headers().authorization).toBe('Bearer test-token')
    await r.fulfill({
      json:
        calls++ === 2
          ? { status: 'processing', stage: 'matching' }
          : {
              status: 'completed',
              result: {
                ...data,
                template_groups: undefined,
                papers: [
                  { ...data.papers[0], filename: 'student.pdf' },
                  { ...data.papers[1], status: 'failed' },
                ],
                warnings: [{ message: 'Unreadable page' }],
              },
            },
    })
  })
  await page.getByRole('button', { name: 'Start analysis' }).click()
  await expect(page.getByRole('alert')).toContainText('Encrypted')
  await page.getByRole('button', { name: 'Start analysis' }).click()
  await expect(page.getByRole('status')).toContainText('matching')
  await expect(page.getByText('Unreadable page')).toBeVisible()
  await expect(page.locator('.warning')).toContainText('1 of 2')
  await expect(page.locator('.metric strong').first()).toHaveText('1')
  await page.getByText('Question bank').click()
  await page.getByText('Mark complete').first().click()
  await expect(page.getByText(/1 completed this session/)).toBeVisible()
  await page.getByText('Method', { exact: true }).click()
  await page.getByRole('button', { name: 'Explore demo' }).click()
  await expect(page.locator('.demo-banner')).toBeVisible()
  await page.getByText('Question bank').click()
  await expect(page.getByText(/student\.pdf/)).toHaveCount(0)
  await expect(page.getByText(/0 completed this session/)).toBeVisible()
  await page.getByText('Exit Demo').click()
  await expect(page.locator('.metric strong').first()).toHaveText('1')
  await page.getByText('Question bank').click()
  await expect(page.locator('.question').first()).toContainText('student.pdf')
  await expect(page.getByText(/1 completed this session/)).toBeVisible()
})

test('template links isolate variants and preserve the topic question totals', async ({ page }) => {
  const paperIds = new Set(['P0', 'P3'])
  await page.route('**/api/v1/analyses', (route) => route.fulfill({
    status: 202,
    json: { analysis_id: 'templates', access_token: 'test-token' },
  }))
  await page.route('**/analyses/templates', (route) => route.fulfill({
    json: {
      status: 'completed',
      result: {
        ...data,
        papers: data.papers.filter((paper) => paperIds.has(paper.id)),
        questions: data.questions.filter((question) => paperIds.has(question.paper_id)),
        warnings: [],
      },
    },
  }))
  await page.getByRole('button', { name: 'Upload papers' }).first().click()
  await page.getByLabel('Choose papers').setInputFiles([pdf('first.pdf'), pdf('second.pdf')])
  await page.getByRole('button', { name: 'Start analysis' }).click()
  await expect(page.getByRole('heading', { name: 'Dashboard' })).toBeVisible()
  await page.getByRole('button', { name: 'Logic explorer', exact: true }).click()
  const integration = page.locator('details.topic').filter({
    has: page.locator('summary strong').getByText('Integration', { exact: true }),
  })
  await expect(integration.locator('summary')).toContainText('3 questions')
  await expect(integration.getByRole('heading', { name: 'Same solving method' })).toBeVisible()
  await expect(integration.getByRole('heading', { name: 'Same template' })).toBeVisible()
  const template = integration.getByRole('button', { name: /Find the area enclosed by/ })
  await expect(template).toContainText('2 questions')
  await expect(template).toContainText('2/2 papers')
  await template.click()
  await expect(page.locator('.question')).toHaveCount(2)
  await expect(page.locator('.question').first()).toContainText('Find the area enclosed')
  await expect(page.locator('.question').last()).toContainText('Find the area enclosed')
  await page.locator('.crumbs').getByRole('button', { name: 'Integration' }).click()
  await expect(page.locator('.question')).toHaveCount(3)
})

test('failed job keeps selection and never invents results', async ({
  page,
}) => {
  await page.getByRole('button', { name: 'Upload papers' }).first().click()
  await page.getByLabel('Choose papers').setInputFiles(pdf('failed.pdf'))
  await page.route('**/api/v1/analyses', (r) =>
    r.fulfill({
      status: 202,
      json: { analysis_id: 'failure', access_token: 'token' },
    }),
  )
  await page.route('**/analyses/failure', (r) =>
    r.fulfill({
      json: { status: 'failed', error: { message: 'No readable pages' } },
    }),
  )
  await page.getByRole('button', { name: 'Start analysis' }).click()
  await expect(page.getByRole('alert')).toContainText('No readable pages')
  await expect(page.getByLabel('Scheme for failed.pdf')).toBeVisible()
  await expect(page.locator('.metric')).toHaveCount(0)
})

import { test, expect } from '@playwright/test'
import data from '../src/demo.json' with { type: 'json' }
test('Economics method and topic orders, subtopic and CPI formula', async ({
  page,
}, info) => {
  await page.goto('/')
  const click = (name: string) =>
    page.getByRole('button', { name, exact: true }).click()
  const shot = async (name: string) => {
    await page.evaluate(() => document.fonts.ready)
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBeTruthy()
    await page.screenshot({
      path: 'test-results/' + info.project.name + '-econ-' + name + '.png',
      fullPage: true,
    })
  }
  await click('Explore demo')
  await click('Economics')
  await expect(page.locator('.metric strong').first()).toHaveText('3')
  await shot('dashboard')
  await click('Logic explorer')
  const macro = page.locator('.topic').filter({ hasText: 'Macroeconomics' })
  const methods = macro.locator('.method h3')
  const orders = page.getByLabel('Sort methods')
  const topics = page.getByLabel('Sort topics')
  const verify = async (ids: number[]) =>
    expect(methods).toHaveText(ids.map((i) => data.logic_patterns[i].name))
  await verify([1, 4, 5, 6, 7])
  await shot('explorer')
  await topics.selectOption('Low')
  await expect(page.locator('.topic summary strong')).toHaveText([
    'Microeconomics',
    'Macroeconomics',
  ])
  await verify([1, 4, 5, 6, 7])
  await topics.selectOption('Frequency')
  await expect(page.locator('.topic summary strong')).toHaveText([
    'Macroeconomics',
    'Microeconomics',
  ])
  await orders.selectOption('Low')
  await verify([7, 5, 6, 4, 1])
  await orders.selectOption('Coverage')
  await verify([4, 1, 5, 6, 7])
  await orders.selectOption('Name')
  await verify([5, 1, 7, 4, 6])
  await orders.selectOption('Reverse')
  await verify([6, 4, 7, 1, 5])
  await page
    .getByLabel('topics', { exact: true })
    .selectOption('Macroeconomics')
  await page.getByLabel('Search').fill('CPI')
  await orders.selectOption('Frequency')
  await verify([1, 5])
  await orders.selectOption('Low')
  await verify([5, 1])
  await expect(page.getByLabel('Search')).toHaveValue('CPI')
  await expect(page.getByLabel('topics', { exact: true })).toHaveValue(
    'Macroeconomics',
  )
  await expect(page.locator('.subjects [aria-pressed=true]')).toHaveText(
    'Economics',
  )
  await macro.getByText('Calculate inflation using CPI').click()
  await expect(page.locator('.crumbs')).toContainText(
    'EconomicsMacroeconomicsInflationCalculate inflation using CPI',
  )
  await expect(page.locator('.formula .katex')).toBeVisible()
  await expect(page.locator('.detail')).toContainText(
    '4 questions · 2 of 3 papers',
  )
  await expect(page.locator('.question')).toHaveCount(4)
  await expect(page.getByLabel('subtopics')).toHaveValue('Inflation')
  await click('Inflation')
  await expect(page.locator('.question')).toHaveCount(6)
  await page.getByLabel('subtopics').selectOption('National income')
  await expect(page.locator('.question')).toHaveCount(3)
  await expect(page.getByLabel('patterns').locator('option')).toHaveCount(2)
})
test('demo grouping and counts match unique question and paper links', () => {
  for (const m of data.logic_patterns) {
    const linked = data.questions.filter((q) => q.logic_ids.includes(m.id))
    expect(linked.map((q) => q.id)).toEqual(m.question_ids)
    expect(new Set(linked.map((q) => q.question)).size).toEqual(m.frequency)
    expect(new Set(linked.map((q) => q.paper_id)).size).toEqual(
      m.distinct_paper_count,
    )
    expect(new Set(linked.map((q) => q.subject)).size).toEqual(1)
  }
})

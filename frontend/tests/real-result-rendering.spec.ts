import {expect,test} from '@playwright/test'
import data from '../src/demo.json' with {type:'json'}

test('mixed LaTeX, currency, filters and extraction-only state from API data',async({page},info)=>{
 const paper={...data.papers[0],school:'Long School Name — Semester Two Assessment Centre',filename:'Preliminary Mathematics Paper 2 — End of Term.pdf'}
 const q={...data.questions[0],paper_id:paper.id,subject:null,topic:null,logic_ids:[],classification_status:'unclassified',
  stem:String.raw`Materials cost $5 and $10. Given $x^2_1 \leq \alpha$.`,
  question:String.raw`Find $$\begin{aligned}y &= \frac{1}{2}x \\ f'(x) &= \int_0^1 t\,dt\end{aligned}$$ and \(\vec v\). Leave $\badmacro$ visible.`,
  answer:String.raw`The result is \[\begin{pmatrix}1 & 2 \\ 3 & 4\end{pmatrix}\].`}
 await page.route('**/api/v1/analyses',route=>route.fulfill({status:202,json:{analysis_id:'partial',access_token:'test'}}))
 await page.route('**/api/v1/analyses/partial',route=>route.fulfill({json:{status:'completed',result:{
  ...data, papers:[paper],questions:[q],logic_patterns:[],warnings:[{code:'classification_unavailable',message:'Classification could not finish.'}]
 }}}))
 await page.goto('/')
 await page.getByRole('button',{name:'Upload papers'}).first().click()
 await page.getByLabel('Choose papers').setInputFiles({name:'paper.pdf',mimeType:'application/pdf',buffer:Buffer.from('%PDF-1.7')})
 await page.getByRole('button',{name:'Start analysis'}).click()
 await page.getByText('Analysis warnings', { exact: true }).click()
 await expect(page.getByText('Partial analysis')).toBeVisible()
 await page.getByRole('button',{name:'Open extracted questions'}).click()
 await expect(page.getByText(/Materials cost \$5 and \$10/)).toBeVisible()
 await expect(page.getByText(/badmacro/)).toBeVisible()
 await page.getByText('Reveal answer').click()
 await expect(page.locator('.question .katex')).toHaveCount(4)
 await expect(page.locator('.question .katex-display')).toHaveCount(2)
 const paperFilter=page.getByLabel('papers',{exact:true})
 await expect(paperFilter.locator('option').last()).toHaveCSS('font-size','16px')
 await paperFilter.focus()
 await paperFilter.press('Space')
 await expect(page.locator('select:open')).toHaveCount(1)
 expect(await paperFilter.evaluate((el) => getComputedStyle(el, '::picker(select)').appearance)).toBe('base-select')
 const option=paperFilter.locator('option').last()
 expect((await option.boundingBox())?.height).toBeGreaterThanOrEqual(44)
 await page.screenshot({path:'test-results/'+info.project.name+'-dropdown-open.png'})
 await paperFilter.press('Escape')
 await expect(page.locator('select:open')).toHaveCount(0)
 await paperFilter.click()
 await option.click()
 await expect(paperFilter).toHaveValue(paper.filename)
 await expect(page.locator('.question')).toHaveCount(1)
 expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy()
 await page.screenshot({path:'test-results/'+info.project.name+'-real-result.png',fullPage:true})
})

/**
 * End-to-end verification against the *running* app (backend :8000, frontend :5173), with Anthropic disabled.
 *
 *   node e2e/full-flow.cjs
 *
 * Needs Playwright (`npm i -D playwright` or a global install) and a seeded database (`python manage.py seed_demo`)
 * because it signs in as the demo admin to author one quiz. Writes screenshots to e2e/screenshots/.
 */
const { chromium, request } = require('playwright')
const path = require('path')
const fs = require('fs')

const WEB = process.env.WEB_URL || 'http://127.0.0.1:5173'
const API = process.env.API_URL || 'http://127.0.0.1:8000/api'
const OUT = path.join(__dirname, 'screenshots')
const ADMIN = { email: 'admin@example.com', password: 'DemoAdmin#2026' }
const PW = 'E2e-Student#2026'
fs.mkdirSync(OUT, { recursive: true })

let failures = 0
const check = (name, ok, detail = '') => { if (!ok) failures += 1; console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? '  -> ' + detail : ''}`) }
const iso = (n) => { const d = new Date(); d.setDate(d.getDate() + n); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}` }
const token = (p) => p.evaluate(() => JSON.parse(localStorage.getItem('asp.auth') || 'null')?.access)
const apiGet = (p, url) => p.evaluate(async (u) => { const t = JSON.parse(localStorage.getItem('asp.auth')).access; const r = await fetch(u, { headers: { Authorization: 'Bearer ' + t } }); return { status: r.status, body: await r.json().catch(() => null) } }, url)
const timetable = async (p) => {
  const { body } = await apiGet(p, '/api/sessions/?status=planned&page_size=200')
  return body.results.map((s) => `${s.date}|${s.topic_name}|${s.kind}|${s.minutes}`).sort()
}
async function signIn(browser, email, password, viewport) {
  const ctx = await browser.newContext({ viewport, hasTouch: viewport.width < 600, isMobile: viewport.width < 600 })
  const p = await ctx.newPage()
  await p.goto(WEB + '/login'); await p.fill('#email', email); await p.fill('#password', password); await p.click('button[type=submit]'); await p.waitForSelector('main h1')
  return p
}

;(async () => {
  const browser = await chromium.launch()
  const errors = []
  const stamp = Date.now()
  const email = `e2e_${stamp}@example.com`

  // --- admin authors one bank quiz through the API (answer index 0 is always correct) ------------------------------
  const api = await request.newContext()
  const adm = await (await api.post(`${API}/auth/login/`, { data: ADMIN })).json()
  const AH = { Authorization: `Bearer ${adm.access}` }
  const quiz = await (await api.post(`${API}/admin/quizzes/`, { headers: AH, data: { title: `E2E Algebra ${stamp}`, topic_key: 'Linear Algebra' } })).json()
  for (let i = 1; i <= 5; i++) await api.post(`${API}/admin/questions/`, { headers: AH, data: { quiz: quiz.id, text: `E2E question ${i}?`, choices: ['right', 'wrong 1', 'wrong 2', 'wrong 3'], correct_index: 0, explanation: 'The first option is right.' } })

  // --- 1. register, sign out, sign in -----------------------------------------------------------------------------
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } })
  const p = await ctx.newPage()
  p.on('pageerror', (e) => errors.push(e.message))
  await p.goto(WEB + '/register'); await p.fill('#first_name', 'E2E'); await p.fill('#email', email); await p.fill('#password', PW); await p.click('button[type=submit]')
  await p.waitForURL('**/setup')
  await p.click('aside >> text=Sign out'); await p.waitForURL('**/login')
  check('logout clears client auth state', (await p.evaluate(() => localStorage.getItem('asp.auth'))) === null)
  await p.fill('#email', email); await p.fill('#password', PW); await p.click('button[type=submit]'); await p.waitForSelector('nav')
  check('sign in works', true)

  // --- 2. syllabus, exam dates, availability ----------------------------------------------------------------------
  await p.goto(WEB + '/setup'); await p.waitForSelector('text=No subjects yet')
  const addSubject = async (name) => { await p.click('text=+ New subject'); await p.fill('#sname', name); await p.click('button:has-text("Save subject")'); await p.waitForSelector(`h3:has-text("${name}")`) }
  const addTopic = async (card, name, diff, mins) => {
    await p.locator(`section:has(h3:has-text("${card}"))`).locator('button:has-text("+ Add topic")').click()
    await p.fill('#tname', name); await p.selectOption('#tdiff', String(diff)); await p.fill('#tmin', String(mins)); await p.click('button:has-text("Save topic")'); await p.waitForSelector(`td:has-text("${name}")`)
  }
  const setExam = async (card, days) => { const s = p.locator(`section:has(h3:has-text("${card}"))`); await s.locator('input[type=date]').fill(iso(days)); await s.locator('button:has-text("Set exam date")').click(); await s.locator('text=/^In \\d+ days$/').waitFor() }
  await addSubject('Mathematics'); await addTopic('Mathematics', 'Linear Algebra', 4, 150); await addTopic('Mathematics', 'Probability', 3, 120); await setExam('Mathematics', 12)
  await addSubject('Physics'); await addTopic('Physics', 'Optics', 3, 90); await setExam('Physics', 18)
  await p.click('role=tab[name="Weekly availability"]')
  for (let i = 0; i < 7; i++) await p.fill(`#av-${i}`, '2')
  await p.click('text=Save availability'); await p.waitForSelector('text=Weekly availability saved.')
  await p.click('role=tab[name="Subjects & topics"]'); await p.waitForSelector('text=4 of 4 done')
  check('setup flow: subjects, topics, exam dates, availability', true)

  // --- 3. generate plan ------------------------------------------------------------------------------------------
  await p.goto(WEB + '/planner'); await p.click('button:has-text("Generate my plan")'); await p.waitForSelector('text=Today’s tasks'); await p.waitForSelector('text=Everything fits')
  const planV1 = await timetable(p)
  check('plan generated and fits capacity', planV1.length > 0, `${planV1.length} planned sessions`)
  await p.click('button:has-text("Regenerate plan")'); await p.waitForSelector('text=already up to date')
  check('repeat generation is a no-op', JSON.stringify(await timetable(p)) === JSON.stringify(planV1))

  // --- 4. complete one task, skip another ------------------------------------------------------------------------
  const rows = p.locator('main li:has(button:has-text("Complete"))')
  const nRows = await rows.count()
  check('today has at least 2 tasks', nRows >= 2, `${nRows} tasks`)
  const doneName = (await rows.nth(0).locator('p').first().textContent()).trim()
  await rows.nth(0).locator('button:has-text("Complete")').click(); await p.waitForSelector(`li:has-text("${doneName}"):has-text("Done")`)
  check('complete a task', true, doneName)
  const beforeSkip = await timetable(p)
  const skipName = (await rows.nth(0).locator('p').first().textContent()).trim()
  await rows.nth(0).locator('button:has-text("Skip")').click(); await p.waitForSelector('text=carried forward')
  const afterSkip = await timetable(p)
  check('skip a task carries work forward and re-plans', JSON.stringify(beforeSkip) !== JSON.stringify(afterSkip), skipName)

  // --- 5. quiz below 60% -> timetable adapts ----------------------------------------------------------------------
  const tableBeforeQuiz = await timetable(p)
  const algebraBefore = tableBeforeQuiz.filter((s) => s.includes('|Linear Algebra|study|')).reduce((a, s) => a + Number(s.split('|')[3]), 0)
  await p.goto(WEB + '/quizzes'); await p.click('[aria-label="Take quiz on Linear Algebra"]'); await p.waitForSelector('text=E2E question 1?')
  check('answer key is not exposed in the quiz page', !(await p.content()).includes('correct_index'))
  const nQ = await p.locator('fieldset').count(); const kRight = 2 // two correct answers (option 1 is correct in the seeded E2E bank), the rest wrong
  const expectedScore = Number(((kRight / nQ) * 100).toFixed(2)); const expectedText = `${Math.round(expectedScore)}%`
  for (let i = 0; i < nQ; i++) await p.locator('fieldset').nth(i).locator('label').nth(i < kRight ? 0 : 1).click()
  await p.click('button:has-text("Submit answers")'); await p.waitForSelector('text=Your plan has been adapted')
  const scoreTxt = (await p.textContent('main p.text-5xl')).trim(); check(`quiz scored ${expectedText} (${kRight}/${nQ}) and flagged as low`, scoreTxt === expectedText && expectedScore < 60, scoreTxt)
  const tableAfterQuiz = await timetable(p)
  const algebraAfter = tableAfterQuiz.filter((s) => s.includes('|Linear Algebra|study|')).reduce((a, s) => a + Number(s.split('|')[3]), 0)
  check('remaining timetable adapted after low score', JSON.stringify(tableBeforeQuiz) !== JSON.stringify(tableAfterQuiz) && algebraAfter > algebraBefore, `Linear Algebra planned ${algebraBefore} -> ${algebraAfter} min`)
  await p.screenshot({ path: path.join(OUT, 'final-quiz-result.png'), fullPage: true })

  // --- 6. dashboard reflects activity ----------------------------------------------------------------------------
  await p.goto(WEB + '/'); await p.waitForSelector('text=Syllabus completed'); await p.waitForTimeout(1300)
  const dash = (await apiGet(p, '/api/dashboard/')).body
  check('dashboard: completion > 0, streak 1, one low quiz score, mastery recorded',
    dash.completion_percent > 0 && dash.streak_days === 1 && dash.quiz_trend.length === 1 && Math.abs(dash.quiz_trend[0].score - expectedScore) < 0.01 && dash.mastery.some((m) => m.mastery != null),
    JSON.stringify({c: dash.completion_percent, s: dash.streak_days, q: dash.quiz_trend, m: dash.mastery}))
  check('dashboard UI shows the streak and quiz average', (await p.locator('main').innerText()).includes('1 day') && (await p.locator('main').innerText()).includes(expectedText))
  await p.screenshot({ path: path.join(OUT, 'final-dashboard-desktop.png'), fullPage: true })

  // --- 7. access control -----------------------------------------------------------------------------------------
  check('student: Admin link hidden', (await p.locator('nav >> text=Admin').count()) === 0)
  await p.goto(WEB + '/admin'); await p.waitForURL((u) => new URL(u).pathname === '/')
  check('student: /admin route redirects to dashboard', true)
  check('student: admin API returns 403', (await apiGet(p, '/api/admin/users/')).status === 403)
  const mine = (await apiGet(p, '/api/subjects/')).body.results[0]
  const other = await signIn(browser, 'demo.student@example.com', 'DemoStudent#2026', { width: 1280, height: 900 })
  check('other student: cannot read my subject (404)', (await apiGet(other, `/api/subjects/${mine.id}/`)).status === 404)
  const attempt = (await apiGet(p, '/api/attempts/')).body.results[0]
  check('other student: cannot read my quiz attempt (404)', (await apiGet(other, `/api/attempts/${attempt.id}/`)).status === 404)
  const sess = (await apiGet(p, '/api/sessions/?page_size=1')).body.results[0]
  const hijack = await other.evaluate(async (id) => { const t = JSON.parse(localStorage.getItem('asp.auth')).access; return (await fetch(`/api/sessions/${id}/skip/`, { method: 'POST', headers: { Authorization: 'Bearer ' + t } })).status }, sess.id)
  check('other student: cannot skip my session (404)', hijack === 404)

  // --- 8. admin can manage data ----------------------------------------------------------------------------------
  const admin = await signIn(browser, ADMIN.email, ADMIN.password, { width: 1280, height: 900 })
  admin.on('pageerror', (e) => errors.push(e.message))
  await admin.click('nav >> text=Admin'); await admin.waitForSelector(`td:has-text("${email}")`)
  check('admin: sees users list in React admin', true)
  await admin.screenshot({ path: path.join(OUT, 'final-admin-users.png') })
  const roleSel = admin.locator(`tr:has-text("${email}") select`)
  await roleSel.selectOption('admin'); await admin.waitForSelector('text=Updated ' + email)
  check('admin: can change a role (and API enforces it)', (await roleSel.inputValue()) === 'admin')
  await roleSel.selectOption('student'); await admin.waitForSelector('text=Updated ' + email)
  await admin.click('role=tab[name="Quizzes & questions"]'); await admin.click(`text=E2E Algebra ${stamp}`); await admin.waitForSelector('text=E2E question 1?')
  await admin.click('text=+ Add question'); await admin.fill('#qq', 'Admin-added question?'); await admin.fill('[aria-label="Choice 1"]', 'yes'); await admin.fill('[aria-label="Choice 2"]', 'no'); await admin.click('button:has-text("Save question")')
  await admin.waitForSelector('text=Admin-added question?')
  check('admin: can add a quiz question', true)

  // --- 9. responsive layout, touch scrolling, reduced motion, keyboard --------------------------------------------
  const pages = ['/', '/setup', '/planner', '/quizzes', '/profile']
  for (const [label, width, height] of [['desktop', 1280, 900], ['tablet', 768, 1024], ['mobile', 390, 844]]) {
    const q = await signIn(browser, email, PW, { width, height })
    for (const route of pages) {
      await q.goto(WEB + route); await q.waitForSelector('main h1'); await q.waitForTimeout(900)
      const overflow = await q.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1)
      check(`${label} (${width}px) ${route}: no horizontal overflow`, !overflow)
    }
    await q.goto(WEB + '/planner'); await q.waitForTimeout(900); await q.screenshot({ path: path.join(OUT, `final-planner-${label}.png`), fullPage: true })
    if (label === 'mobile') {
      await q.goto(WEB + '/'); await q.waitForSelector('text=Syllabus completed'); await q.waitForTimeout(1200)
      // Headless Chromium ignores CDP touch-scroll gestures even on a plain page, so instead prove the app
      // never cancels touch scrolling (Lenis must not preventDefault touchmove) and that the page scrolls.
      const touch = await q.evaluate(() => {
        const ev = new TouchEvent('touchmove', { cancelable: true, bubbles: true })
        document.body.dispatchEvent(ev)
        return { prevented: ev.defaultPrevented, touchAction: getComputedStyle(document.body).touchAction, tall: document.documentElement.scrollHeight > innerHeight }
      })
      check('mobile: touch scrolling is not cancelled by smooth-scroll', !touch.prevented && touch.touchAction !== 'none' && touch.tall, JSON.stringify(touch))
      await q.mouse.wheel(0, 400); await q.waitForTimeout(900)
      check('mobile: dashboard scrolls', (await q.evaluate(() => window.scrollY)) > 100)
      await q.screenshot({ path: path.join(OUT, 'final-dashboard-mobile.png') })
      await q.click('[aria-label="Open menu"]'); await q.waitForSelector('[role=dialog] nav'); await q.keyboard.press('Escape'); await q.waitForSelector('[role=dialog] nav', { state: 'detached' })
      check('mobile: menu opens and closes with Escape', true)
    }
  }
  // Lenis on for normal motion, off for prefers-reduced-motion
  check('smooth scrolling (Lenis) active by default', await p.evaluate(() => document.documentElement.classList.contains('lenis')))
  const reduced = await browser.newContext({ viewport: { width: 1280, height: 900 }, reducedMotion: 'reduce' })
  const rp = await reduced.newPage(); await rp.goto(WEB + '/login'); await rp.fill('#email', email); await rp.fill('#password', PW); await rp.click('button[type=submit]'); await rp.waitForSelector('main h1'); await rp.waitForTimeout(500)
  check('prefers-reduced-motion disables Lenis', !(await rp.evaluate(() => document.documentElement.classList.contains('lenis'))))
  // keyboard: first Tab reaches the skip link, then the sidebar links
  await p.goto(WEB + '/'); await p.waitForSelector('nav'); await p.keyboard.press('Tab')
  check('keyboard: skip link receives focus first', (await p.evaluate(() => document.activeElement?.textContent?.trim())) === 'Skip to content')
  await p.keyboard.press('Tab'); check('keyboard: sidebar links are focusable', await p.evaluate(() => !!document.activeElement?.closest('nav')))
  // nested scroll area keeps native scrolling (marked data-lenis-prevent)
  await p.goto(WEB + '/planner'); await p.waitForSelector('main h1')
  check('nested scroll areas opt out of Lenis (data-lenis-prevent)', (await p.locator('[data-lenis-prevent]').count()) >= 1)

  check('no uncaught page errors during the run', errors.length === 0, errors.join(' | '))
  await browser.close()
  console.log(failures ? `\n${failures} CHECK(S) FAILED` : '\nALL CHECKS PASSED')
  process.exit(failures ? 1 : 0)
})().catch((e) => { console.error('SCRIPT ERROR', e); process.exit(2) })

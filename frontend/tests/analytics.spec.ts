import { expect, test } from '@playwright/test'
import { fixturePdf } from './fixtures/pdf'
import { registerStudent } from './fixtures/student'

test('derive dashboard metrics, charts, and the weak-topic recommendation from saved practice', async ({ page, request, context }) => {
  test.skip(process.env.TUTOR_TEST_AI !== '1', 'Requires the isolated loopback provider fixture.')
  const headers = await registerStudent(request, context, 'Riya Mehta', 'analytics')
  await page.goto('/app')
  await expect(page.getByRole('heading', { name: 'Welcome, Riya.' })).toBeVisible()
  await expect(page.getByText('Submit a quiz to see a score')).toBeVisible()

  const upload = await request.post('/api/documents/upload', {
    headers, multipart: { file: { name: 'Study notes.pdf', mimeType: 'application/pdf',
      buffer: fixturePdf(['Photosynthesis captures light.', 'Osmosis moves water through a selective membrane.']) } },
  })
  expect(upload.status()).toBe(202)
  const documentId = (await upload.json()).id
  await expect.poll(async () => {
    const result = await request.get('/api/chat/sources', { headers })
    const { items } = await result.json()
    return items.find((entry: { id: string }) => entry.id === documentId)?.index_status
  }, { timeout: 25_000 }).toBe('ready')

  const created = await request.post('/api/quizzes/generate', {
    headers, data: { document_id: documentId, subject: 'Biology', topic: 'Osmosis', count: 2 },
  })
  expect(created.status()).toBe(201)
  const quiz = await created.json()
  for (const first of ['B', 'A']) {
    const response = await request.post('/api/quizzes/' + quiz.id + '/submit', {
      headers, data: { submission_id: crypto.randomUUID(),
        answers: { [quiz.questions[0].id]: first, [quiz.questions[1].id]: 'A' } },
    })
    expect(response.status(), await response.text()).toBe(200)
  }
  const slot = Math.floor(Date.now() / 30_000) * 30
  const activity = await request.post('/api/learning/activity', {
    headers, data: { windows: [{ start: slot - 30, active_seconds: 25 }] },
  })
  expect(activity.status()).toBe(200)

  await page.reload()
  await expect(page.getByText('25s', { exact: true })).toBeVisible()
  await expect(page.getByText('2 submitted attempts', { exact: true })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Review Osmosis' })).toBeVisible()
  await expect(page.getByText(/25% accuracy across 4 answered questions/)).toBeVisible()
  await expect(page.getByRole('link', { name: 'Review attempt' })).toHaveAttribute('href',
    new RegExp('^/app/quizzes\\?id=' + quiz.id + '&attempt='))
  await page.getByRole('link', { name: 'Learning analytics' }).click()
  await expect(page.getByRole('heading', { name: 'Learning Analytics' })).toBeVisible()
  await expect(page.locator('.recharts-surface')).toHaveCount(2)
  await page.getByRole('button', { name: 'Last 7 days' }).click()
  await expect(page.getByRole('button', { name: 'Last 7 days' })).toHaveAttribute('aria-pressed', 'true')
  await page.getByRole('button', { name: 'Needs review', exact: true }).click()
  await expect(page.getByRole('row').filter({ hasText: 'Osmosis' })).toContainText('Needs review')
  await page.getByRole('button', { name: 'Strong', exact: true }).click()
  await expect(page.getByText('No topics match this filter.')).toBeVisible()
  await page.getByText('View daily totals', { exact: true }).click()
  await expect(page.getByRole('row').filter({ hasText: '25s' })).toBeVisible()
  await expect(page.getByRole('cell', { name: '25%', exact: true })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(
    await page.evaluate(() => window.innerWidth),
  )
})

test('collect active study windows while the study tools are in use', async ({ page, request, context }) => {
  await registerStudent(request, context, 'Sara Sen', 'study-time')
  const recorded: { start: number; active_seconds: number }[] = []
  await page.route('**/api/learning/activity', async (route) => {
    recorded.push(...route.request().postDataJSON().windows)
    await route.fulfill({ json: { accepted: recorded.length } })
  })
  await page.clock.install()
  await page.goto('/app/documents')
  await page.bringToFront()
  await expect(page.getByRole('heading', { name: 'My Documents' })).toBeVisible()
  await page.getByRole('heading', { name: 'My Documents' }).click()
  await page.clock.runFor(7_500)
  const menu = page.getByRole('button', { name: 'Open navigation' })
  if (await menu.isVisible()) await menu.click()
  await page.getByRole('link', { name: 'Overview', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Welcome, Sara.' })).toBeVisible()
  await expect.poll(() => recorded.reduce((sum, slot) => sum + slot.active_seconds, 0)).toBeGreaterThanOrEqual(6)
  expect(recorded.every((item) => item.start % 30 === 0 && item.active_seconds <= 30)).toBeTruthy()
})

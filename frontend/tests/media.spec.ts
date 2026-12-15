import { execFileSync } from 'node:child_process'
import { expect, test } from '@playwright/test'
import { registerStudent } from './fixtures/student'

test.use({ launchOptions: { args: ['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'] } })

test('record a voice question, hear an answer, attach an image, and open coding help', async ({ page, request, context }) => {
  test.setTimeout(65_000)
  test.skip(process.env.TUTOR_TEST_AI !== '1', 'Requires isolated media providers.')
  await registerStudent(request, context, 'Neha Singh', 'media')
  await page.goto('/app/voice')
  await page.getByRole('button', { name: 'Record question' }).click()
  await expect(page.getByText('Recording…')).toBeVisible()
  await page.waitForTimeout(350)
  await page.getByRole('button', { name: 'Stop recording' }).click()
  await expect(page.getByLabel('Your question')).toHaveValue('Explain osmosis.')
  await page.getByRole('button', { name: 'Ask the tutor', exact: true }).click()
  await expect(page.getByRole('article', { name: 'Tutor answer' })).toBeVisible()
  await page.getByRole('button', { name: 'Prepare audio' }).click()
  await expect(page.getByLabel('Tutor audio', { exact: true })).toBeVisible({ timeout: 20_000 })
  const live = page.getByRole('region', { name: 'Live voice conversation' })
  await live.getByRole('button', { name: 'Start live voice' }).click()
  await expect(live.getByText('Listening…')).toBeVisible()
  await page.waitForTimeout(350)
  await live.getByRole('button', { name: 'Send recording' }).click()
  await expect(live.getByText('Explain osmosis.')).toBeVisible()
  await expect(live.getByRole('article', { name: 'Tutor answer' })).toBeVisible()
  await expect(live.getByLabel('Live tutor audio')).toHaveAttribute('src', /^blob:/, { timeout: 20_000 })
  await live.getByRole('button', { name: 'Interrupt and record' }).click()
  await expect(live.getByText('Listening…')).toBeVisible()
  await live.getByRole('button', { name: 'End voice turn' }).click()
  await expect(live.getByRole('button', { name: 'Start live voice' })).toBeEnabled()
  await page.goto('/app/tutor')
  const png = await page.evaluate(() => {
    const canvas = document.createElement('canvas')
    canvas.width = 20
    canvas.height = 20
    const drawing = canvas.getContext('2d')!
    drawing.fillStyle = '#369'
    drawing.fillRect(0, 0, 20, 20)
    return canvas.toDataURL('image/png').split(',')[1]
  })
  const attach = page.getByLabel('Attach image', { exact: true })
  await expect(attach).toBeEnabled()
  await attach.setInputFiles({ name: 'diagram.png', mimeType: 'image/png', buffer: Buffer.from(png, 'base64') })
  await page.getByRole('button', { name: 'Send question' }).click()
  await expect(page.getByText('A diagram of a selective membrane.')).toBeVisible()
  await expect(page.getByText('Image explanation', { exact: true })).toBeVisible()
  await page.goto('/app/coding')
  await page.getByLabel('Code', { exact: true }).fill('def total(values):\n    return sum(values)')
  await page.getByRole('button', { name: 'Ask Coding Tutor' }).click()
  await expect(page.getByRole('article', { name: 'Tutor answer' })).toBeVisible()
})

test('use YouTube captions and seek an uploaded lecture from its transcript', async ({ page, request, context }) => {
  test.setTimeout(60_000)
  test.skip(process.env.TUTOR_TEST_AI !== '1', 'Requires the isolated embedding and chat providers.')
  await registerStudent(request, context, 'Neha Singh', 'video')
  await page.goto('/app/videos')
  await page.getByRole('button', { name: 'Add video' }).click()
  await page.getByRole('button', { name: 'YouTube link' }).click()
  await page.getByLabel('YouTube URL', { exact: true }).fill('https://youtu.be/abcdEF_1234')
  await page.getByLabel('Title', { exact: true }).fill('Membrane lecture')
  await page.getByLabel('Authorized VTT or SRT captions').setInputFiles({
    name: 'captions.vtt', mimeType: 'text/vtt',
    buffer: Buffer.from('WEBVTT\n\n00:00:10.000 --> 00:00:15.000\nOsmosis moves water through a selective membrane.\n'),
  })
  await page.getByRole('button', { name: 'Queue video' }).click()
  await expect(page.getByRole('button', { name: 'Jump to 0:10' })).toBeVisible({ timeout: 20000 })
  await page.getByRole('link', { name: 'Summary' }).click()
  await expect(page.getByRole('button', { name: 'Send question' })).toBeEnabled({ timeout: 20000 })
  await page.getByRole('button', { name: 'Send question' }).click()
  const citation = page.getByRole('link', { name: 'Membrane lecture · 0:10–0:15' })
  await citation.click()
  await expect(page.getByRole('heading', { name: 'Membrane lecture' })).toBeVisible()

  await page.getByRole('link', { name: 'Ask about this video' }).click()
  await page.getByRole('textbox', { name: 'Ask the tutor' }).fill('What moves through the membrane?')
  await page.getByRole('button', { name: 'Send question' }).click()
  await expect(page.getByRole('article', { name: 'Your question' })).toHaveText('What moves through the membrane?')
  await page.getByRole('link', { name: 'Membrane lecture · 0:10–0:15' }).click()

  await page.getByRole('button', { name: 'Add video' }).click()
  await page.getByRole('button', { name: 'YouTube link' }).click()
  await page.getByLabel('YouTube URL', { exact: true }).fill('https://youtu.be/abcdEF_1234')
  await page.getByLabel('Title', { exact: true }).fill('Lecture with original audio')
  await page.getByLabel('Transcript source').selectOption('audio')
  const wav = Buffer.alloc(44 + 32_000)
  wav.write('RIFF', 0)
  wav.writeUInt32LE(wav.length - 8, 4)
  wav.write('WAVEfmt ', 8)
  wav.writeUInt32LE(16, 16)
  wav.writeUInt16LE(1, 20)
  wav.writeUInt16LE(1, 22)
  wav.writeUInt32LE(8000, 24)
  wav.writeUInt32LE(16000, 28)
  wav.writeUInt16LE(2, 32)
  wav.writeUInt16LE(16, 34)
  wav.write('data', 36)
  wav.writeUInt32LE(wav.length - 44, 40)
  await page.getByLabel('Original lecture audio').setInputFiles({
    name: 'lecture.wav', mimeType: 'audio/wav', buffer: wav,
  })
  await page.getByRole('button', { name: 'Queue video' }).click()
  await expect(page.getByRole('heading', { name: 'Lecture with original audio' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Jump to 0:00' })).toBeVisible({ timeout: 25_000 })
  await expect(page.getByText('Explain osmosis.', { exact: true })).toBeVisible()

  const lecture = execFileSync(process.env.FFMPEG_PATH || 'ffmpeg', [
    '-v', 'error', '-f', 'lavfi', '-i', 'color=size=64x64:rate=5', '-f', 'lavfi', '-i', 'sine=frequency=440',
    '-t', '2', '-c:v', 'libx264', '-c:a', 'aac', '-movflags', 'frag_keyframe+empty_moov', '-f', 'mp4', 'pipe:1',
  ], { timeout: 20_000 })
  await page.getByRole('button', { name: 'Add video' }).click()
  await page.getByRole('button', { name: 'Lecture file' }).click()
  await page.getByLabel('Lecture video', { exact: true }).setInputFiles({
    name: 'Uploaded lecture.mp4', mimeType: 'video/mp4', buffer: lecture,
  })
  await page.getByRole('button', { name: 'Queue video' }).click()
  await expect(page.getByRole('heading', { name: 'Uploaded lecture.mp4' })).toBeVisible()
  await page.getByRole('button', { name: 'Jump to 0:00' }).click({ timeout: 25_000 })
  await expect(page.locator('video')).toBeVisible()
})


test('study a silent lecture with replacement captions without a speech provider', async ({ page, request, context }) => {
  test.setTimeout(60_000)
  test.skip(process.env.TUTOR_TEST_LECTURE_CAPTIONS !== '1', 'Requires isolated chat with transcription disabled.')
  await registerStudent(request, context, 'Neha Singh', 'lecture-captions')
  const lecture = execFileSync(process.env.FFMPEG_PATH || 'ffmpeg', [
    '-v', 'error', '-f', 'lavfi', '-i', 'color=size=64x64:rate=8', '-t', '4',
    '-c:v', 'libx264', '-movflags', 'frag_keyframe+empty_moov', '-f', 'mp4', 'pipe:1',
  ], { timeout: 20_000 })
  await page.goto('/app/videos')
  await page.getByRole('button', { name: 'Add video' }).click()
  await page.getByRole('button', { name: 'YouTube link' }).click()
  await expect(page.getByRole('option', { name: 'Transcribe original audio' })).toBeDisabled()
  await page.getByRole('button', { name: 'Lecture file' }).click()
  await expect(page.getByText(/Automatic transcription is unavailable/)).toBeVisible()
  await page.getByLabel('Lecture video', { exact: true }).setInputFiles({
    name: 'Membrane lesson.mp4', mimeType: 'video/mp4', buffer: lecture,
  })
  const input = page.getByLabel('Lecture captions', { exact: true })
  await expect(input).toHaveAttribute('required', '')
  await input.setInputFiles({ name: 'wrong.vtt', mimeType: 'text/vtt',
    buffer: Buffer.from('WEBVTT\n\n00:00:16.000 --> 00:00:17.000\nDifferent lecture.\n') })
  await page.getByRole('button', { name: 'Queue video' }).click()
  await expect(page.getByText(/Some captions fall outside the lecture/)).toBeVisible({ timeout: 20_000 })
  await page.getByLabel('Replace lecture captions').setInputFiles({ name: 'lecture.srt', mimeType: 'application/x-subrip',
    buffer: Buffer.from('1\n00:00:01,000 --> 00:00:03,500\nOsmosis moves water through a selective membrane.\n') })
  await page.getByRole('button', { name: 'Retry with captions' }).click()
  const cue = page.getByRole('button', { name: 'Jump to 0:01' })
  await expect(cue).toBeVisible({ timeout: 20_000 })
  const range = page.waitForResponse((response) => response.url().endsWith('/file') && response.status() === 206)
  await cue.click()
  await expect.poll(() => page.locator('video').evaluate((video: HTMLVideoElement) => video.currentTime)).toBeCloseTo(1, 1)
  expect((await range).headers()['content-range']).toMatch(/^bytes /)
  await page.goto('/app')
  const resume = page.getByRole('region', { name: 'Continue studying' })
  await expect(resume).toContainText('0:01')
  await resume.getByRole('link', { name: 'Resume' }).click()
  await page.getByRole('button', { name: 'Load player' }).click()
  await expect.poll(() => page.locator('video').evaluate((video: HTMLVideoElement) => video.currentTime)).toBeCloseTo(1, 1)

  await page.getByRole('link', { name: 'Ask about this video' }).click()
  await page.getByRole('textbox', { name: 'Ask the tutor' }).fill('What moves through the membrane?')
  await page.getByRole('button', { name: 'Send question' }).click()
  await page.getByRole('link', { name: 'Membrane lesson.mp4 · 0:01–0:03' }).click()
  const flashcards = await page.getByRole('link', { name: 'Flashcards', exact: true })
    .and(page.locator('a[href^="/app/flashcards?source="]')).getAttribute('href')
  await page.getByRole('link', { name: 'Quiz', exact: true }).click()
  await page.getByLabel('Subject', { exact: true }).fill('Biology')
  await page.getByLabel('Topic').fill('Osmosis')
  await page.getByLabel('Questions', { exact: true }).fill('1')
  const quiz = page.waitForResponse('**/api/quizzes/generate')
  await page.getByRole('button', { name: 'Generate quiz' }).click()
  expect((await quiz).status()).toBe(201)

  await page.goto(flashcards!)
  const generator = page.getByRole('region', { name: 'Generate a flashcard deck' })
  await generator.getByLabel('Deck name').fill('Membrane flashcards')
  await generator.getByLabel('Topic').fill('Osmosis')
  await generator.getByLabel('Cards', { exact: true }).fill('1')
  await generator.getByRole('button', { name: 'Generate deck' }).click()
  await page.getByRole('button', { name: 'Show answer' }).click()
  await expect(page.getByRole('link', { name: 'Membrane lesson.mp4 · 0:01–0:03' })).toBeVisible()
})

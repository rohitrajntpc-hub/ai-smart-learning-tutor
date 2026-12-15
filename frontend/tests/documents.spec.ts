import { expect, test } from '@playwright/test'

import { fixturePdf } from './fixtures/pdf'
import { registerStudent } from './fixtures/student'

test('upload, preview, search, download, and delete a PDF', async ({ page, request }) => {
  await registerStudent(request, page.context(), 'Neha Patel', 'pdf')
  await page.goto('/app/documents')
  await expect(page.getByRole('heading', { name: 'My Documents' })).toBeVisible()
  await expect(page.getByText('Your library is empty')).toBeVisible()
  const picker = page.waitForEvent('filechooser')
  await page.getByRole('button', { name: 'Choose PDF' }).click()
  await (await picker).setFiles({ name: 'Cell biology.pdf', mimeType: 'application/pdf', buffer: fixturePdf() })
  const details = page.getByRole('region', { name: 'Document details' })
  await expect(details.getByText('Osmosis moves water through a membrane.')).toBeVisible({ timeout: 20_000 })
  await details.getByRole('button', { name: 'Next page', exact: true }).click()
  await expect(details.getByText('The membrane regulates transport.')).toBeVisible()
  await page.goto('/app')
  const resume = page.getByRole('region', { name: 'Continue studying' })
  await expect(resume).toContainText('Page 2')
  await resume.getByRole('link', { name: 'Resume' }).click()
  await expect(details.getByText('The membrane regulates transport.')).toBeVisible()
  const download = page.waitForEvent('download')
  await details.getByRole('button', { name: 'Download PDF' }).click()
  expect((await download).suggestedFilename()).toBe('Cell biology.pdf')
  await details.getByRole('button', { name: 'Close document details' }).click()
  await page.getByRole('textbox', { name: 'Search documents' }).fill('quartz')
  await expect(page.getByText('No matching PDFs')).toBeVisible()
  await page.getByRole('button', { name: 'Clear search' }).click()
  await page.getByRole('button', { name: /Cell biology.pdf/ }).click()
  await details.getByRole('button', { name: 'Delete PDF', exact: true }).click()
  const dialog = page.getByRole('dialog', { name: 'Delete this PDF?' })
  await expect(dialog).toBeVisible()
  await dialog.getByRole('button', { name: 'Delete PDF', exact: true }).click()
  await expect(details).toHaveCount(0)
  await expect(page).toHaveURL(/\/app\/documents$/)
  await expect(page.getByText('Your library is empty')).toBeVisible()
  await page.getByLabel('Choose PDF file').setInputFiles({
    name: 'invalid.txt', mimeType: 'text/plain', buffer: Buffer.from('This is not a PDF.'),
  })
  await expect(page.getByRole('alert')).toHaveText('Choose a PDF file.')
})

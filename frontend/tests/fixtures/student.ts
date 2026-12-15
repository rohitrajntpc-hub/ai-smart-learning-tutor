import { expect, type APIRequestContext, type BrowserContext } from '@playwright/test'

export async function registerStudent(request: APIRequestContext, context: BrowserContext, name: string, prefix: string) {
  const email = prefix + '-' + crypto.randomUUID() + '@example.com'
  const response = await request.post('/api/auth/register', {
    data: { email, name, password: 'a-clear-study-password-8' },
  })
  expect(response.status()).toBe(201)
  const cookie = response.headers()['set-cookie'].match(/tutor_refresh=([^;]+)/)?.[1]
  expect(cookie).toBeTruthy()
  await context.addCookies([{ name: 'tutor_refresh', value: cookie!, domain: new URL(response.url()).hostname,
    path: '/api/auth', httpOnly: true }])
  return { Authorization: 'Bearer ' + (await response.json()).access_token }
}

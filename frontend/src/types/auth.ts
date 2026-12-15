export type User = {
  id: string
  email: string
  name: string
  language: 'en' | 'hi'
  role: 'student' | 'admin'
}

export type Session = { access_token: string; user: User }

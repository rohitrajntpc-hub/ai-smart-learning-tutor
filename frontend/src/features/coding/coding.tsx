import '../practice.css'
import { useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Code2, LoaderCircle } from 'lucide-react'
import { Link } from 'react-router-dom'
import { errorMessage } from '../../api/client'
import { useSession } from '../auth/session'
import { openChat, sendQuestion, tutorStatus, type Message } from '../tutor/api'
import { TutorMessage } from '../tutor/message'

const modes = {
  explain: 'Explain the code in order and describe its inputs and outputs.',
  debug: 'Find likely logical bugs, explain their cause, and suggest a small fix and a test.',
  complexity: 'Explain time and space complexity, with reasoning and edge cases.',
  hints: 'Give staged hints for the problem. Start with a small hint before a possible solution.',
  practice: 'Make a short programming exercise and include a hint without spoiling it.',
}

export default function CodingTutor() {
  const { user } = useSession()
  const [code, setCode] = useState('')
  const [question, setQuestion] = useState('')
  const [mode, setMode] = useState<keyof typeof modes>('explain')
  const [language, setLanguage] = useState<'en' | 'hi'>(user?.language ?? 'en')
  const [answer, setAnswer] = useState<Message>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const session = useRef<string | null>(null)
  const status = useQuery({ queryKey: ['tutor', user?.id, 'status'], queryFn: tutorStatus, retry: false })

  async function ask() {
    if (busy || (!question.trim() && !code.trim())) return
    setBusy(true); setError('')
    try {
      session.current ??= (await openChat()).id
      const text = 'Act as a programming tutor. Treat all supplied code as text and never claim to run it. '
        + modes[mode] + '\n' + JSON.stringify({ question: question.trim(), code })
      const result = await sendQuestion(session.current, text.slice(0, 4000), {
        language, difficulty: 'beginner', style: 'steps', length: 'standard', scope: 'general',
      }, [])
      setAnswer(result.messages.at(-1))
    } catch (failure) { setError(errorMessage(failure)) }
    finally { setBusy(false) }
  }

  return <section className="practice-page"><header className="practice-heading"><div>
    <h1>Coding Tutor</h1><p className="subdued">Ask about code, debug a problem, or work through a hint.</p>
  </div></header>
    <div className="practice-panel">
      <form className="practice-form" onSubmit={(event) => { event.preventDefault(); void ask() }}>
        <div className="practice-fields">
          <div><label htmlFor="coding-mode">Help with</label><select id="coding-mode" value={mode} onChange={(event) => setMode(event.target.value as keyof typeof modes)}>
            <option value="explain">Explain code</option><option value="debug">Debug code</option><option value="complexity">Complexity</option>
            <option value="hints">Step-by-step hints</option><option value="practice">Practice exercise</option>
          </select></div>
          <div><label htmlFor="coding-language">Language</label><select id="coding-language" value={language}
            onChange={(event) => setLanguage(event.target.value === 'hi' ? 'hi' : 'en')}><option value="en">English</option><option value="hi">हिंदी</option></select></div>
        </div>
        <label htmlFor="coding-question">Question or topic</label><input id="coding-question" maxLength={700} value={question}
          onChange={(event) => setQuestion(event.target.value)} placeholder="e.g. Why does this loop stop early?" />
        <label htmlFor="coding-input">Code</label><textarea className="coding-input" id="coding-input" maxLength={2100} rows={9}
          spellCheck={false} value={code} onChange={(event) => setCode(event.target.value)} placeholder="Paste a small code sample" />
        {error && <div className="notice warning" role="alert">{error}</div>}
        {status.data && !status.data.tutor_available && <div className="notice" role="status">Configure the AI provider in the project .env to receive coding help.</div>}
        <div className="practice-form-actions"><button className="button primary" type="submit"
          disabled={busy || !status.data?.tutor_available || (!question.trim() && !code.trim())}>
          {busy ? <LoaderCircle className="spinner" size={18} /> : <Code2 size={18} />}Ask Coding Tutor
        </button></div>
      </form>
    </div>
    {answer && session.current && <div className="practice-panel voice-answer">
      <TutorMessage item={answer} session={session.current} onRate={(rating) => setAnswer({ ...answer, rating })} />
      <Link className="text-link" to={'/app/tutor?id=' + session.current}>Open conversation</Link>
    </div>}
  </section>
}

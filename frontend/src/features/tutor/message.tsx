import { useState } from 'react'
import { BookOpen, Check, ClipboardList, Copy, FileText, Globe, Image, SearchX, Sparkles, ThumbsDown, ThumbsUp } from 'lucide-react'
import ReactMarkdown from 'react-markdown'
import rehypeHighlight from 'rehype-highlight'
import remarkGfm from 'remark-gfm'
import { Link } from 'react-router-dom'
import { errorMessage } from '../../api/client'
import { citationHref, citationLabel } from './source'
import { rateAnswer, reportAnswer, type Message, type Rating } from './api'

const kinds = {
  grounded: { icon: BookOpen, label: 'From your PDFs' },
  general: { icon: Globe, label: 'General knowledge' },
  image: { icon: Image, label: 'Image explanation' },
  insufficient: { icon: SearchX, label: 'Insufficient source evidence' },
}

export function TutorMessage({ item, session, onRate, question }: {
  item: Message; session: string; onRate: (rating: Rating | null) => void; question?: string
}) {
  const [notice, setNotice] = useState('')
  const [reason, setReason] = useState('')
  const [reported, setReported] = useState(false)
  const [busy, setBusy] = useState(false)
  const [copied, setCopied] = useState(false)
  if (item.role === 'user') return <article className="student-message" aria-label="Your question"><p>{item.text}</p></article>
  const kind = item.answer_kind ? kinds[item.answer_kind] : null
  const KindIcon = kind?.icon
  const citations = new Map(item.citations.map((reference) => [citationHref(reference), reference]))

  const practiceSource = item.answer_kind === 'grounded' ? item.citations.find((reference) => reference.available) : undefined

  async function rate(value: Rating) {
    const next = item.rating === value ? null : value
    setNotice('')
    setBusy(true)
    try {
      await rateAnswer(session, item.id, next)
      onRate(next)
    } catch (error) {
      setNotice(errorMessage(error))
    } finally {
      setBusy(false)
    }
  }

  async function copy() {
    setNotice('')
    try {
      await navigator.clipboard.writeText(item.text)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1600)
    } catch {
      setNotice('Copy is unavailable in this browser. You can select and copy the answer.')
    }
  }

  return <article className="tutor-message" aria-label="Tutor answer">
    <span className="tutor-avatar" aria-hidden="true"><Sparkles size={19} /></span>
    <div className="tutor-message-body">
      <div className="tutor-message-heading"><strong>AI Tutor</strong>
        {kind && KindIcon && <span className={'answer-kind ' + item.answer_kind}><KindIcon size={14} />{item.answer_kind === 'grounded' && item.citations.some((ref) => ref.start_seconds != null) ? 'From your study sources' : kind.label}</span>}
      </div>
      <div className="tutor-markdown">
        <ReactMarkdown remarkPlugins={[remarkGfm]} rehypePlugins={[rehypeHighlight]} skipHtml
          components={{ img: () => null }}>{item.text}</ReactMarkdown>
      </div>
      {!!citations.size && <div className="tutor-citations" aria-label="Source citations">
        {[...citations].map(([href, reference]) => {
          const label = citationLabel(reference)
          if (!reference.available) return <span className="citation-removed" key={href}><FileText size={15} /> Source removed</span>
          return <Link key={href} to={href}><FileText size={15} /><span>{label}</span></Link>
        })}
      </div>}
      <div className="message-actions">
        {practiceSource && <Link className="text-link"
          to={'/app/quizzes?' + new URLSearchParams({ source: practiceSource.document_id })}
          state={{ practice: { source: practiceSource, question: question ?? '' } }}>
          <ClipboardList size={16} />Practice this concept
        </Link>}
        <button className="icon-button" type="button" title={copied ? 'Copied' : 'Copy answer'} aria-label={copied ? 'Copied' : 'Copy answer'} onClick={() => void copy()}>
          {copied ? <Check size={16} /> : <Copy size={16} />}
        </button>
        <button className="icon-button" type="button" title="Helpful answer" aria-label="Helpful answer" disabled={busy}
          aria-pressed={item.rating === 'helpful'} onClick={() => void rate('helpful')}><ThumbsUp size={16} /></button>
        <button className="icon-button" type="button" title="Unhelpful answer" aria-label="Unhelpful answer" disabled={busy}
          aria-pressed={item.rating === 'unhelpful'} onClick={() => void rate('unhelpful')}><ThumbsDown size={16} /></button>
        {copied && <span className="message-notice" role="status">Copied</span>}
      </div>
      {reported ? <p className="message-notice" role="status">Report submitted.</p> : <details className="answer-report">
        <summary>Report answer</summary>
        <form onSubmit={async (event) => {
          event.preventDefault()
          setBusy(true); setNotice('')
          try { await reportAnswer(session, item.id, reason.trim()); setReported(true) }
          catch (failure) { setNotice(errorMessage(failure)) }
          finally { setBusy(false) }
        }}>
          <textarea aria-label="Reason for report" value={reason} maxLength={500} required
            onChange={(event) => setReason(event.target.value)} />
          <button type="submit" className="button quiet" disabled={busy || !reason.trim()}>Submit report</button>
        </form>
      </details>}
      {notice && <span className="field-error" role="alert">{notice}</span>}
    </div>
  </article>
}

import '../practice.css'
import { useEffect, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Mic, Square, Volume2, LoaderCircle } from 'lucide-react'
import { Link } from 'react-router-dom'
import { api, errorMessage, voiceStatus, withAccess } from '../../api/client'
import { useSession } from '../auth/session'
import { openChat, sendQuestion, tutorStatus, type Message } from '../tutor/api'
import { TutorMessage } from '../tutor/message'
import { LiveVoice } from './live'

export default function VoiceTutor() {
  const { user } = useSession()
  const owner = user?.id
  const [language, setLanguage] = useState<'en' | 'hi'>(user?.language ?? 'en')
  const [question, setQuestion] = useState('')
  const [answer, setAnswer] = useState<Message>()
  const [answerLanguage, setAnswerLanguage] = useState(language)
  const [audio, setAudio] = useState('')
  const [error, setError] = useState('')
  const [state, setState] = useState<'idle' | 'permission' | 'recording' | 'transcribing' | 'asking' | 'speaking'>('idle')
  const session = useRef<string | null>(null)
  const recording = useRef<MediaRecorder | null>(null)
  const timeout = useRef<number | undefined>(undefined)
  const live = useRef(false)
  const voice = useQuery({ queryKey: ['voice', owner, 'status'], retry: false, queryFn: voiceStatus })
  const tutor = useQuery({ queryKey: ['tutor', owner, 'status'], queryFn: tutorStatus, retry: false })

  useEffect(() => {
    live.current = true
    return () => {
      live.current = false
      window.clearTimeout(timeout.current)
      recording.current?.stream.getTracks().forEach((track) => track.stop())
    }
  }, [])
  useEffect(() => () => { if (audio) URL.revokeObjectURL(audio) }, [audio])

  function stop() {
    window.clearTimeout(timeout.current)
    if (recording.current?.state === 'recording') recording.current.stop()
  }

  async function start() {
    setError('')
    setState('permission')
    let stream: MediaStream | undefined
    try {
      if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) throw Error('Microphone recording is unavailable.')
      stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      if (!live.current) { stream.getTracks().forEach((track) => track.stop()); return }
      const format = ['audio/webm;codecs=opus', 'audio/mp4'].find((item) => MediaRecorder.isTypeSupported(item))
      const recorder = new MediaRecorder(stream, format ? { mimeType: format } : undefined)
      recording.current = recorder
      const chunks: Blob[] = []
      recorder.ondataavailable = (event) => { if (event.data.size) chunks.push(event.data) }
      recorder.onerror = () => {
        window.clearTimeout(timeout.current)
        recorder.stream.getTracks().forEach((track) => track.stop())
        if (live.current) { setError('The microphone recording stopped unexpectedly.'); setState('idle') }
      }
      recorder.onstop = async () => {
        recorder.stream.getTracks().forEach((track) => track.stop())
        if (!live.current) return
        setState('transcribing')
        try {
          const data = new FormData()
          const extension = recorder.mimeType.includes('mp4') ? 'm4a' : 'webm'
          data.append('file', new Blob(chunks, { type: recorder.mimeType }), 'question.' + extension)
          const reply = await withAccess(() => api.post<{ text: string }>('/voice/transcribe', data,
            { params: { language }, timeout: 100_000 }))
          if (live.current) setQuestion(reply.data.text.slice(0, 4000))
        } catch (failure) { if (live.current) setError(errorMessage(failure)) }
        finally { if (live.current) setState('idle') }
      }
      recorder.start()
      setState('recording')
      timeout.current = window.setTimeout(stop, 90_000)
    } catch {
      stream?.getTracks().forEach((track) => track.stop())
      if (live.current) { setError('Microphone recording is unavailable. Allow microphone access or type your question.'); setState('idle') }
    }
  }

  async function ask() {
    setError('')
    setState('asking')
    try {
      session.current ??= (await openChat()).id
      const result = await sendQuestion(session.current, question.trim(), {
        language, difficulty: 'beginner', style: 'steps', length: 'short', scope: 'library',
      }, [])
      if (live.current) { setAnswer(result.messages.at(-1)); setAnswerLanguage(language); setAudio('') }
    } catch (failure) { setError(errorMessage(failure)) }
    finally { setState('idle') }
  }

  function playDeviceVoice() {
    if (!answer || !('speechSynthesis' in window)) return
    const speech = new SpeechSynthesisUtterance(answer.text.slice(0, 4000))
    speech.lang = answerLanguage === 'hi' ? 'hi-IN' : 'en-US'
    window.speechSynthesis.cancel()
    window.speechSynthesis.speak(speech)
  }

  async function speak() {
    if (!answer) return
    setState('speaking')
    setError('')
    try {
      const result = await withAccess(() => api.post<Blob>('/voice/speak', { text: answer.text.slice(0, 4000), language: answerLanguage },
        { responseType: 'blob', timeout: 100_000 }))
      if (live.current) setAudio(URL.createObjectURL(result.data))
    } catch (failure) { setError(errorMessage(failure)) }
    finally { setState('idle') }
  }

  return <section className="practice-page"><header className="practice-heading"><div>
    <h1>Voice Tutor</h1><p className="subdued">Record a question or type it, then listen to the explanation.</p>
  </div></header>
    <div className="practice-panel">
      <form className="practice-form" onSubmit={(event) => { event.preventDefault(); if (question.trim() && state === 'idle') void ask() }}>
        <label htmlFor="voice-language">Language</label><select id="voice-language" value={language} disabled={state !== 'idle'}
          onChange={(event) => setLanguage(event.target.value === 'hi' ? 'hi' : 'en')}><option value="en">English</option><option value="hi">हिंदी</option></select>
        <div className="practice-form-actions">
          {state === 'recording' ? <button className="button practice-delete" type="button" onClick={stop}><Square size={17} />Stop recording</button>
            : <button className="button quiet" type="button" disabled={state !== 'idle' || !voice.data?.transcription}
              onClick={() => void start()}><Mic size={17} />Record question</button>}
        </div>
        {voice.data && !voice.data.transcription && <p className="practice-note">
          You can type your question below. See <Link className="text-link" to="/app/settings#ai-services">AI services</Link> for microphone setup.
        </p>}
        {(voice.isError || tutor.isError) && <div className="notice warning" role="alert">
          {errorMessage(voice.error ?? tutor.error)}
          <button className="text-link" type="button" onClick={() => { void voice.refetch(); void tutor.refetch() }}>Check connection</button>
        </div>}
        {state !== 'idle' && <p role="status" className="practice-note">
          {state === 'recording' ? 'Recording…' : state === 'permission' ? 'Waiting for microphone permission…'
            : state === 'transcribing' ? 'Transcribing your recording…' : state === 'asking' ? 'Preparing your answer…' : 'Preparing audio…'}
        </p>}
        <label htmlFor="voice-question">Your question</label>
        <textarea id="voice-question" rows={4} value={question} readOnly={state !== 'idle'} maxLength={4000}
          placeholder="Type your question or edit the transcript" onChange={(event) => setQuestion(event.target.value)} />
        {error && <div className="notice warning" role="alert">{error}</div>}
        {tutor.data && !tutor.data.tutor_available && <p className="practice-note">Configure the AI provider in the project .env to receive answers.</p>}
        <button className="button primary" type="submit" disabled={!question.trim() || state !== 'idle' || !tutor.data?.tutor_available}>
          {state === 'asking' && <LoaderCircle size={18} className="spinner" />}Ask the tutor
        </button>
      </form>
    </div>
    {answer && session.current && <div className="practice-panel voice-answer">
      <TutorMessage item={answer} session={session.current} onRate={(rating) => setAnswer({ ...answer, rating })} />
      {voice.data?.speech && <button className="button quiet" type="button" disabled={state !== 'idle'}
        onClick={() => void speak()}><Volume2 size={18} />Prepare audio</button>}
      {'speechSynthesis' in window && <button className="button quiet" type="button" onClick={playDeviceVoice}><Volume2 size={17} />Play device voice</button>}
      {audio && <><p className="practice-note">AI-generated audio</p><audio aria-label="Tutor audio" controls src={audio} /></>}
      <Link className="text-link" to={'/app/tutor?id=' + session.current}>Open conversation</Link>
    </div>}
    <LiveVoice language={language} available={!!voice.data?.transcription && !!tutor.data?.tutor_available} />
  </section>
}

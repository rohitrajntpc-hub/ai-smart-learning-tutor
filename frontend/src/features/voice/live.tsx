import { useEffect, useRef, useState } from 'react'
import { Mic, Square, Volume2 } from 'lucide-react'
import { Link } from 'react-router-dom'
import { voiceSocketInfo } from '../../api/client'
import type { Message } from '../tutor/api'
import { TutorMessage } from '../tutor/message'

type State = 'idle' | 'connecting' | 'recording' | 'answering' | 'playing'
type Event =
  | { type: 'ready'; server_audio: boolean }
  | { type: 'transcript'; text: string }
  | { type: 'answer'; session_id: string; message: Message }
  | { type: 'done' }
  | { type: 'error'; message: string }

export function LiveVoice({ language, available }: { language: 'en' | 'hi'; available: boolean }) {
  const [state, setState] = useState<State>('idle')
  const [error, setError] = useState('')
  const [transcript, setTranscript] = useState('')
  const [answer, setAnswer] = useState<Message>()
  const [needsPlay, setNeedsPlay] = useState(false)
  const session = useRef<string>(undefined)
  const active = useRef<{ stream?: MediaStream; recorder?: MediaRecorder; socket?: WebSocket; timer?: number }>(undefined)
  const player = useRef<HTMLAudioElement>(null)
  const queued = useRef<Blob[]>([])
  const playing = useRef<string>(undefined)
  const done = useRef(false)
  const deviceSpeaking = useRef(false)

  function clearCapture() {
    if (!active.current) return
    window.clearTimeout(active.current.timer)
    const { socket, recorder, stream } = active.current
    active.current = undefined
    if (recorder?.state === 'recording') recorder.stop()
    stream?.getTracks().forEach((track) => track.stop())
    if (socket && socket.readyState <= WebSocket.OPEN) socket.close()
  }

  function clearPlayback() {
    player.current?.pause()
    player.current?.removeAttribute('src')
    if (playing.current) URL.revokeObjectURL(playing.current)
    queued.current = []
    playing.current = undefined
    if (deviceSpeaking.current) window.speechSynthesis.cancel()
    deviceSpeaking.current = false
  }

  useEffect(() => () => { clearCapture(); clearPlayback() }, [])

  function interrupt() {
    clearCapture()
    clearPlayback()
    setNeedsPlay(false)
    setState('idle')
  }

  function fail(message: string) {
    interrupt()
    setError(message)
  }

  function playNext() {
    if (!player.current || playing.current) return
    const clip = queued.current.shift()
    if (!clip) {
      if (done.current) setState('idle')
      return
    }
    const url = URL.createObjectURL(clip)
    playing.current = url
    player.current.src = url
    setState('playing')
    void player.current.play().catch(() => { if (playing.current === url) setNeedsPlay(true) })
  }

  function clipComplete() {
    if (playing.current) URL.revokeObjectURL(playing.current)
    playing.current = undefined
    setNeedsPlay(false)
    playNext()
  }

  function send() {
    const turn = active.current
    if (turn?.recorder?.state !== 'recording') return
    window.clearTimeout(turn.timer)
    turn.recorder.stop()
    setState('answering')
  }

  async function start() {
    interrupt()
    setError('')
    setTranscript('')
    setAnswer(undefined)
    done.current = false
    setState('connecting')
    const turn: NonNullable<typeof active.current> = {}
    active.current = turn
    try {
      if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
        fail('Your browser cannot record live audio. You can type a question above.')
        return
      }
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      if (active.current !== turn) { stream.getTracks().forEach((track) => track.stop()); return }
      turn.stream = stream
      const { url, token } = await voiceSocketInfo()
      if (active.current !== turn) return
      const socket = new WebSocket(url)
      turn.socket = socket
      turn.timer = window.setTimeout(() => fail('Could not connect the live voice session. Try again.'), 12_000)
      socket.onopen = () => socket.send(JSON.stringify({ token, language, session_id: session.current }))
      socket.onerror = () => { if (active.current === turn) fail('The live voice connection is unavailable.') }
      socket.onclose = () => {
        if (active.current !== turn) return
        if (!done.current) fail('The live voice connection closed. Try again.')
        else clearCapture()
      }
      let serverAudio = false
      socket.onmessage = (event: MessageEvent<string | Blob>) => {
        if (active.current !== turn) return
        if (event.data instanceof Blob) {
          queued.current.push(new Blob([event.data], { type: 'audio/wav' }))
          playNext()
          return
        }
        const data = JSON.parse(event.data) as Event
        if (data.type === 'ready') {
          window.clearTimeout(turn.timer)
          serverAudio = data.server_audio
          const mimeType = ['audio/webm;codecs=opus', 'audio/mp4'].find((value) => MediaRecorder.isTypeSupported(value))
          try {
            const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined)
            turn.recorder = recorder
            recorder.ondataavailable = ({ data }) => {
              if (active.current === turn && data.size && socket.readyState === WebSocket.OPEN) socket.send(data)
            }
            recorder.onstop = () => {
              stream.getTracks().forEach((track) => track.stop())
              if (active.current === turn && socket.readyState === WebSocket.OPEN) socket.send('finish')
            }
            recorder.onerror = () => fail('The microphone stopped. Try again or type your question.')
            recorder.start(250)
            turn.timer = window.setTimeout(send, 90_000)
            setState('recording')
          } catch { fail('The microphone could not start recording.') }
        } else if (data.type === 'transcript') {
          setTranscript(data.text)
        } else if (data.type === 'answer') {
          session.current = data.session_id
          setAnswer(data.message)
          if (!serverAudio && 'speechSynthesis' in window) {
            const speech = new SpeechSynthesisUtterance(data.message.text)
            speech.lang = language === 'hi' ? 'hi-IN' : 'en-US'
            speech.onend = speech.onerror = () => {
              if (!deviceSpeaking.current) return
              deviceSpeaking.current = false
              if (done.current) setState('idle')
            }
            deviceSpeaking.current = true
            window.speechSynthesis.speak(speech)
            setState('playing')
          }
        } else if (data.type === 'done') {
          done.current = true
          if (!playing.current && !deviceSpeaking.current) setState('idle')
        } else {
          fail(data.message)
        }
      }
    } catch {
      if (active.current === turn) fail('Live voice needs microphone access and an active connection. You can type above.')
    }
  }

  return <section className="practice-panel practice-form" aria-labelledby="live-title">
    <h2 id="live-title">Live voice conversation</h2>
    <p className="subdued">Press Start, speak, then send. Interrupt the reply at any time to ask a follow-up.</p>
    {!available && <p className="practice-note">Live voice needs configured chat and transcription providers.</p>}
    <div className="practice-form-actions">
      {state === 'recording' ? <button className="button primary" type="button" onClick={send}><Square size={17} />Send recording</button> :
        <button className="button primary" type="button" onClick={() => void start()} disabled={!available || state === 'connecting'}>
          <Mic size={17} />{state === 'idle' ? 'Start live voice' : 'Interrupt and record'}</button>}
      {state !== 'idle' && <button className="button quiet" type="button" onClick={interrupt}>End voice turn</button>}
      {needsPlay && <button className="button quiet" type="button" onClick={() => {
        void player.current?.play().then(() => setNeedsPlay(false)).catch(() => fail('Could not play the audio.'))
      }}><Volume2 size={17} />Play live answer</button>}
    </div>
    {state !== 'idle' && <p role="status" className="practice-note">
      {{ connecting: 'Connecting live voice…', recording: 'Listening…', answering: 'Preparing your live answer…', playing: 'Playing live answer…' }[state]}
    </p>}
    {error && <p className="notice warning" role="alert">{error}</p>}
    {transcript && <p><strong>You asked</strong> {transcript}</p>}
    <audio ref={player} onEnded={clipComplete} aria-label="Live tutor audio" />
    {answer && session.current && <>
      <TutorMessage item={answer} session={session.current} onRate={(rating) => setAnswer({ ...answer, rating })} />
      <Link className="text-link" to={'/app/tutor?id=' + session.current}>Open live conversation</Link>
    </>}
  </section>
}


import { useId, useState } from 'react'

type Props = {
  allowCaptionImport: boolean
  maxAudioMb?: number
  transcriptionAvailable?: boolean
  disabled?: boolean
  onFile: (file?: File) => void
}

export function YouTubeTranscriptInput({ allowCaptionImport, maxAudioMb, transcriptionAvailable = true, disabled, onFile }: Props) {
  const id = useId()
  const [mode, setMode] = useState<'captions' | 'audio'>('captions')
  const captions = mode === 'captions'
  return <>
    <label htmlFor={id + '-mode'}>Transcript source</label>
    <select id={id + '-mode'} value={mode} disabled={disabled} onChange={(event) => {
      setMode(event.target.value === 'audio' ? 'audio' : 'captions')
      onFile(undefined)
    }}>
      <option value="captions">Captions</option>
      <option value="audio" disabled={!transcriptionAvailable}>Transcribe original audio</option>
    </select>
    <label htmlFor={id}>{captions ? 'Authorized VTT or SRT captions' : 'Original lecture audio'}</label>
    <input key={mode} id={id} type="file" accept={captions ? '.vtt,.srt' : '.wav,.m4a,.mp3,.webm'}
      required={!captions || !allowCaptionImport} disabled={disabled} aria-describedby={id + '-help'}
      onChange={(event) => onFile(event.target.files?.[0])} />
    <p id={id + '-help'} className="practice-note">{captions
      ? (transcriptionAvailable ? 'Use authorized captions up to 2 MB, or transcribe the original audio.'
        : 'Use authorized captions up to 2 MB. Automatic transcription is unavailable on this server.')
      : 'Upload audio you have permission to use that matches the full video from 0:00. WAV, M4A, MP3, or WebM · up to 15 minutes'
        + (maxAudioMb ? ' and ' + maxAudioMb + ' MB.' : '.')}</p>
  </>
}


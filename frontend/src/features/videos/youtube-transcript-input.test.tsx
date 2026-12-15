import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { YouTubeTranscriptInput } from './youtube-transcript-input'

afterEach(cleanup)

describe('YouTube transcript input', () => {
  it('clears the previous attachment when switching from captions to audio', async () => {
    const user = userEvent.setup()
    const onFile = vi.fn()
    render(<YouTubeTranscriptInput allowCaptionImport={false} maxAudioMb={80} onFile={onFile} />)

    const caption = new File(['WEBVTT'], 'lecture.vtt', { type: 'text/vtt' })
    const captionInput = screen.getByLabelText<HTMLInputElement>('Authorized VTT or SRT captions')
    expect(captionInput.required).toBe(true)
    await user.upload(captionInput, caption)
    expect(onFile).toHaveBeenLastCalledWith(caption)

    await user.selectOptions(screen.getByLabelText('Transcript source'), 'audio')
    expect(onFile).toHaveBeenLastCalledWith(undefined)
    const audioInput = screen.getByLabelText<HTMLInputElement>('Original lecture audio')
    expect(audioInput.required).toBe(true)
    expect(audioInput.files?.length).toBe(0)
    expect(screen.getByText(/from 0:00/).textContent).toContain('80 MB')
    const audio = new File(['wav fixture'], 'lecture.wav', { type: 'audio/wav' })
    await user.upload(audioInput, audio)
    expect(onFile).toHaveBeenLastCalledWith(audio)
  })

  it('makes imported captions optional for admins while requiring original audio in audio mode', async () => {
    const user = userEvent.setup()
    render(<YouTubeTranscriptInput allowCaptionImport onFile={vi.fn()} />)
    expect(screen.getByLabelText<HTMLInputElement>('Authorized VTT or SRT captions').required).toBe(false)
    await user.selectOptions(screen.getByLabelText('Transcript source'), 'audio')
    expect(screen.getByLabelText<HTMLInputElement>('Original lecture audio').required).toBe(true)
  })
})


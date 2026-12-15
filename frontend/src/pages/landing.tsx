import { useState } from 'react'
import { ArrowDown, ArrowRight, BookOpen, CheckCircle2, Files, ListChecks, Sparkles } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Brand } from '../components/brand'
import { ThemeToggle } from '../components/theme'
import { useSession } from '../features/auth/session'

const studySteps = [
  { title: 'Bring your materials', icon: Files, text: 'Upload a PDF or lecture, or attach a photo of a question.' },
  { title: 'Ask and verify', icon: BookOpen, text: 'Get an explanation in English or Hindi. Open a cited page or jump to a lecture timestamp.' },
  { title: 'Practice what needs work', icon: ListChecks, text: 'Take a quiz, plan your next study session, and review flashcards when they’re due.' },
]

const examples = [
  { name: 'Understand', icon: BookOpen, title: 'Explain osmosis step by step', content: 'Start with a membrane that lets water pass through. Water moves toward the side with more dissolved particles.', detail: 'Next, picture a raisin in a glass of water.' },
  { name: 'Practice', icon: ListChecks, title: 'Try a question about osmosis', content: 'A raisin swells after soaking in water. Which way did the water move?', detail: 'Think about which side had more dissolved particles.' },
  { name: 'Review', icon: Files, title: 'Recall the idea in your own words', content: 'When does water move through a selectively permeable membrane?', detail: 'Say your answer aloud before checking your notes.' },
]

export function Landing() {
  const { user } = useSession()
  const [example, setExample] = useState(0)
  const preview = examples[example]

  return <div className="landing">
    <header className="site-header page-width">
      <Brand />
      <div className="header-actions">
        <ThemeToggle />
        <Link className="button quiet" to={user ? '/app' : '/login'}>{user ? 'Workspace' : 'Sign in'}</Link>
      </div>
    </header>
    <main>
      <section className="hero page-width">
        <div className="hero-copy">
          <h1>Give yourself room to <em>understand.</em></h1>
          <p>A personal study workspace for learning at your pace, in English or हिंदी.</p>
          <div className="hero-actions">
            <Link className="button primary" to={user ? '/app' : '/register'}>{user ? 'Open workspace' : 'Create an account'} <ArrowRight size={18} /></Link>
            <a className="text-link" href="#study-workflow">Explore the workflow <ArrowDown size={16} /></a>
          </div>
        </div>
        <div id="study-workflow" className="hero-demo">
          <div className="preview">
            <div className="preview-label"><Sparkles size={16} /> Study workflow preview</div>
            <div className="preview-controls" role="group" aria-label="Study workflow examples">
              {examples.map(({ name, icon: Icon }, index) =>
                <button key={name} aria-pressed={index === example} onClick={() => setExample(index)}><Icon size={16} />{name}</button>)}
            </div>
            <div className="preview-body" aria-live="polite">
              <p className="preview-question">{preview.title}</p>
              <p>{preview.content}</p>
              <p className="preview-tip"><CheckCircle2 size={17} /> {preview.detail}</p>
            </div>
          </div>
        </div>
      </section>
      <section className="landing-steps page-width" aria-labelledby="study-steps-heading">
        <h2 id="study-steps-heading">How it works</h2>
        <ul>{studySteps.map(({ title, icon: Icon, text }) => <li key={title}>
          <Icon size={23} aria-hidden="true" /><h3>{title}</h3><p>{text}</p>
        </li>)}</ul>
      </section>
      <section className="landing-details page-width" aria-labelledby="faq-heading">
        <h2 id="faq-heading">Before you start</h2>
        <div className="faq">
          <details><summary>Can I ask a question out loud?</summary><p>Voice Tutor can turn a recording into an editable question and read the answer aloud when speech is available. AI features require a configured provider.</p></details>
          <details><summary>Which languages can I choose?</summary><p>You can choose English or Hindi as your preferred tutor language in your profile.</p></details>
        </div>
      </section>
    </main>
    <footer className="site-footer page-width"><span>AI Smart Learning Tutor</span><Link to={user ? '/app' : '/login'}>{user ? 'Workspace' : 'Sign in'}</Link></footer>
  </div>
}

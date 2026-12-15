import { lazy, StrictMode, Suspense } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { ThemeProvider } from './components/theme'
import { AuthPage } from './features/auth/auth-page'
import { SessionProvider } from './features/auth/session'
import { Landing } from './pages/landing'
import { Workspace } from './pages/workspace'
import './styles.css'

const SettingsPage = lazy(() => import('./pages/settings'))
const Admin = lazy(() => import('./features/admin/admin'))
const Coding = lazy(() => import('./features/coding/coding'))
const VideoLearning = lazy(() => import('./features/videos/video'))
const Voice = lazy(() => import('./features/voice/voice'))
const Roadmap = lazy(() => import('./features/roadmap/roadmap'))
const Flashcards = lazy(() => import('./features/flashcards/flashcards'))
const Dashboard = lazy(() => import('./features/learning/dashboard'))
const LearningAnalytics = lazy(() => import('./features/learning/analytics'))
const QuizPractice = lazy(() => import('./features/quizzes/quizzes'))
const Tutor = lazy(() => import('./features/tutor/tutor'))
const DocumentStudio = lazy(() => import('./features/documents/studio'))
const queryClient = new QueryClient()
createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ThemeProvider>
      <BrowserRouter>
        <QueryClientProvider client={queryClient}>
          <SessionProvider>
            <Routes>
              <Route path="/" element={<Landing />} />
              <Route path="/login" element={<AuthPage key="login" mode="login" />} />
              <Route path="/register" element={<AuthPage key="register" mode="register" />} />
              <Route path="/forgot-password" element={<AuthPage key="forgot" mode="forgot" />} />
              <Route path="/reset-password" element={<AuthPage key="reset" mode="reset" />} />
              <Route path="/app" element={<Workspace />}>
                <Route index element={<Suspense fallback={<div className="center-state" role="status">Opening your dashboard…</div>}><Dashboard /></Suspense>} />
                <Route path="videos" element={<Suspense fallback={<div className="center-state" role="status">Opening videos…</div>}><VideoLearning /></Suspense>} />
                <Route path="coding" element={<Suspense fallback={<div className="center-state" role="status">Opening Coding Tutor…</div>}><Coding /></Suspense>} />
                <Route path="voice" element={<Suspense fallback={<div className="center-state" role="status">Opening Voice Tutor…</div>}><Voice /></Suspense>} />
                <Route path="roadmap" element={<Suspense fallback={<div className="center-state" role="status">Opening your roadmap…</div>}><Roadmap /></Suspense>} />
                <Route path="flashcards" element={<Suspense fallback={<div className="center-state" role="status">Opening your flashcards…</div>}><Flashcards /></Suspense>} />
                <Route path="admin" element={<Suspense fallback={<div className="center-state" role="status">Opening administration…</div>}><Admin /></Suspense>} />
                <Route path="analytics" element={<Suspense fallback={<div className="center-state" role="status">Opening your analytics…</div>}><LearningAnalytics /></Suspense>} />
                <Route path="quizzes" element={<Suspense fallback={<div className="center-state" role="status">Opening your quizzes…</div>}><QuizPractice /></Suspense>} />
                <Route path="tutor" element={<Suspense fallback={<div className="center-state" role="status">Opening your tutor…</div>}><Tutor /></Suspense>} />
                <Route path="documents" element={<Suspense fallback={<div className="center-state" role="status">Opening your documents…</div>}><DocumentStudio /></Suspense>} />
                <Route path="settings" element={<Suspense fallback={<div className="center-state" role="status">Opening settings…</div>}><SettingsPage /></Suspense>} />
              </Route>
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </SessionProvider>
        </QueryClientProvider>
      </BrowserRouter>
    </ThemeProvider>
  </StrictMode>,
)

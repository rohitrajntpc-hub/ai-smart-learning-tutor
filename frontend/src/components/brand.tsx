import { BookOpenText } from 'lucide-react'
import { Link } from 'react-router-dom'

export function Brand({ to = '/' }: { to?: string }) {
  return <Link to={to} className="brand">
    <span className="brand-icon"><BookOpenText size={20} /></span>
    <span>Smart Tutor<small>AI SMART LEARNING TUTOR</small></span>
  </Link>
}

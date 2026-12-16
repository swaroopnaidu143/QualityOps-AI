import { Moon, Sun } from 'lucide-react'
import { useTheme } from '../../hooks/theme'
import { Button } from '../ui'

export function ThemeToggle() {
  const { dark, toggle } = useTheme()
  return <Button variant="ghost" className="icon-button" onClick={toggle} aria-label={dark ? 'Use light theme' : 'Use dark theme'}
    title={dark ? 'Use light theme' : 'Use dark theme'}>{dark ? <Sun size={18} /> : <Moon size={18} />}</Button>
}

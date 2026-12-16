import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'

export const ThemeContext = createContext({ dark: false, toggle: () => {} })

export function useTheme() { return useContext(ThemeContext) }

export function useThemeController() {
  const [dark, setDark] = useState(() => localStorage.getItem('qualityops-theme') === 'dark')
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? 'dark' : 'light'
    localStorage.setItem('qualityops-theme', dark ? 'dark' : 'light')
  }, [dark])
  return { dark, toggle: () => setDark((value) => !value) }
}

export type { ReactNode }

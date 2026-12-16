import { lazy, Suspense, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { QueryClientProvider } from '@tanstack/react-query'
import { Check, X } from 'lucide-react'
import '@fontsource-variable/inter'
import './styles/index.css'
import './styles/workspace-modules.css'
import Landing from './pages/Landing'
import Login from './pages/Login'
import { LoadingSkeleton } from './components/ui'
import { useAuth } from './hooks/useAuth'
import { ThemeContext, useThemeController } from './hooks/theme'
import { ToastContext } from './hooks/toasts'
import { auth } from './services/auth'
import { queryClient } from './services/query'

const modules = () => import('./pages/WorkspaceModules')
const TestCases = lazy(() => modules().then((mod) => ({ default: mod.TestCases })))
const TestSuites = lazy(() => modules().then((mod) => ({ default: mod.TestSuites })))
const TestPlans = lazy(() => modules().then((mod) => ({ default: mod.TestPlans })))
const Executions = lazy(() => modules().then((mod) => ({ default: mod.Executions })))
const Defects = lazy(() => modules().then((mod) => ({ default: mod.Defects })))
const DataQuality = lazy(() => modules().then((mod) => ({ default: mod.DataQuality })))
const Administration = lazy(() => modules().then((mod) => ({ default: mod.Administration })))
const ops = () => import('./features/workspace/Operations')
const Projects = lazy(() => ops().then((mod) => ({ default: mod.Projects })))
const AITesting = lazy(() => ops().then((mod) => ({ default: mod.AIWorkspace })))
const AIAnalysis = lazy(() => ops().then((mod) => ({ default: () => <mod.AIWorkspace analysis /> })))
const Performance = lazy(() => ops().then((mod) => ({ default: mod.Performance })))
const Monitoring = lazy(() => ops().then((mod) => ({ default: mod.Monitoring })))
const Reports = lazy(() => ops().then((mod) => ({ default: mod.Reports })))
const Dashboard = lazy(() => import('./pages/Dashboard'))

function Gate() {
  const { phase } = useAuth()
  if (phase === 'loading') return <div className="route-loading"><LoadingSkeleton /></div>
  return phase === 'authenticated' ? <Dashboard /> : <Navigate to="/login" replace />
}

function App() {
  const [notice, setNotice] = useState('')
  const theme = useThemeController()
  useEffect(() => { void auth.restore() }, [])
  useEffect(() => {
    if (!notice) return
    const timeout = window.setTimeout(() => setNotice(''), 4000)
    return () => window.clearTimeout(timeout)
  }, [notice])
  return <ThemeContext.Provider value={theme}><ToastContext.Provider value={setNotice}>
    <Suspense fallback={<div className="route-loading"><LoadingSkeleton /></div>}>
      <Routes><Route path="/" element={<Landing />} /><Route path="/login" element={<Login />} />
        <Route path="/dashboard" element={<Gate />}>
          <Route path="projects" element={<Projects />} />
          <Route path="ai-testing" element={<AITesting />} />
          <Route path="ai-analysis" element={<AIAnalysis />} />
          <Route path="performance" element={<Performance />} />
          <Route path="monitoring" element={<Monitoring />} />
          <Route path="reports" element={<Reports />} />
          <Route path="test-cases" element={<TestCases />} />
          <Route path="test-suites" element={<TestSuites />} />
          <Route path="test-plans" element={<TestPlans />} />
          <Route path="executions" element={<Executions />} />
          <Route path="defects" element={<Defects />} />
          <Route path="data-quality" element={<DataQuality />} />
          <Route path="administration" element={<Administration />} />
          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Route><Route path="*" element={<Navigate to="/" replace />} /></Routes>
    </Suspense>
    {notice && <div className="toast" role="status"><Check size={16} />{notice}<button onClick={() => setNotice('')} aria-label="Dismiss notification"><X size={16} /></button></div>}
  </ToastContext.Provider></ThemeContext.Provider>
}

createRoot(document.getElementById('root')!).render(
  <QueryClientProvider client={queryClient}><BrowserRouter><App /></BrowserRouter></QueryClientProvider>,
)

import { Boxes, FileBarChart, GaugeCircle, Lightbulb, Server, Sparkles, Activity, ArrowLeftToLine, Bug, CalendarDays, Database, Files, ListChecks, Shield, ArrowRightToLine, Gauge, LayoutDashboard, LogOut, X } from 'lucide-react'
import { NavLink } from 'react-router-dom'
import { Brand } from './Brand'
import type { Profile } from '../../types/api'

const routes = [
  ['', 'Overview', LayoutDashboard],
  ['/projects', 'Projects', Boxes],
  ['/test-cases', 'Test Cases', ListChecks],
  ['/test-suites', 'Test Suites', Files],
  ['/test-plans', 'Test Plans', CalendarDays],
  ['/executions', 'Executions', Activity],
  ['/defects', 'Defects', Bug],
  ['/data-quality', 'Data Quality', Database],
  ['/ai-testing', 'AI Testing', Sparkles],
  ['/ai-analysis', 'AI Failure Analysis', Lightbulb],
  ['/performance', 'Performance', GaugeCircle],
  ['/monitoring', 'Infrastructure Monitoring', Server],
  ['/reports', 'Reports', FileBarChart],
  ['/administration', 'Administration', Shield],
] as const

export function Sidebar({ collapsed, mobile, toggle, close, profile, exit, busy }:
  { collapsed: boolean; mobile: boolean; toggle: () => void; close: () => void;
    profile: Profile; exit: () => void; busy: boolean }) {
  const contents = <>
    <div className="sidebar-brand"><Brand compact={collapsed && !mobile} />
      {mobile && <button className="sidebar-icon mobile-close" aria-label="Close navigation" onClick={close}><X size={20} /></button>}</div>
    <div className="sidebar-context"><span className="workspace-icon"><Gauge size={17} /></span>
      <div><strong>{profile.is_demo ? 'Demo Workspace' : 'Quality workspace'}</strong><small>{profile.is_demo ? 'Read-only access' : `${profile.role.toLowerCase()} access`}</small></div></div>
    <nav aria-label="Workspace"><p className="nav-label">Workspace</p>
      {routes.filter(([path]) => {
        if (path === '/administration') return !profile.is_demo && profile.role === 'ADMIN'
        if (path === '/monitoring') return !profile.is_demo && profile.role !== 'VIEWER'
        return true
      })
        .map(([path, label, Icon]) => <NavLink key={path} end={!path} to={'/dashboard' + path} aria-label={label}
          title={collapsed ? label : undefined} onClick={close}><Icon size={17} /><span>{label}</span></NavLink>)}</nav>
    <div className="sidebar-foot">
      {profile.is_demo && <button aria-label="Exit Demo" disabled={busy} onClick={exit}><LogOut size={17} /><span>Exit Demo</span></button>}
      <button className="desktop-collapse" aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'} onClick={toggle}>
        {collapsed ? <ArrowRightToLine size={17} /> : <ArrowLeftToLine size={17} />}<span>Collapse sidebar</span></button>
    </div></>
  if (mobile) return <div className="sidebar mobile-sidebar">{contents}</div>
  return <aside className={`sidebar desktop-sidebar ${collapsed ? 'collapsed' : ''}`}>{contents}</aside>
}

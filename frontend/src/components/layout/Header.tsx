import { ChevronDown, LogOut, Menu, RefreshCw } from 'lucide-react'
import { Button } from '../ui'
import { ThemeToggle } from './ThemeToggle'
import type { Profile, Project } from '../../types/api'

export function Header({ profile, projects, project, selectProject, openNavigation, refresh, refreshing, logout, leaving }:
  { profile: Profile; projects: Project[]; project: string; selectProject: (id: string) => void;
    openNavigation: () => void; refresh: () => void; refreshing: boolean; logout: () => void; leaving: boolean }) {
  const initials = profile.full_name.trim().split(/\s+/).slice(0, 2).map((word) => word[0]).join('')
  return <header className="workspace-header">
    <div className="header-left"><Button variant="ghost" className="icon-button mobile-open" onClick={openNavigation} aria-label="Open navigation"><Menu size={20} /></Button>
      <div className="project-picker"><label htmlFor="project">Project</label><select id="project" value={project} onChange={(event) => selectProject(event.target.value)}>
        {!profile.is_demo && <option value="">All projects</option>}
        {profile.is_demo && !projects.length && <option value="">Demo project</option>}
        {projects.map((item) => <option value={item.id} key={item.id}>{item.name}</option>)}</select></div></div>
    <div className="header-actions"><Button variant="ghost" className="icon-button" onClick={refresh} disabled={refreshing}
      aria-label="Refresh dashboard" title="Refresh dashboard"><RefreshCw className={refreshing ? 'animate-spin' : ''} size={17} /></Button>
      <ThemeToggle /><details className="profile-menu"><summary aria-label="User profile"><span className="avatar">{initials}</span>
        <span className="profile-name">{profile.full_name}</span><ChevronDown className="profile-arrow" aria-hidden size={14} /></summary>
        <div className="profile-popover"><strong>{profile.full_name}</strong><p>{profile.email ?? 'Read-only demo guest'}</p>
          <p className="role-label">{profile.role}</p><Button variant="ghost" disabled={leaving} onClick={logout}><LogOut size={16} />{profile.is_demo ? 'Exit Demo' : 'Sign out'}</Button></div>
      </details></div>
  </header>
}

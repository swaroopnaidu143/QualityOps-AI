import { Activity, ArrowDown, ArrowDownRight, ArrowRight, Bug, Check, ChevronRight, CirclePlay, Code2,
  Database, GitBranch, Layers3, ListChecks, Monitor, ShieldCheck, Workflow } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Brand } from '../components/layout/Brand'
import { DemoButton } from '../features/auth/DemoButton'
import { AchievementsSection } from '../features/workspace/Achievements'
import { publicRepository } from '../utils/format'

const features = [
  { Icon: Code2, label: 'API automation', body: 'Validate response contracts and business rules against a controlled application.' },
  { Icon: Monitor, label: 'Browser automation', body: 'Run real Chromium journeys and capture evidence for failed interactions.' },
  { Icon: Database, label: 'Database quality', body: 'Check reconciliation, missing values, duplicate candidates and operational data integrity.' },
  { Icon: Workflow, label: 'Background execution', body: 'Queue approved test runners and track execution, cancellation and recovery.' },
  { Icon: Bug, label: 'Defect management', body: 'Turn assertion failures into defects, group repeat occurrences and preserve history.' },
]

function Preview() {
  return <figure className="product-preview" aria-label="Illustration of the QualityOps workspace">
    <div className="preview-frame"><div className="preview-chrome"><div className="window-dots"><i /><i /><i /></div>
      <span>QUALITYOPS WORKSPACE</span><ShieldCheck size={15} /></div>
      <div className="preview-body"><aside aria-hidden><Activity size={19} /><Layers3 size={17} /><ListChecks size={17} /><Bug size={17} /></aside>
        <div className="preview-content">
          <div className="preview-heading"><div><span>WORKSPACE OVERVIEW</span><strong>Quality at a glance</strong></div><span className="preview-live"><i />Product preview</span></div>
          <div className="preview-channels">
            <div><Code2 size={17} /><span>API</span></div><div><Monitor size={17} /><span>Browser</span></div><div><Database size={17} /><span>Data quality</span></div>
          </div>
          <div className="preview-flow"><div><Workflow size={17} /><span><strong>Execution queue</strong><small>Approved test runners</small></span><ChevronRight size={15} /></div>
            <div><ListChecks size={17} /><span><strong>Results and evidence</strong><small>One record per scenario</small></span><ChevronRight size={15} /></div>
            <div><Bug size={17} /><span><strong>Defect tracking</strong><small>Grouped assertion failures</small></span><ChevronRight size={15} /></div></div>
        </div></div></div>
    <figcaption><span><span className="signal-dot" /> Controlled QualityShop environment</span><span>WORKSPACE PREVIEW</span></figcaption>
  </figure>
}

export default function Landing() {
  const repo = publicRepository(import.meta.env.VITE_GITHUB_URL)
  return <div className="landing">
    <a href="#main" className="skip-link">Skip to content</a>
    <header className="landing-header"><div className="landing-wrap landing-nav"><Brand />
      <nav aria-label="Main navigation"><a href="#platform">Platform</a><a href="#architecture">Architecture</a></nav>
      <Link className="button secondary" to="/login">Sign In <ArrowRight size={16} /></Link></div></header>
    <main id="main">
      <section className="landing-hero"><div className="landing-wrap hero-grid">
        <div className="hero-copy"><p className="eyebrow"><span /> SOFTWARE QUALITY ENGINEERING</p>
          <h1>Automate testing.<br />Detect defects.<br /><em>Improve software reliability.</em></h1>
          <p className="hero-description">Run API, browser, and database checks in one workspace. Follow each execution from its first assertion to the defect it uncovers.</p>
          <div className="hero-actions"><DemoButton /><Link to="/login" className="button secondary">Sign In</Link>
            {repo && <a className="button ghost" href={repo} target="_blank" rel="noreferrer"><GitBranch size={16} />View GitHub</a>}</div>
          <div className="hero-assurance"><ShieldCheck size={15} /> No account required <span /> Read-only demo</div>
        </div>
        <Preview />
      </div><div className="landing-wrap hero-bottom"><a href="#platform"><ArrowDown size={15} /> Explore the platform</a></div></section>
      <AchievementsSection />
      <section className="landing-section landing-wrap" id="platform">
        <p className="eyebrow"><span /> PLATFORM CAPABILITIES</p><h2>From test coverage to defect evidence.</h2>
        <p className="section-intro">A connected workflow for checking behavior, investigating failures, and reviewing quality across a release.</p>
        <div className="feature-grid">{features.map(({ Icon, label, body }) => <article key={label}>
          <span className="feature-icon"><Icon size={21} /></span><h3>{label}</h3><p>{body}</p>
        </article>)}</div>
      </section>
      <section className="architecture" id="architecture"><div className="landing-wrap landing-section">
        <p className="eyebrow"><span /> ARCHITECTURE</p><h2>How a test becomes a tracked result.</h2>
        <div className="architecture-flow">
          <div><CirclePlay size={24} /><h3>Submit</h3><p>FastAPI authorizes a predefined execution.</p></div>
          <ArrowRight className="flow-arrow" size={21} />
          <div><Workflow size={24} /><h3>Execute</h3><p>Celery workers consume jobs from Redis and run checks.</p></div>
          <ArrowRight className="flow-arrow" size={21} />
          <div><Check size={24} /><h3>Review</h3><p>PostgreSQL stores outcomes, defect history, and evidence references.</p></div>
        </div>
        <div className="stack-list" aria-label="Technology stack">{['React & TypeScript', 'FastAPI', 'PostgreSQL', 'Redis & Celery', 'Playwright', 'HTTPX'].map((item) => <span key={item}>{item}</span>)}</div>
      </div></section>
    </main>
    <footer className="landing-wrap landing-footer"><Brand /><span>Quality engineering, from execution to evidence.</span><a href="#architecture">Architecture <ArrowDownRight size={15} /></a></footer>
  </div>
}

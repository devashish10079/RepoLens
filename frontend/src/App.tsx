import { lazy, Suspense, useEffect, useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import Markdown from 'react-markdown'
import {
  Activity, ArrowDownToLine, ArrowRight, ArrowUpRight, BookOpen, Braces,
  ChevronRight, Circle, CircleCheck, Code2, FileCode2, FileText, FolderGit2,
  GitBranch, GitPullRequest, Github, Layers3, LayoutDashboard, Link2, LoaderCircle,
  MessageSquare, Network, Plus, Search, Send, Sparkles, UserRound, X,
} from 'lucide-react'
import { ApiError, fileQuery, request } from './api'
import type { Answer, Diagram, Pull, Repository, Review, SkipReason, Source, SourceFile } from './api'
import { Button } from './components/button'
import { groupFiles, reviewCoverage } from './workspace'

const Editor = lazy(() => import('./Editor'))
const Architecture = lazy(() => import('./Architecture'))

const views = [
  { key: 'overview', label: 'Overview', icon: LayoutDashboard },
  { key: 'explorer', label: 'Code explorer', icon: Code2 },
  { key: 'chat', label: 'Ask RepoLens', icon: MessageSquare },
  { key: 'review', label: 'Pull requests', icon: GitPullRequest },
  { key: 'docs', label: 'Documentation', icon: BookOpen },
] as const

type View = typeof views[number]['key']
type OpenFile = { path: string; line: number }
const suggestions = ['Where are projects validated?', 'How are project records stored?', 'Where is the health endpoint?']

function errorText(error: unknown) {
  return error instanceof Error ? error.message : 'Something went wrong. Try again.'
}

function Logo() {
  return <div className="brand"><div className="brand-mark"><Layers3 size={21} /></div><div>Repo<span>Lens</span></div></div>
}

function Notice({ children }: { children: ReactNode }) {
  return <p className="notice" role="alert">{children}</p>
}

function Loading({ children = 'Loading…' }: { children?: ReactNode }) {
  return <p className="loading" role="status"><LoaderCircle size={16} className="spin" />{children}</p>
}

function isDemoLink() {
  return new URLSearchParams(window.location.search).get('demo') === '1'
}

function App() {
  const [repository, setRepository] = useState<Repository | null>(null)
  const [value, setValue] = useState('')
  const [busy, setBusy] = useState(isDemoLink)
  const [connectOpen, setConnectOpen] = useState(false)
  const [error, setError] = useState('')
  const [view, setView] = useState<View>(() => {
    const requested = new URLSearchParams(window.location.search).get('view')
    return (isDemoLink() && views.find(item => item.key === requested)?.key) || 'overview'
  })

  useEffect(() => {
    const controller = new AbortController()
    if (isDemoLink()) {
      request<Repository>('/demo', { post: true, signal: controller.signal })
        .then(sample => { if (!controller.signal.aborted) setRepository(sample) })
        .catch(err => { if (!controller.signal.aborted) setError(errorText(err)) })
        .finally(() => { if (!controller.signal.aborted) setBusy(false) })
      return () => controller.abort()
    }

    const id = localStorage.getItem('repolens.snapshot')
    if (!id) return
    request<Repository>(`/repositories/${id}`, { signal: controller.signal })
      .then(saved => {
        if (!controller.signal.aborted && localStorage.getItem('repolens.snapshot') === id) setRepository(saved)
      })
      .catch(err => {
        if (!controller.signal.aborted && err instanceof ApiError && err.status === 404
            && localStorage.getItem('repolens.snapshot') === id) {
          localStorage.removeItem('repolens.snapshot')
        }
      })
    return () => controller.abort()
  }, [])

  async function connect(sample: boolean) {
    setError('')
    setBusy(true)
    try {
      const next = await request<Repository>(sample ? '/demo' : '/repositories', {
        post: true,
        body: sample ? undefined : {
          repository: value.trim(),
          previous_snapshot_id: localStorage.getItem('repolens.snapshot'),
        },
      })
      if (!sample || !isDemoLink()) localStorage.setItem('repolens.snapshot', next.id)
      if (!sample && isDemoLink()) {
        const url = new URL(window.location.href)
        url.searchParams.delete('demo')
        url.searchParams.delete('view')
        window.history.replaceState(window.history.state, '', url)
      }
      setRepository(next)
      setView('overview')
      setConnectOpen(false)
    } catch (err) { setError(errorText(err)) }
    finally { setBusy(false) }
  }

  function showConnect() {
    setValue('')
    setError('')
    setConnectOpen(true)
  }

  const currentView = views.find(item => item.key === view)!
  return <div className="shell">
    <aside className="sidebar">
      <div className="sidebar-top"><Logo /></div>
      <div className="sidebar-content">
        <p className="eyebrow nav-label">Workspace</p>
        <nav aria-label="Workspace">
          {views.map(({ key, label, icon: Icon }) => <button key={key} className={view === key ? 'nav-item active' : 'nav-item'}
            disabled={!repository && key !== 'overview'} aria-current={view === key ? 'page' : undefined} onClick={() => setView(key)}>
            <Icon size={17} /><span>{label}</span>{view === key && <span className="nav-dot" />}
          </button>)}
        </nav>
        <div className="sidebar-rule" />
        <p className="eyebrow nav-label">Repository</p>
        {repository && <div className="side-repo"><div className="side-icon"><FolderGit2 size={16} /></div>
          <div><strong>{repository.name.split('/').at(-1)}</strong><span>{repository.name.split('/')[0]}</span></div></div>}
        <Button variant="ghost" onClick={showConnect} aria-label="Connect repository" className="sidebar-connect"><Plus size={16} /> Connect repository</Button>
      </div>
      <div className="sidebar-footer"><div className="side-icon"><Github size={16} /></div><div><strong>GitHub integration</strong><span>Read-only access</span></div></div>
    </aside>
    <div className="main-shell">
      <header className="topbar">
        <div className="breadcrumbs"><span>Workspace</span><ChevronRight size={14} /><strong>{repository ? currentView.label : 'Connect repository'}</strong></div>
        <div className="top-actions">
          {repository?.demo && <span className="badge neutral"><Circle size={7} fill="currentColor" /> Sample workspace</span>}
          {repository && <Button onClick={showConnect} aria-label="Connect repo"><Link2 size={15} /> <span>Connect repo</span></Button>}
        </div>
      </header>
      <main className="main-content">
        {(!repository || connectOpen) && <section className={repository ? 'connect-drawer panel' : 'connect-landing panel'} aria-label="Connect a repository">
          {repository && <button className="icon-button close" aria-label="Close connection form" disabled={busy} onClick={() => setConnectOpen(false)}><X size={19} /></button>}
          <div className="action-icon"><Github size={24} /></div>
          <h1>Connect a GitHub repository</h1>
          <p className="muted">Index a public repository to explore its source, understand its architecture, and review pull requests.</p>
          <form className="connect-form" onSubmit={(event: FormEvent) => { event.preventDefault(); void connect(false) }}>
            <label className="sr-only" htmlFor="repository-url">GitHub repository URL</label>
            <input id="repository-url" placeholder="https://github.com/owner/repository" value={value}
              required maxLength={220} onChange={event => setValue(event.target.value)} />
            <Button variant="primary" disabled={busy || !value.trim()} type="submit">Index repository <ArrowRight size={16} /></Button>
          </form>
          <Button variant="ghost" disabled={busy} onClick={() => connect(true)}><Sparkles size={16} /> Try sample repository</Button>
          {busy && <Loading>Indexing repository…</Loading>}
          {error && <Notice>{error}</Notice>}
        </section>}
        {repository && <Workspace key={repository.id} repo={repository} view={view} setView={setView} />}
      </main>
    </div>
  </div>
}

function Workspace({ repo, view, setView }: { repo: Repository; view: View; setView: (view: View) => void }) {
  const [openFile, setOpenFile] = useState<OpenFile>({ path: repo.files[0]?.path ?? '', line: 1 })
  const root = `/repositories/${repo.id}`
  const fileNames = repo.files.map(item => item.path)

  function open(path: string, line = 1) {
    setOpenFile({ path, line })
    setView('explorer')
  }

  return <>
    {repo.refresh_deferred && <p className="info-strip" role="status">
      GitHub rate-limited this refresh. You’re viewing the saved snapshot at commit {repo.sha.slice(0, 7)}.
    </p>}
    {repo.truncated && <p className="info-strip">
      {repo.coverage?.tree_truncated ? 'GitHub returned an incomplete file tree. This index covers only the files GitHub listed.'
        : repo.coverage ? `This snapshot uses a ${repo.coverage.limit}-file budget. See Index coverage in Overview for exclusions.`
          : 'This snapshot is partial. Reconnect the repository to see index coverage.'}
    </p>}
    {view === 'overview' && <Overview repo={repo} root={root} setView={setView} open={open} />}
    {view === 'explorer' && <Explorer repo={repo} root={root} selected={openFile} open={open} />}
    <div hidden={view !== 'chat'}><Chat repo={repo} root={root} open={open} /></div>
    <div hidden={view !== 'review'}><Reviews repo={repo} root={root} active={view === 'review'} open={open} /></div>
    <div hidden={view !== 'docs'}><Documentation repo={repo} root={root} open={open} /></div>
    {!fileNames.length && view === 'overview' && <p className="info-strip">No supported text files were found in this snapshot.</p>}
  </>
}

function Overview({ repo, root, setView, open }: { repo: Repository; root: string; setView: (view: View) => void; open: (path: string) => void }) {
  const [architecture, setArchitecture] = useState<Diagram | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    request<Diagram>(`${root}/architecture`, { signal: controller.signal }).then(setArchitecture)
      .catch(err => { if (!controller.signal.aborted) setError(errorText(err)) })
    return () => controller.abort()
  }, [root])

  const cards = [
    { label: 'Indexed files', value: repo.files.length, detail: 'Source and documentation' },
    { label: 'Source chunks', value: repo.chunks, detail: 'Searchable code and text' },
    { label: 'Source groups', value: architecture ? Object.keys(architecture.groups).length : '—', detail: 'Grouped by repository path' },
  ]

  return <div className="view">
    <div className="page-heading"><div><h1>Repository overview</h1><p>Explore the indexed source, architecture, and pull requests.</p></div></div>
    <section className="repo-hero panel">
      <div className="hero-copy">
        <div className="hero-meta"><Github size={17} /><span>GitHub repository</span><span className="badge success"><Circle size={6} fill="currentColor" /> Indexed</span></div>
        <h2>{repo.name}</h2><p>{repo.description || 'Public GitHub source snapshot.'}</p>
        <div className="hero-actions">
          <Button variant="primary" onClick={() => setView('chat')}><Sparkles size={16} /> Ask RepoLens <ArrowRight size={15} /></Button>
          <Button onClick={() => setView('explorer')}><Code2 size={16} /> Browse code</Button>
        </div>
      </div>
      <dl className="snapshot-ref">
        <div><dt><GitBranch size={16} /> Default branch</dt><dd>{repo.branch}</dd></div>
        <div><dt><Braces size={16} /> Indexed commit</dt><dd>{repo.url ? <a className="text-link" href={`${repo.url}/commit/${repo.sha}`} target="_blank" rel="noreferrer">{repo.sha.slice(0, 7)} <ArrowUpRight size={14} /></a> : repo.sha.slice(0, 7)}</dd></div>
      </dl>
    </section>
    <div className="stats-grid">
      {cards.map(({ label, value, detail }) => <div className="stat panel" key={label}>
        <p>{label}</p><strong>{value}</strong><small>{detail}</small>
      </div>)}
    </div>
    {repo.coverage && <IndexCoverage coverage={repo.coverage} />}
    <div className="overview-grid">
      <section className="panel architecture-panel"><div className="panel-heading"><div className="action-icon"><Network size={18} /></div><div><h2>Architecture</h2><p>Source groups and Python import dependencies</p></div></div>
        {error ? <Notice>{error}</Notice> : architecture ? <>
          <Suspense fallback={<Loading>Rendering diagram…</Loading>}><Architecture diagram={architecture.diagram} /></Suspense>
          {Object.keys(architecture.groups).length > 0 && <div className="architecture-summary">
            {Object.keys(architecture.groups).length} source groups <span>·</span> {architecture.connections} import connections
          </div>}
        </> : <Loading>Reading architecture…</Loading>}
      </section>
      <section className="panel indexed-panel"><div className="panel-heading"><div className="action-icon blue"><FolderGit2 size={18} /></div>
        <div><h2>Indexed files</h2><p>Browse this snapshot</p></div></div>
        <div className="indexed-list">{repo.files.slice(0, 6).map(file => <button key={file.path} onClick={() => open(file.path)}>
          <FileText size={15} /><span>{file.path}</span><ChevronRight size={15} />
        </button>)}</div>
        <Button variant="ghost" onClick={() => setView('explorer')}>Open code explorer <ArrowRight size={15} /></Button>
      </section>
    </div>
  </div>
}

const skipLabels: Record<SkipReason, string> = {
  file_limit: 'Outside the file budget',
  excluded: 'Unsupported file type or excluded path',
  too_large: 'Over the 48 KB file limit',
  non_regular: 'Symlink, submodule, or other non-regular file',
  empty: 'Empty file',
  unreadable: 'Binary or invalid UTF-8',
}

function IndexCoverage({ coverage }: { coverage: NonNullable<Repository['coverage']> }) {
  const groups = (Object.keys(skipLabels) as SkipReason[]).flatMap(reason => {
    const group = coverage.skipped[reason]
    return group ? [{ label: skipLabels[reason], ...group }] : []
  })
  const skipped = groups.reduce((total, group) => total + group.count, 0)

  return <details className="panel index-coverage">
    <summary>Index coverage <span>{skipped} files skipped</span></summary>
    <p>RepoLens prioritizes entry points, source files, and tests within a {coverage.limit}-file budget.</p>
    {coverage.tree_truncated && <p>Counts cover only the files GitHub listed.</p>}
    {groups.length > 0 && <dl>{groups.map(({ label, count, examples }) => <div key={label}>
      <dt>{label} <strong>{count}</strong></dt>
      <dd>{count > examples.length && 'Examples: '}{examples.join(', ')}</dd>
    </div>)}</dl>}
  </details>
}

function Explorer({ repo, root, selected, open }: { repo: Repository; root: string; selected: OpenFile; open: (path: string) => void }) {
  const [query, setQuery] = useState('')
  const [file, setFile] = useState<SourceFile | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!selected.path) return
    const controller = new AbortController()
    setError('')
    request<SourceFile>(root + fileQuery(selected.path), { signal: controller.signal }).then(setFile)
      .catch(err => { if (!controller.signal.aborted) setError(errorText(err)) })
    return () => controller.abort()
  }, [root, selected.path])

  const groups = groupFiles(repo.files, query)
  const current = file?.path === selected.path ? file : null

  return <div className="view">
    <div className="page-heading"><div><h1>Code explorer</h1><p>Read the repository at commit {repo.sha.slice(0, 7)}.</p></div></div>
    <div className="explorer panel">
      <section className="file-tree"><div className="panel-heading"><h2>Files</h2><span className="badge neutral">{repo.files.length}</span></div>
        <label className="search-field"><Search size={15} /><input value={query} aria-label="Filter files" placeholder="Filter files" onChange={event => setQuery(event.target.value)} /></label>
        {!groups.length && <p className="muted">No matching files.</p>}
        {groups.map(([group, files]) => <div className="tree-group" key={group}>
          <p><FolderGit2 size={14} /> {group}</p>
          {files.map(item => <button key={item.path} aria-pressed={selected.path === item.path} onClick={() => open(item.path)}>
            <FileCode2 size={15} /><span>{item.path.split('/').at(-1)}</span>
          </button>)}
        </div>)}
      </section>
      <section className="file-view">
        <div className="panel-heading"><Braces size={17} /><h2>{selected.path || 'Source'}</h2>
          {current?.url && <a className="text-link" href={current.url} target="_blank" rel="noreferrer">GitHub <ArrowUpRight size={14} /></a>}</div>
        {error ? <Notice>{error}</Notice> : current ? <Suspense fallback={<Loading>Starting editor…</Loading>}>
          <Editor file={current} line={selected.line} />
        </Suspense> : selected.path ? <Loading>Loading source…</Loading> : <p className="muted empty">No indexed files.</p>}
      </section>
    </div>
  </div>
}

function Sources({ sources, open }: { sources: Source[]; open: (path: string, line?: number) => void }) {
  if (!sources.length) return null
  return <div className="sources"><h3>Sources</h3>{sources.map((source, index) => <div className="source-row" key={`${source.path}:${source.start}`}>
    <button onClick={() => open(source.path, source.start)}><span className="citation">{index + 1}</span>
      <FileCode2 size={15} /><span>{source.path}</span><small>L{source.start}–{source.end}</small><ChevronRight size={14} /></button>
    {source.url && <a aria-label={`Open ${source.path} on GitHub`} href={source.url} target="_blank" rel="noreferrer"><ArrowUpRight size={15} /></a>}
  </div>)}</div>
}

type Exchange = { question: string; response: Answer | null; error?: string }

function Chat({ repo, root, open }: { repo: Repository; root: string; open: (path: string, line?: number) => void }) {
  const [history, setHistory] = useState<Exchange[]>([])
  const [question, setQuestion] = useState('')
  const [busy, setBusy] = useState(false)

  async function ask(text: string) {
    const value = text.trim()
    if (!value || busy) return
    setBusy(true)
    setQuestion('')
    setHistory(items => [...items, { question: value, response: null }])
    try {
      const response = await request<Answer>(`${root}/chat`, { post: true, body: { question: value } })
      setHistory(items => [...items.slice(0, -1), { question: value, response }])
    } catch (err) {
      setHistory(items => [...items.slice(0, -1), { question: value, response: null, error: errorText(err) }])
    } finally { setBusy(false) }
  }

  return <div className="view">
    <div className="page-heading"><div><h1>Ask RepoLens</h1><p>Get answers grounded in the indexed source of {repo.name}.</p></div>
      <span className="badge neutral"><Sparkles size={13} />{repo.generation === 'ai' ? 'AI generation' : 'Local retrieval'}</span>
    </div>
    <section className="panel chat-panel">
      {!history.length ? <div className="chat-empty"><div className="action-icon"><Sparkles size={24} /></div><h2>What would you like to understand?</h2>
        <p>Ask about a route, a file, or how a feature works.</p>
        {repo.demo && <div className="suggestions">{suggestions.map(item => <Button key={item} onClick={() => ask(item)}>{item} <ArrowRight size={14} /></Button>)}</div>}
      </div> : <div className="conversation" aria-live="polite">
        {history.map((item, index) => <div className="exchange" key={index}>
          <div className="question"><UserRound size={16} /><span>{item.question}</span></div>
          <div className="answer"><div className="action-icon"><Sparkles size={17} /></div><div>
            <h2>RepoLens {item.response && <span className="response-mode">{item.response.mode === 'ai' ? 'AI answer' : 'Source excerpts'}</span>}</h2>
            {item.response ? <><p className="answer-text">{item.response.answer}</p><Sources sources={item.response.sources} open={open} /></>
              : item.error ? <Notice>{item.error}</Notice> : <Loading>Searching the source…</Loading>}
          </div></div>
        </div>)}
      </div>}
      <form className="composer" onSubmit={event => { event.preventDefault(); void ask(question) }}>
        <label className="sr-only" htmlFor="question">Question about the repository</label>
        <input id="question" placeholder="Ask about this repository…" value={question} maxLength={1000} onChange={event => setQuestion(event.target.value)} />
        <Button variant="primary" type="submit" disabled={busy || !question.trim()}>Send <Send size={15} /></Button>
      </form>
    </section>
  </div>
}

function Reviews({ repo, root, active, open }: { repo: Repository; root: string; active: boolean; open: (path: string, line?: number) => void }) {
  const [pulls, setPulls] = useState<Pull[] | null>(null)
  const [listError, setListError] = useState('')
  const [attempt, setAttempt] = useState(0)
  const [report, setReport] = useState<Review | null>(null)
  const [error, setError] = useState('')
  const [number, setNumber] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!active || pulls) return
    const controller = new AbortController()
    setListError('')
    request<Pull[]>(`${root}/pulls`, { signal: controller.signal }).then(setPulls)
      .catch(err => { if (!controller.signal.aborted) setListError(errorText(err)) })
    return () => controller.abort()
  }, [active, root, pulls, attempt])

  async function review(pr?: number) {
    setError('')
    setReport(null)
    setBusy(true)
    try {
      setReport(await request<Review>(root + (pr ? `/pulls/${pr}/review` : '/scan'), { post: true }))
    } catch (err) { setError(errorText(err)) }
    finally { setBusy(false) }
  }

  return <div className="view">
    <div className="page-heading"><div><h1>Pull request review</h1><p>Inspect proposed changes or run a static scan on the indexed snapshot.</p></div>
      <Button onClick={() => review()} disabled={busy}><Activity size={16} /> Scan repository</Button></div>
    <div className="review-grid">
      <section className="panel pulls"><div className="panel-heading"><div className="action-icon"><GitPullRequest size={18} /></div><div><h2>Open pull requests</h2><p>{repo.name}</p></div></div>
        {listError ? <><Notice>{listError}</Notice><Button onClick={() => setAttempt(old => old + 1)}>Retry</Button></> :
          !pulls ? <Loading>Loading pull requests…</Loading> :
          !pulls.length ? <p className="muted empty">No open pull requests.</p> : pulls.map(pr => <div className="pull" key={pr.number}>
            <div><span className="badge neutral">#{pr.number}</span><h3>{pr.title}</h3><p>by {pr.author}</p></div>
            <div className="pull-actions"><Button variant="primary" disabled={busy} onClick={() => review(pr.number)}>Run review <ArrowRight size={15} /></Button>
              {pr.url && <Button variant="ghost" asChild><a href={pr.url} target="_blank" rel="noreferrer" aria-label={`View pull request ${pr.number} on GitHub`}><ArrowUpRight size={16} /></a></Button>}</div>
          </div>)}
        {!repo.demo && <form className="manual-pull" onSubmit={event => { event.preventDefault(); void review(Number(number)) }}>
          <label htmlFor="pr-number">Review by pull request number</label>
          <div><input id="pr-number" type="number" min={1} max={2147483647} required placeholder="e.g. 42" value={number}
            onChange={event => setNumber(event.target.value)} /><Button type="submit" disabled={busy || !number}>Review</Button></div>
        </form>}
      </section>
      <section className="panel report"><div className="panel-heading"><div className="action-icon blue"><Activity size={18} /></div>
        <div><h2>Review report</h2><p>{report ? report.title : 'Findings and suggested fixes'}</p></div>
        {report && <span className="badge neutral">{report.mode}</span>}</div>
        {error && <Notice>{error}</Notice>}
        {busy ? <Loading>Analyzing source…</Loading> : report ? <>
          <div className="review-coverage"><strong>{report.findings.length} findings</strong><span>{reviewCoverage(report)}</span></div>
          {report.note && <p className="muted review-note">{report.note}</p>}
          {!report.findings.length && <p className="empty muted"><CircleCheck size={17} /> No findings in the reviewed files.</p>}
          {report.findings.map((finding, index) => <article className="finding" key={index}>
            <div className="finding-top"><span className={`badge severity ${finding.severity}`}>{finding.severity}</span><span className="rule">{finding.rule}</span></div>
            <h3>{finding.title}</h3>
            {report.changed_files === null && repo.files.some(file => file.path === finding.path)
              ? <button className="text-link location" onClick={() => open(finding.path, finding.line)}>{finding.path}:{finding.line} <ArrowRight size={13} /></button>
              : <p className="location">{finding.path}:{finding.line}</p>}
            <p>{finding.detail}</p><div className="fix"><strong>Suggested fix</strong><p>{finding.fix}</p></div>
          </article>)}
        </> : !error && <div className="report-empty"><GitPullRequest size={25} /><p>Run a review to see line-level findings.</p></div>}
      </section>
    </div>
  </div>
}

function Documentation({ repo, root, open }: { repo: Repository; root: string; open: (path: string, line?: number) => void }) {
  const [document, setDocument] = useState<Answer | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function generate() {
    setBusy(true)
    setError('')
    try { setDocument(await request<Answer>(`${root}/documentation`, { post: true })) }
    catch (err) { setError(errorText(err)) }
    finally { setBusy(false) }
  }

  function download() {
    if (!document) return
    const references = document.sources.map((source, index) =>
      `[${index + 1}] ${source.path}:${source.start}-${source.end}${source.url ? ` — ${source.url}` : ''}`).join('\n')
    const url = URL.createObjectURL(new Blob([`${document.answer}\n\n## Sources\n\n${references}\n`], { type: 'text/markdown' }))
    const anchor = window.document.createElement('a')
    anchor.href = url
    anchor.download = `${repo.name.split('/').at(-1)}-onboarding.md`
    anchor.click()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  }

  return <div className="view">
    <div className="page-heading"><div><h1>Documentation</h1><p>Create an onboarding guide from the indexed repository.</p></div></div>
    <section className="panel docs-panel"><div className="panel-heading"><div className="action-icon"><BookOpen size={19} /></div><div><h2>Onboarding guide</h2><p>{repo.name}</p></div>
      <div className="docs-actions">{document && <Button onClick={download}><ArrowDownToLine size={16} /> Download Markdown</Button>}
        <Button variant="primary" disabled={busy} onClick={generate}><Sparkles size={16} /> {document ? 'Regenerate' : 'Generate guide'}</Button></div></div>
      {error && <Notice>{error}</Notice>}
      {busy ? <Loading>Reading onboarding sources…</Loading> : document ? <div className="docs-body">
        <div className="markdown"><Markdown skipHtml disallowedElements={['a', 'img']} unwrapDisallowed>{document.answer}</Markdown></div>
        <Sources sources={document.sources} open={open} />
      </div> : <p className="muted empty">Generate a guide to collect setup notes and source entry points.</p>}
    </section>
  </div>
}

export default App

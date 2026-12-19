import { useEffect, useMemo, useState } from 'react'
import {
  Activity, AlertTriangle, Boxes, Check, ChevronLeft, CircleStop, Clipboard,
  Compass, FileSearch, FolderKanban, Gauge, GitCompareArrows, HardDrive, KeyRound, LoaderCircle, Map, Network, Play, RefreshCw,
  ScanSearch, Server, Settings2, ShieldCheck, TerminalSquare, Wrench,
} from 'lucide-react'
import { api } from './api'
import ComparisonView from './ComparisonView'
import ProjectMapView from './ProjectMapView'
import ProjectsView from './ProjectsView'
import ProfilesView from './ProfilesView'
import SessionsView from './SessionsView'
import type { Discovery, Job, Project, Risk, ScanProfile, Tool } from './types'

type View = 'projects' | 'map' | 'sessions' | 'comparison' | 'profiles' | 'overview' | 'tools' | 'jobs' | 'settings'

const riskText: Record<Risk, string> = {
  passive: 'سلبي', active: 'نشط', restricted: 'مقيّد',
}

const statusText: Record<Job['status'], string> = {
  queued: 'في الانتظار', running: 'يعمل', completed: 'اكتمل', failed: 'فشل', stopped: 'متوقف',
}

function App() {
  const [view, setView] = useState<View>('projects')
  const [url, setUrl] = useState('http://127.0.0.1:8000')
  const [proxyUrl, setProxyUrl] = useState('')
  const [distros, setDistros] = useState<string[]>([])
  const [distro, setDistro] = useState('kali-linux')
  const [tools, setTools] = useState<Tool[]>([])
  const [scanProfiles, setScanProfiles] = useState<ScanProfile[]>([])
  const [jobs, setJobs] = useState<Job[]>([])
  const [discovery, setDiscovery] = useState<Discovery | null>(null)
  const [selectedTool, setSelectedTool] = useState<Tool | null>(null)
  const [selectedJobId, setSelectedJobId] = useState<string | null>(null)
  const [confirmed, setConfirmed] = useState(false)
  const [busy, setBusy] = useState(false)
  const [toolLoading, setToolLoading] = useState(true)
  const [error, setError] = useState('')
  const [copied, setCopied] = useState('')
  const [runningProfileId, setRunningProfileId] = useState('')
  const [projects, setProjects] = useState<Project[]>([])
  const [selectedProject, setSelectedProject] = useState<Project | null>(null)
  const [projectLoading, setProjectLoading] = useState(true)

  const selectedJob = jobs.find((job) => job.id === selectedJobId) || jobs[0] || null
  const installedCount = tools.filter((tool) => tool.installed).length
  const runningCount = jobs.filter((job) => job.status === 'running' || job.status === 'queued').length
  const missingHeaders = useMemo(
    () => discovery ? Object.values(discovery.security_headers).filter((value) => !value).length : 0,
    [discovery],
  )

  async function loadEnvironment() {
    setToolLoading(true)
    setError('')
    try {
      const wsl = await api.wsl()
      setDistros(wsl.distros)
      const selected = wsl.distros.includes(distro) ? distro : (wsl.distros[0] || '')
      setDistro(selected)
      if (selected) {
        const [toolResult, profileResult] = await Promise.all([api.tools(selected), api.scanProfiles(selected)])
        setTools(toolResult.items)
        setScanProfiles(profileResult.items)
      }
      const currentJobs = await api.jobs()
      setJobs(currentJobs.items)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'تعذر قراءة بيئة WSL')
    } finally {
      setToolLoading(false)
    }
  }

  async function loadProjects() {
    setProjectLoading(true)
    try {
      const result = await api.projects()
      setProjects(result.items)
      if (selectedProject) {
        const refreshed = result.items.find((project) => project.id === selectedProject.id)
        if (refreshed) setSelectedProject(refreshed)
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'تعذر تحميل المشاريع')
    } finally {
      setProjectLoading(false)
    }
  }

  useEffect(() => { void loadEnvironment(); void loadProjects() }, [])

  useEffect(() => {
    const timer = window.setInterval(async () => {
      if (!runningCount) return
      try {
        const result = await api.jobs()
        setJobs(result.items)
      } catch { /* keep the last usable state */ }
    }, 1500)
    return () => window.clearInterval(timer)
  }, [runningCount])

  async function runDiscovery() {
    setBusy(true)
    setError('')
    setDiscovery(null)
    try {
      const result = await api.discover(url, proxyUrl)
      setDiscovery(result)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'تعذر استكشاف الهدف')
    } finally {
      setBusy(false)
    }
  }

  async function runTool(tool: Tool) {
    setError('')
    setSelectedTool(tool)
    if (!tool.installed || !tool.executable) return
    try {
      const job = await api.startJob(tool.id, url, distro, confirmed)
      setJobs((items) => [job, ...items])
      setSelectedJobId(job.id)
      setView('jobs')
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'تعذر بدء المهمة')
    }
  }

  async function stopJob(job: Job) {
    try {
      const updated = await api.stopJob(job.id)
      setJobs((items) => items.map((item) => item.id === updated.id ? updated : item))
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'تعذر إيقاف المهمة')
    }
  }

  async function copyInstall(tool: Tool) {
    await copyText(tool.install_command, tool.id)
  }

  async function copyText(text: string, marker: string) {
    await navigator.clipboard.writeText(text)
    setCopied(marker)
    window.setTimeout(() => setCopied(''), 1400)
  }

  async function runProfile(profile: ScanProfile) {
    setError('')
    setRunningProfileId(profile.id)
    try {
      const job = await api.runScanProfile(profile.id, url, distro, confirmed)
      setJobs((items) => [job, ...items])
      setSelectedJobId(job.id)
      setView('jobs')
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'تعذر تشغيل حزمة الفحص')
    } finally {
      setRunningProfileId('')
    }
  }

  function openProject(project: Project) {
    setSelectedProject(project)
    setUrl(project.base_url)
    setView('map')
  }

  const viewTitle = view === 'projects' ? 'المشاريع' : view === 'map' ? 'خريطة الموقع' : view === 'sessions' ? 'جلسات الدخول' : view === 'comparison' ? 'مقارنة الصلاحيات' : view === 'profiles' ? 'حزم الفحص' : view === 'overview' ? 'سطح الاختبار' : view === 'tools' ? 'كتالوج أدوات Kali' : view === 'jobs' ? 'سجل المهام' : 'سياسة التشغيل'

  return (
    <div className="app-shell" dir="rtl">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-mark"><ShieldCheck aria-hidden="true" /></span>
          <span><strong>مرصد</strong><small>مختبر الأمان</small></span>
        </div>

        <nav aria-label="التنقل الرئيسي">
          <NavButton active={view === 'projects'} icon={<FolderKanban />} label="المشاريع" count={projects.length || undefined} onClick={() => setView('projects')} />
          <NavButton active={view === 'map'} icon={<Map />} label="خريطة الموقع" onClick={() => selectedProject ? setView('map') : setView('projects')} />
          <NavButton active={view === 'sessions'} icon={<KeyRound />} label="جلسات الدخول" onClick={() => selectedProject ? setView('sessions') : setView('projects')} />
          <NavButton active={view === 'comparison'} icon={<GitCompareArrows />} label="مقارنة الصلاحيات" onClick={() => selectedProject ? setView('comparison') : setView('projects')} />
          <NavButton active={view === 'profiles'} icon={<ScanSearch />} label="حزم الفحص" count={scanProfiles.length || undefined} onClick={() => setView('profiles')} />
          <NavButton active={view === 'overview'} icon={<Gauge />} label="نظرة عامة" onClick={() => setView('overview')} />
          <NavButton active={view === 'tools'} icon={<Wrench />} label="أدوات Kali" count={installedCount} onClick={() => setView('tools')} />
          <NavButton active={view === 'jobs'} icon={<Activity />} label="المهام" count={runningCount || undefined} onClick={() => setView('jobs')} />
          <NavButton active={view === 'settings'} icon={<Settings2 />} label="الإعدادات" onClick={() => setView('settings')} />
        </nav>

        <div className="scope-note">
          <span className="status-dot safe" />
          <div><strong>نطاق مفتوح</strong><small>جميع الأهداف مسموحة</small></div>
        </div>
      </aside>

      <main>
        <header className="topbar">
          <div>
            <p className="eyebrow">مساحة العمل</p>
            <h1>{viewTitle}</h1>
          </div>
          <div className="environment"><Server aria-hidden="true" /><span>WSL</span><strong>{distro || 'غير متاح'}</strong><span className={`status-dot ${distros.length ? 'safe' : 'danger'}`} /></div>
        </header>

        {error && <div className="error-banner" role="alert"><AlertTriangle aria-hidden="true" /><span>{error}</span><button onClick={() => setError('')} aria-label="إغلاق الخطأ">×</button></div>}

        {view === 'projects' && <ProjectsView projects={projects} loading={projectLoading} onRefresh={loadProjects} onOpen={openProject} />}

        {view === 'map' && selectedProject && <ProjectMapView project={selectedProject} onBack={() => setView('projects')} onProjectsChanged={loadProjects} />}

        {view === 'sessions' && selectedProject && <SessionsView project={selectedProject} onBack={() => setView('projects')} />}

        {view === 'comparison' && selectedProject && <ComparisonView project={selectedProject} onBack={() => setView('projects')} />}

        {view === 'profiles' && (
          <ProfilesView
            profiles={scanProfiles}
            target={url}
            confirmed={confirmed}
            loading={toolLoading}
            runningProfileId={runningProfileId}
            copied={copied}
            onTargetChanged={setUrl}
            onConfirmedChanged={setConfirmed}
            onRefresh={loadEnvironment}
            onRun={runProfile}
            onCopyInstall={(command) => copyText(command, command)}
          />
        )}

        {view === 'overview' && (
          <section className="workspace">
            <div className="target-panel">
              <div className="section-heading">
                <div><p className="eyebrow">الخطوة 1</p><h2>حدّد الهدف</h2></div>
                <span className="scope-badge"><Network aria-hidden="true" /> أي هدف</span>
              </div>
              <div className="target-row">
                <label className="field grow"><span>رابط التطبيق</span><input value={url} onChange={(event) => setUrl(event.target.value)} inputMode="url" spellCheck="false" /></label>
                <button className="primary-button" onClick={runDiscovery} disabled={busy || !url}>
                  {busy ? <LoaderCircle className="spin" aria-hidden="true" /> : <Compass aria-hidden="true" />}
                  {busy ? 'جارٍ الاستكشاف' : 'استكشف الآن'}
                </button>
              </div>
              <p className="helper">يتم قبول أي عنوان HTTP/HTTPS صالح. إعادة التوجيهات لا تُتبع خارج الصفحة.</p>
            </div>

            <div className="metrics" aria-label="ملخص البيئة">
              <Metric icon={<Boxes />} label="أدوات متاحة" value={`${installedCount}/${tools.length || 0}`} note="من Kali الحالية" />
              <Metric icon={<FileSearch />} label="عناصر مكتشفة" value={discovery ? String(discovery.links.length + discovery.forms.length) : '—'} note="روابط ونماذج" />
              <Metric icon={<ShieldCheck />} label="رؤوس مفقودة" value={discovery ? String(missingHeaders) : '—'} note="من ستة رؤوس أساسية" warning={missingHeaders > 0} />
            </div>

            <div className="content-grid">
              <section className="result-surface">
                <div className="section-heading compact"><div><p className="eyebrow">الاستكشاف</p><h2>بنية الصفحة الأولى</h2></div>{discovery && <span className={`http-status ${discovery.blocked ? 'blocked' : ''}`}>HTTP {discovery.status_code}</span>}</div>
                {!discovery ? (
                  <EmptyState icon={<ScanSearch />} title="لم يبدأ الاستكشاف" text="أدخل رابط التطبيق ثم ابدأ. لن تُرسل طلبات قبل الضغط على الزر." />
                ) : (
                  <div className="discovery-content">
                    <div className="page-identity"><div><span>العنوان</span><strong>{discovery.title || 'دون عنوان'}</strong></div><div><span>التقنيات</span><strong>{discovery.technologies.join('، ') || 'لم تُحدّد'}</strong></div></div>
                    {discovery.blocked && <div className="block-notice"><CircleStop aria-hidden="true" /><span>رُصد حظر HTTP. أوقف الاختبارات النشطة وراجع سياسة المعدل.</span></div>}
                    <div className="discovery-columns">
                      <div><h3>الروابط <span>{discovery.links.length}</span></h3><ul className="item-list">{discovery.links.slice(0, 6).map((link) => <li key={link}><ChevronLeft aria-hidden="true" /><code>{new URL(link).pathname || '/'}</code></li>)}{!discovery.links.length && <li className="muted">لا توجد روابط داخلية</li>}</ul></div>
                      <div><h3>النماذج <span>{discovery.forms.length}</span></h3><ul className="item-list">{discovery.forms.slice(0, 6).map((form, index) => <li key={`${form.action}-${index}`}><span className="method">{form.method}</span><code>{new URL(form.action).pathname || '/'}</code><small>{form.inputs.length} حقل</small></li>)}{!discovery.forms.length && <li className="muted">لا توجد نماذج</li>}</ul></div>
                    </div>
                  </div>
                )}
              </section>

              <aside className="quick-tools">
                <div className="section-heading compact"><div><p className="eyebrow">الخطوة 2</p><h2>اختبارات البداية</h2></div><button className="icon-button" onClick={() => setView('tools')} aria-label="عرض كل الأدوات"><ChevronLeft /></button></div>
                {toolLoading ? <div className="loading-line"><LoaderCircle className="spin" /> قراءة Kali…</div> : tools.filter((tool) => tool.executable).slice(0, 4).map((tool) => <ToolRow key={tool.id} tool={tool} onRun={() => runTool(tool)} />)}
                <label className="confirm-row"><input type="checkbox" checked={confirmed} onChange={(event) => setConfirmed(event.target.checked)} /><span>أؤكد أن الهدف مملوك لي ومصرح باختباره.</span></label>
              </aside>
            </div>
          </section>
        )}

        {view === 'tools' && (
          <section className="workspace">
            <div className="toolbar"><div><h2>الأدوات المتاحة في {distro}</h2><p>التثبيت يدوي فقط. المخرجات تُحفظ في قاعدة محلية.</p></div><button className="secondary-button" onClick={loadEnvironment} disabled={toolLoading}><RefreshCw className={toolLoading ? 'spin' : ''} /> تحديث الجرد</button></div>
            <div className="tool-grid">
              {tools.map((tool) => (
                <article className={`tool-card ${selectedTool?.id === tool.id ? 'selected' : ''}`} key={tool.id}>
                  <div className="tool-card-head"><span className="tool-icon"><TerminalSquare /></span><span className={`risk risk-${tool.risk}`}>{riskText[tool.risk]}</span></div>
                  <h3>{tool.name}</h3><p>{tool.description}</p>
                  <div className="tool-meta"><span className={`status-dot ${tool.installed ? 'safe' : 'muted-dot'}`} />{tool.installed ? 'مثبتة' : 'غير مثبتة'}<code>{tool.binary}</code></div>
                  {tool.installed && tool.executable ? (
                    <button className="secondary-button full" onClick={() => runTool(tool)}><Play /> تشغيل الأداة</button>
                  ) : !tool.installed ? (
                    <button className="ghost-button full" onClick={() => copyInstall(tool)}>{copied === tool.id ? <Check /> : <Clipboard />}{copied === tool.id ? 'تم النسخ' : 'نسخ أمر التثبيت'}</button>
                  ) : (
                    <button className="ghost-button full" disabled><ShieldCheck /> تحتاج إعدادًا موجّهًا</button>
                  )}
                </article>
              ))}
            </div>
            <label className="confirm-row wide"><input type="checkbox" checked={confirmed} onChange={(event) => setConfirmed(event.target.checked)} /><span>أؤكد أن الرابط يشير إلى تطبيق أملكه ومصرح لي باختباره. هذا التأكيد مطلوب للأدوات النشطة.</span></label>
          </section>
        )}

        {view === 'jobs' && (
          <section className="workspace jobs-layout">
            <div className="job-list">
              <div className="section-heading compact"><div><p className="eyebrow">السجل المحلي</p><h2>آخر المهام</h2></div><button className="icon-button" onClick={loadEnvironment} aria-label="تحديث المهام"><RefreshCw /></button></div>
              {!jobs.length ? <EmptyState icon={<Activity />} title="لا توجد مهام" text="شغّل أداة من الكتالوج لعرض مخرجاتها هنا." /> : jobs.map((job) => (
                <button key={job.id} className={`job-item ${selectedJob?.id === job.id ? 'active' : ''}`} onClick={() => setSelectedJobId(job.id)}>
                  <span className={`job-state state-${job.status}`}>{job.status === 'running' ? <LoaderCircle className="spin" /> : job.status === 'completed' ? <Check /> : <TerminalSquare />}</span>
                  <span><strong>{job.tool_name}</strong><small>{new URL(job.target).host}</small></span><time>{statusText[job.status]}</time>
                </button>
              ))}
            </div>
            <div className="terminal-panel">
              {selectedJob ? <>
                <div className="terminal-head"><div><span className={`status-dot ${selectedJob.status === 'completed' ? 'safe' : selectedJob.status === 'running' ? 'working' : 'danger'}`} /><strong>{selectedJob.tool_name}</strong><code>{selectedJob.target}</code></div>{selectedJob.status === 'running' && <button className="stop-button" onClick={() => stopJob(selectedJob)}><CircleStop /> إيقاف</button>}</div>
                <pre aria-label="مخرجات الأداة"><code>{selectedJob.output || (selectedJob.status === 'running' ? 'بدأت المهمة، في انتظار المخرجات…' : 'لا توجد مخرجات مسجلة.')}</code></pre>
                <footer><span>الحالة: {statusText[selectedJob.status]}</span><span>رمز الخروج: {selectedJob.return_code ?? '—'}</span></footer>
              </> : <EmptyState icon={<TerminalSquare />} title="اختر مهمة" text="ستظهر المخرجات الخام هنا مع حالة التشغيل ورمز الخروج." />}
            </div>
          </section>
        )}

        {view === 'settings' && (
          <section className="workspace settings-layout">
            <div className="settings-section"><div className="settings-icon"><HardDrive /></div><div><h2>بيئة WSL</h2><p>اختر التوزيعة التي تحتوي أدوات الاختبار.</p><label className="field"><span>التوزيعة</span><select value={distro} onChange={(event) => setDistro(event.target.value)}>{distros.map((item) => <option key={item}>{item}</option>)}</select></label></div></div>
            <div className="settings-section"><div className="settings-icon"><Network /></div><div><h2>بروكسي الاستكشاف</h2><p>بروكسي ثابت لتحليل الحركة. لا يوجد تدوير تلقائي أو تجاوز للحظر.</p><label className="field"><span>رابط البروكسي الاختياري</span><input value={proxyUrl} onChange={(event) => setProxyUrl(event.target.value)} placeholder="http://127.0.0.1:8080" inputMode="url" /></label></div></div>
            <div className="settings-section"><div className="settings-icon"><ShieldCheck /></div><div><h2>سياسة الحظر</h2><p>إذا أعاد الهدف الحالة 403 أو 429، تظهر إشارة حظر واضحة. الاختبارات المجمّعة ستتوقف تلقائيًا عند إضافتها في المرحلة التالية.</p><div className="policy-row"><span>تدوير Tor</span><strong>غير متاح</strong></div><div className="policy-row"><span>الأهداف العامة</span><strong>متاحة</strong></div><div className="policy-row"><span>تثبيت أدوات Kali</span><strong>يدوي فقط</strong></div></div></div>
          </section>
        )}
      </main>
    </div>
  )
}

function NavButton({ active, icon, label, count, onClick }: { active: boolean; icon: React.ReactNode; label: string; count?: number; onClick: () => void }) {
  return <button className={active ? 'active' : ''} onClick={onClick}>{icon}<span>{label}</span>{count !== undefined && <b>{count}</b>}</button>
}

function Metric({ icon, label, value, note, warning }: { icon: React.ReactNode; label: string; value: string; note: string; warning?: boolean }) {
  return <div className="metric"><span className="metric-icon">{icon}</span><div><small>{label}</small><strong className={warning ? 'warning-text' : ''}>{value}</strong><p>{note}</p></div></div>
}

function EmptyState({ icon, title, text }: { icon: React.ReactNode; title: string; text: string }) {
  return <div className="empty-state"><span>{icon}</span><strong>{title}</strong><p>{text}</p></div>
}

function ToolRow({ tool, onRun }: { tool: Tool; onRun: () => void }) {
  return <button className="tool-row" onClick={onRun} disabled={!tool.installed || !tool.executable}><span className="tool-icon small"><TerminalSquare /></span><span><strong>{tool.name}</strong><small>{tool.description}</small></span><span className={`status-dot ${tool.installed ? 'safe' : 'muted-dot'}`} /><Play /></button>
}

export default App
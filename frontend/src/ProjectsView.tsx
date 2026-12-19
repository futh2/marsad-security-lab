import { useState } from 'react'
import { ArrowLeft, CheckCircle2, FolderKanban, Globe2, LoaderCircle, Plus, Radar } from 'lucide-react'
import { api } from './api'
import type { Project } from './types'

interface Props {
  projects: Project[]
  loading: boolean
  onRefresh: () => Promise<void>
  onOpen: (project: Project) => void
}

const crawlStatus: Record<string, string> = {
  queued: 'في الانتظار', running: 'يجري الزحف', completed: 'مكتمل', failed: 'فشل', stopped: 'متوقف',
}

export default function ProjectsView({ projects, loading, onRefresh, onOpen }: Props) {
  const [name, setName] = useState('')
  const [baseUrl, setBaseUrl] = useState('http://127.0.0.1:8000')
  const [creating, setCreating] = useState(false)
  const [error, setError] = useState('')

  async function createProject(event: React.FormEvent) {
    event.preventDefault()
    setCreating(true)
    setError('')
    try {
      const project = await api.createProject(name, baseUrl)
      await onRefresh()
      onOpen(project)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'تعذر إنشاء المشروع')
    } finally {
      setCreating(false)
    }
  }

  return (
    <section className="workspace projects-workspace">
      <div className="project-intro">
        <div>
          <p className="eyebrow">نقطة البداية</p>
          <h2>كل هدف داخل مشروع مستقل</h2>
          <p>يحفظ مرصد خريطة الموقع وعمليات الزحف وسجل HTTP، لتعود إليها وتقارن النتائج لاحقًا.</p>
        </div>
        <span className="scope-badge"><Globe2 aria-hidden="true" /> أي هدف</span>
      </div>

      <div className="project-layout">
        <form className="new-project" onSubmit={createProject}>
          <div className="section-heading compact">
            <div><p className="eyebrow">مشروع جديد</p><h2>أضف تطبيقًا</h2></div>
            <span className="project-form-icon"><Plus aria-hidden="true" /></span>
          </div>
          <label className="field"><span>اسم المشروع</span><input value={name} onChange={(event) => setName(event.target.value)} placeholder="مثل: متجر التطوير" autoComplete="off" /></label>
          <label className="field"><span>الرابط الأساسي</span><input value={baseUrl} onChange={(event) => setBaseUrl(event.target.value)} inputMode="url" spellCheck="false" /></label>
          {error && <p className="inline-error" role="alert">{error}</p>}
          <button className="primary-button full" disabled={creating || name.trim().length < 2}>
            {creating ? <LoaderCircle className="spin" aria-hidden="true" /> : <FolderKanban aria-hidden="true" />}
            {creating ? 'جارٍ الإنشاء' : 'إنشاء وفتح الخريطة'}
          </button>
          <p className="helper">لا يبدأ الزحف عند الإنشاء. ستراجع حدوده أولًا في شاشة الخريطة.</p>
        </form>

        <div className="project-list-panel">
          <div className="section-heading compact">
            <div><p className="eyebrow">المحفوظة محليًا</p><h2>المشاريع <span className="heading-count">{projects.length}</span></h2></div>
          </div>
          {loading ? (
            <div className="project-skeletons" aria-label="تحميل المشاريع"><span /><span /><span /></div>
          ) : !projects.length ? (
            <div className="empty-state project-empty"><span><FolderKanban /></span><strong>لا توجد مشاريع بعد</strong><p>أنشئ المشروع الأول. لن يرسل مرصد أي طلب حتى تبدأ الزحف بنفسك.</p></div>
          ) : (
            <div className="project-list">
              {projects.map((project) => (
                <button className="project-row" key={project.id} onClick={() => onOpen(project)}>
                  <span className="project-avatar"><Radar aria-hidden="true" /></span>
                  <span className="project-main"><strong>{project.name}</strong><code>{project.base_url}</code></span>
                  <span className="project-history">
                    {project.last_crawl_status ? <><span className={`status-dot ${project.last_crawl_status === 'completed' ? 'safe' : project.last_crawl_status === 'running' ? 'working' : 'muted-dot'}`} /><span>{crawlStatus[project.last_crawl_status]}</span></> : <><CheckCircle2 aria-hidden="true" /><span>جاهز للزحف</span></>}
                    <small>{project.pages_count || 0} صفحة، {project.requests_count || 0} طلب</small>
                  </span>
                  <ArrowLeft aria-hidden="true" />
                </button>
              ))}
            </div>
          )}
        </div>
      </div>
    </section>
  )
}
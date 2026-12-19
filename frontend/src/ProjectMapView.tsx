import { useEffect, useMemo, useState } from 'react'
import {
  ArrowRight, Braces, CircleStop, ExternalLink, FileCode2, FileText, FormInput,
  LoaderCircle, Network, Play, RefreshCw, Route, ShieldAlert,
} from 'lucide-react'
import { api } from './api'
import type { AuthSession, CrawlConfig, CrawlPage, Project, ProjectMap } from './types'

interface Props {
  project: Project
  onBack: () => void
  onProjectsChanged: () => Promise<void>
}

const statusText: Record<string, string> = {
  queued: 'في الانتظار', running: 'يجري الزحف', completed: 'اكتمل الزحف', failed: 'فشل الزحف', stopped: 'توقف الزحف',
}

const defaultConfig: CrawlConfig = {
  max_pages: 25, max_depth: 3, max_requests: 500, timeout_seconds: 15, stop_on_block: true, auth_session_id: null,
}

export default function ProjectMapView({ project, onBack, onProjectsChanged }: Props) {
  const [map, setMap] = useState<ProjectMap>({ crawl: null, pages: [], requests: [] })
  const [config, setConfig] = useState<CrawlConfig>(defaultConfig)
  const [selectedPageId, setSelectedPageId] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [actionLoading, setActionLoading] = useState(false)
  const [error, setError] = useState('')
  const [sessions, setSessions] = useState<AuthSession[]>([])

  const running = map.crawl?.status === 'running' || map.crawl?.status === 'queued'
  const selectedPage = map.pages.find((page) => page.id === selectedPageId) || map.pages[0] || null
  const formCount = useMemo(() => map.pages.reduce((total, page) => total + page.forms.length, 0), [map.pages])
  const apiCount = useMemo(() => map.requests.filter((request) => request.resource_type === 'xhr' || request.resource_type === 'fetch').length, [map.requests])

  async function refresh(showLoading = false) {
    if (showLoading) setLoading(true)
    try {
      const [result, sessionResult] = await Promise.all([api.projectMap(project.id), api.authSessions(project.id)])
      const wasRunning = map.crawl?.status === 'running' || map.crawl?.status === 'queued'
      setMap(result)
      setSessions(sessionResult.items.filter((session) => session.status === 'ready'))
      if (!selectedPageId && result.pages[0]) setSelectedPageId(result.pages[0].id)
      if (result.crawl?.config) setConfig({ ...defaultConfig, ...result.crawl.config })
      if (wasRunning && result.crawl && !['running', 'queued'].includes(result.crawl.status)) {
        void onProjectsChanged()
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'تعذر تحميل الخريطة')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { void refresh(true) }, [project.id])

  useEffect(() => {
    if (!running) return
    const timer = window.setInterval(() => { void refresh() }, 1000)
    return () => window.clearInterval(timer)
  }, [running, project.id])

  async function startCrawl() {
    setActionLoading(true)
    setError('')
    try {
      const crawl = await api.startCrawl(project.id, config)
      setMap({ crawl, pages: [], requests: [] })
      setSelectedPageId(null)
      await onProjectsChanged()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'تعذر بدء الزحف')
    } finally {
      setActionLoading(false)
    }
  }

  async function stopCrawl() {
    if (!map.crawl) return
    setActionLoading(true)
    try {
      await api.stopCrawl(map.crawl.id)
      await refresh()
      await onProjectsChanged()
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'تعذر إيقاف الزحف')
    } finally {
      setActionLoading(false)
    }
  }

  return (
    <section className="workspace map-workspace">
      <div className="map-breadcrumb">
        <button className="ghost-button" onClick={onBack}><ArrowRight aria-hidden="true" /> المشاريع</button>
        <span>/</span><strong>{project.name}</strong><code>{project.base_url}</code>
      </div>

      <div className="crawl-control">
        <div className="crawl-identity">
          <span className="map-project-icon"><Route aria-hidden="true" /></span>
          <div><p className="eyebrow">خريطة المشروع</p><h2>{project.name}</h2><p>قراءة تنقلية فقط، دون نقر أزرار أو إرسال نماذج.</p></div>
        </div>
        <div className="crawl-actions">
          {running ? (
            <button className="stop-button" onClick={stopCrawl} disabled={actionLoading}><CircleStop /> إيقاف الزحف</button>
          ) : (
            <button className="primary-button" onClick={startCrawl} disabled={actionLoading}>
              {actionLoading ? <LoaderCircle className="spin" /> : <Play />}{map.crawl ? 'إعادة الزحف' : 'بدء الزحف'}
            </button>
          )}
          <button className="icon-button" onClick={() => refresh(true)} disabled={loading} aria-label="تحديث الخريطة"><RefreshCw className={loading ? 'spin' : ''} /></button>
        </div>
      </div>

      <div className="crawl-policy" aria-label="حدود الزحف">
        <label><span>الصفحات</span><input type="number" min="1" max="100" value={config.max_pages} disabled={running} onChange={(event) => setConfig({ ...config, max_pages: Number(event.target.value) })} /></label>
        <label><span>العمق</span><input type="number" min="0" max="5" value={config.max_depth} disabled={running} onChange={(event) => setConfig({ ...config, max_depth: Number(event.target.value) })} /></label>
        <label><span>الطلبات</span><input type="number" min="10" max="2000" value={config.max_requests} disabled={running} onChange={(event) => setConfig({ ...config, max_requests: Number(event.target.value) })} /></label>
        <label><span>مهلة الصفحة</span><select value={config.timeout_seconds} disabled={running} onChange={(event) => setConfig({ ...config, timeout_seconds: Number(event.target.value) })}><option value="10">10 ثوانٍ</option><option value="15">15 ثانية</option><option value="20">20 ثانية</option><option value="30">30 ثانية</option></select></label>
        <label className="crawl-session"><span>هوية الزحف</span><select value={config.auth_session_id || ''} disabled={running} onChange={(event) => setConfig({ ...config, auth_session_id: event.target.value || null })}><option value="">زائر بلا تسجيل دخول</option>{sessions.map((session) => <option key={session.id} value={session.id}>{session.name}</option>)}</select></label>
        <label className="crawl-check"><input type="checkbox" checked={config.stop_on_block} disabled={running} onChange={(event) => setConfig({ ...config, stop_on_block: event.target.checked })} /><span>توقف عند 403/429</span></label>
      </div>

      {error && <div className="error-banner map-error" role="alert"><ShieldAlert /><span>{error}</span><button onClick={() => setError('')} aria-label="إغلاق الخطأ">×</button></div>}

      <div className="map-summary">
        <div><span className={`status-dot ${running ? 'working' : map.crawl?.status === 'completed' ? 'safe' : 'muted-dot'}`} /><span>الحالة</span><strong>{map.crawl ? statusText[map.crawl.status] : 'لم يبدأ'}</strong></div>
        <div><FileText /><span>الصفحات</span><strong>{map.pages.length}</strong></div>
        <div><Network /><span>طلبات HTTP</span><strong>{map.requests.length}</strong></div>
        <div><FormInput /><span>النماذج</span><strong>{formCount}</strong></div>
        <div><Braces /><span>XHR / Fetch</span><strong>{apiCount}</strong></div>
      </div>

      {map.crawl?.blocked && <div className="block-notice"><CircleStop /><span>توقف الزحف بعد رصد استجابة حظر من الهدف.</span></div>}
      {map.crawl?.error && <div className="crawl-message"><ShieldAlert /><span>{map.crawl.error}</span></div>}

      {!map.crawl && !loading ? (
        <div className="empty-state map-empty"><span><Route /></span><strong>الخريطة جاهزة للبناء</strong><p>راجع الحدود أعلاه ثم ابدأ. سيزور المتصفح الروابط الداخلية فقط ويحفظ حركة HTTP.</p></div>
      ) : (
        <div className="map-grid">
          <div className="page-tree">
            <div className="section-heading compact"><div><p className="eyebrow">المسارات</p><h2>شجرة الصفحات</h2></div>{running && <LoaderCircle className="spin running-indicator" />}</div>
            {!map.pages.length ? <div className="tree-loading">في انتظار الصفحة الأولى…</div> : map.pages.map((page) => (
              <button key={page.id} className={`page-node ${selectedPage?.id === page.id ? 'active' : ''}`} style={{ '--depth': page.depth } as React.CSSProperties} onClick={() => setSelectedPageId(page.id)}>
                <span className="node-line" /><span className="page-file"><FileCode2 /></span>
                <span><strong>{safePath(page.url)}</strong><small>{page.title || page.error || 'دون عنوان'}</small></span>
                <span className={`page-status ${page.status_code && page.status_code >= 400 ? 'bad' : ''}`}>{page.status_code || '—'}</span>
              </button>
            ))}
          </div>

          <div className="map-detail">
            {selectedPage && <PageDetail page={selectedPage} />}
            <div className="request-log">
              <div className="section-heading compact"><div><p className="eyebrow">الحركة المسجلة</p><h2>طلبات HTTP</h2></div><span className="heading-count">{map.requests.length}</span></div>
              <div className="request-table" role="table" aria-label="طلبات HTTP">
                <div className="request-row request-head" role="row"><span>الطريقة</span><span>المسار</span><span>النوع</span><span>الحالة</span></div>
                {map.requests.slice().reverse().slice(0, 250).map((request) => (
                  <div className="request-row" role="row" key={request.id}>
                    <span className={`method method-${request.method.toLowerCase()}`}>{request.method}</span>
                    <code title={request.url}>{safePath(request.url)}</code><span>{request.resource_type}</span>
                    <span className={`request-status ${request.status_code && request.status_code >= 400 ? 'bad' : ''}`}>{request.status_code || (request.error ? 'خطأ' : '…')}</span>
                  </div>
                ))}
                {!map.requests.length && <div className="request-empty">لا توجد طلبات مسجلة بعد.</div>}
              </div>
            </div>
          </div>
        </div>
      )}
    </section>
  )
}

function PageDetail({ page }: { page: CrawlPage }) {
  return (
    <div className="page-detail">
      <div className="page-detail-title"><div><p className="eyebrow">الصفحة المحددة</p><h2>{page.title || safePath(page.url)}</h2></div><a href={page.url} target="_blank" rel="noreferrer" aria-label="فتح الصفحة المحلية"><ExternalLink /></a></div>
      <code className="detail-url">{page.url}</code>
      <div className="page-facts"><span><strong>{page.links.length}</strong> رابط داخلي</span><span><strong>{page.forms.length}</strong> نموذج</span><span><strong>{page.depth}</strong> مستوى العمق</span></div>
      {!!page.forms.length && <div className="form-list">{page.forms.map((form, index) => <div key={`${form.action}-${index}`}><span className="method">{form.method}</span><code>{safePath(form.action)}</code><small>{form.inputs.length} حقل</small></div>)}</div>}
    </div>
  )
}

function safePath(url: string) {
  try {
    const parsed = new URL(url)
    return `${parsed.pathname || '/'}${parsed.search}`
  } catch {
    return url
  }
}

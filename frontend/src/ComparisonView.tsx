import { useEffect, useMemo, useState } from 'react'
import {
  ArrowRight, GitCompareArrows, Layers3, LoaderCircle, RefreshCw, Route, ShieldAlert,
} from 'lucide-react'
import { api } from './api'
import type { Crawl, CrawlComparison, CrawlPage, CrawlRequest, Project } from './types'

interface Props {
  project: Project
  onBack: () => void
}

export default function ComparisonView({ project, onBack }: Props) {
  const [crawls, setCrawls] = useState<Crawl[]>([])
  const [baselineId, setBaselineId] = useState('')
  const [candidateId, setCandidateId] = useState('')
  const [comparison, setComparison] = useState<CrawlComparison | null>(null)
  const [loading, setLoading] = useState(true)
  const [comparing, setComparing] = useState(false)
  const [error, setError] = useState('')

  const canCompare = baselineId && candidateId && baselineId !== candidateId
  const baseline = crawls.find((crawl) => crawl.id === baselineId) || null
  const candidate = crawls.find((crawl) => crawl.id === candidateId) || null
  const privateSignal = useMemo(() => {
    if (!comparison) return 0
    return comparison.pages.candidate_only.filter((page) => /admin|dashboard|account|user|private|member/i.test(page.url)).length
  }, [comparison])

  async function loadCrawls() {
    setLoading(true)
    setError('')
    try {
      const result = await api.projectCrawls(project.id, true)
      setCrawls(result.items)
      const guest = result.items.find((crawl) => !crawl.config.auth_session_id)
      const authed = result.items.find((crawl) => crawl.config.auth_session_id)
      setBaselineId((current) => current || guest?.id || result.items[1]?.id || result.items[0]?.id || '')
      setCandidateId((current) => current || authed?.id || result.items[0]?.id || '')
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'تعذر تحميل الزحوف')
    } finally {
      setLoading(false)
    }
  }

  async function runComparison() {
    if (!canCompare) return
    setComparing(true)
    setError('')
    try {
      const result = await api.compareCrawls(project.id, baselineId, candidateId)
      setComparison(result)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'تعذر تنفيذ المقارنة')
    } finally {
      setComparing(false)
    }
  }

  useEffect(() => { void loadCrawls() }, [project.id])

  return (
    <section className="workspace comparison-workspace">
      <div className="map-breadcrumb">
        <button className="ghost-button" onClick={onBack}><ArrowRight aria-hidden="true" /> المشاريع</button>
        <span>/</span><strong>{project.name}</strong><code>{project.base_url}</code>
      </div>

      <div className="compare-intro">
        <div className="crawl-identity">
          <span className="map-project-icon"><GitCompareArrows aria-hidden="true" /></span>
          <div><p className="eyebrow">مقارنة الصلاحيات</p><h2>{project.name}</h2><p>قارن زحف الزائر بزحف جلسة مسجلة لرصد الصفحات والطلبات المختلفة.</p></div>
        </div>
        <button className="icon-button" onClick={loadCrawls} disabled={loading} aria-label="تحديث الزحوف"><RefreshCw className={loading ? 'spin' : ''} /></button>
      </div>

      {error && <div className="error-banner map-error" role="alert"><ShieldAlert /><span>{error}</span><button onClick={() => setError('')} aria-label="إغلاق الخطأ">×</button></div>}

      <div className="compare-picker">
        <CrawlSelect label="خط الأساس" value={baselineId} crawls={crawls} disabled={loading || comparing} onChange={setBaselineId} />
        <CrawlSelect label="الزحف المقارن" value={candidateId} crawls={crawls} disabled={loading || comparing} onChange={setCandidateId} />
        <button className="primary-button" onClick={runComparison} disabled={!canCompare || comparing}>
          {comparing ? <LoaderCircle className="spin" /> : <GitCompareArrows />}
          تنفيذ المقارنة
        </button>
      </div>

      {loading ? (
        <div className="empty-state compare-empty"><span><LoaderCircle className="spin" /></span><strong>تحميل الزحوف</strong><p>يتم عرض الزحوف المكتملة فقط.</p></div>
      ) : crawls.length < 2 ? (
        <div className="empty-state compare-empty"><span><Layers3 /></span><strong>تحتاج زحفين مكتملين</strong><p>شغّل زحفًا كزائر وزحفًا آخر بجلسة تسجيل دخول، ثم ارجع لهذه الشاشة.</p></div>
      ) : !comparison ? (
        <div className="compare-ready">
          <CrawlCard title="خط الأساس" crawl={baseline} />
          <CrawlCard title="الزحف المقارن" crawl={candidate} />
        </div>
      ) : (
        <>
          <div className="compare-summary">
            <Metric label="صفحات مشتركة" value={comparison.summary.shared_pages} />
            <Metric label="لخط الأساس فقط" value={comparison.summary.baseline_only_pages} />
            <Metric label="للمقارن فقط" value={comparison.summary.candidate_only_pages} warning={comparison.summary.candidate_only_pages > 0} />
            <Metric label="طلبات جديدة" value={comparison.summary.candidate_only_requests} />
            <Metric label="نماذج جديدة" value={comparison.summary.candidate_only_forms} />
          </div>

          {!!(comparison.findings.length || privateSignal) && (
            <div className="compare-findings">
              {comparison.findings.map((finding) => <div key={finding.title} className={`finding finding-${finding.severity}`}><ShieldAlert /><div><strong>{finding.title}</strong><p>{finding.detail}</p></div></div>)}
              {!!privateSignal && <div className="finding finding-warning"><ShieldAlert /><div><strong>مسارات حساسة محتملة</strong><p>رُصدت {privateSignal} صفحة جديدة تحتوي أسماء مثل admin أو dashboard أو private. هذا مؤشر مراجعة وليس إثبات خلل وحده.</p></div></div>}
            </div>
          )}

          <div className="compare-grid">
            <CompareList title="ظهرت في الزحف المقارن فقط" pages={comparison.pages.candidate_only} tone="warning" />
            <CompareList title="موجودة في الاثنين" pages={comparison.pages.shared} />
            <CompareList title="اختفت من الزحف المقارن" pages={comparison.pages.baseline_only} />
          </div>

          <div className="compare-detail-grid">
            <RequestList requests={comparison.requests.candidate_only} />
            <FormList forms={comparison.forms.candidate_only} />
          </div>
        </>
      )}
    </section>
  )
}

function CrawlSelect({ label, value, crawls, disabled, onChange }: { label: string; value: string; crawls: Crawl[]; disabled: boolean; onChange: (value: string) => void }) {
  return (
    <label>
      <span>{label}</span>
      <select value={value} disabled={disabled} onChange={(event) => onChange(event.target.value)}>
        <option value="">اختر زحفًا</option>
        {crawls.map((crawl) => <option key={crawl.id} value={crawl.id}>{crawl.identity_label || 'زائر'} - {formatDate(crawl.started_at)} - {crawl.pages_count} صفحة</option>)}
      </select>
    </label>
  )
}

function CrawlCard({ title, crawl }: { title: string; crawl: Crawl | null }) {
  return (
    <article className="compare-crawl-card">
      <span><Route /></span>
      <div><p className="eyebrow">{title}</p><h3>{crawl?.identity_label || 'غير محدد'}</h3>{crawl && <p>{crawl.pages_count} صفحة، {crawl.requests_count} طلب، {formatDate(crawl.started_at)}</p>}</div>
    </article>
  )
}

function Metric({ label, value, warning }: { label: string; value: number; warning?: boolean }) {
  return <div><span>{label}</span><strong className={warning ? 'warning-text' : ''}>{value}</strong></div>
}

function CompareList({ title, pages, tone }: { title: string; pages: CrawlPage[]; tone?: 'warning' }) {
  return (
    <section className={`compare-list ${tone === 'warning' ? 'compare-list-warning' : ''}`}>
      <div className="section-heading compact"><div><p className="eyebrow">الصفحات</p><h2>{title}</h2></div><span className="heading-count">{pages.length}</span></div>
      <div className="compare-page-list">
        {pages.slice(0, 80).map((page) => <div key={page.id}><code>{safePath(page.url)}</code><span>{page.status_code || '—'}</span><small>{page.title || 'دون عنوان'}</small></div>)}
        {!pages.length && <p>لا توجد نتائج.</p>}
      </div>
    </section>
  )
}

function RequestList({ requests }: { requests: CrawlRequest[] }) {
  return (
    <section className="compare-list">
      <div className="section-heading compact"><div><p className="eyebrow">الحركة</p><h2>طلبات ظهرت للمقارن فقط</h2></div><span className="heading-count">{requests.length}</span></div>
      <div className="compare-request-list">
        {requests.slice(0, 120).map((request) => <div key={request.id}><span className="method">{request.method}</span><code>{safePath(request.url)}</code><small>{request.resource_type}</small></div>)}
        {!requests.length && <p>لا توجد طلبات إضافية.</p>}
      </div>
    </section>
  )
}

function FormList({ forms }: { forms: CrawlComparison['forms']['candidate_only'] }) {
  return (
    <section className="compare-list">
      <div className="section-heading compact"><div><p className="eyebrow">النماذج</p><h2>نماذج ظهرت للمقارن فقط</h2></div><span className="heading-count">{forms.length}</span></div>
      <div className="compare-request-list">
        {forms.map((form) => <div key={`${form.method}-${form.action}`}><span className="method">{form.method}</span><code>{safePath(form.action)}</code><small>{form.inputs.length} حقل</small></div>)}
        {!forms.length && <p>لا توجد نماذج إضافية.</p>}
      </div>
    </section>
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

function formatDate(value: string) {
  return new Intl.DateTimeFormat('ar', { hour: '2-digit', minute: '2-digit', day: '2-digit', month: '2-digit' }).format(new Date(value))
}

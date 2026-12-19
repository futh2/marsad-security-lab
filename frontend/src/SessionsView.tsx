import { useEffect, useState } from 'react'
import {
  ArrowRight, CircleAlert, KeyRound, LoaderCircle, LockKeyhole, MonitorUp,
  RefreshCw, Save, ShieldCheck, Trash2, XCircle,
} from 'lucide-react'
import { api } from './api'
import type { AuthSession, Project } from './types'


interface Props {
  project: Project
  onBack: () => void
}


const statusText: Record<AuthSession['status'], string> = {
  opening: 'جارٍ فتح المتصفح', recording: 'بانتظار تسجيل الدخول', ready: 'جاهزة للزحف',
  failed: 'تعذر حفظها', cancelled: 'ملغاة',
}


export default function SessionsView({ project, onBack }: Props) {
  const [sessions, setSessions] = useState<AuthSession[]>([])
  const [name, setName] = useState('مستخدم مسجل')
  const [loginUrl, setLoginUrl] = useState(`${project.base_url.replace(/\/$/, '')}/login`)
  const [loading, setLoading] = useState(true)
  const [actionId, setActionId] = useState('')
  const [creating, setCreating] = useState(false)
  const [error, setError] = useState('')

  async function refresh() {
    setLoading(true)
    try {
      const result = await api.authSessions(project.id)
      setSessions(result.items)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'تعذر تحميل الجلسات')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    setLoginUrl(`${project.base_url.replace(/\/$/, '')}/login`)
    void refresh()
  }, [project.id])

  async function startSession(event: React.FormEvent) {
    event.preventDefault()
    setCreating(true)
    setError('')
    try {
      const session = await api.startAuthSession(project.id, name, loginUrl)
      setSessions((items) => [session, ...items])
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'تعذر فتح نافذة تسجيل الدخول')
      await refresh()
    } finally {
      setCreating(false)
    }
  }

  async function capture(session: AuthSession) {
    setActionId(session.id)
    setError('')
    try {
      const updated = await api.captureAuthSession(session.id)
      setSessions((items) => items.map((item) => item.id === updated.id ? updated : item))
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'تعذر حفظ الجلسة')
      await refresh()
    } finally {
      setActionId('')
    }
  }

  async function cancel(session: AuthSession) {
    setActionId(session.id)
    try {
      const updated = await api.cancelAuthSession(session.id)
      setSessions((items) => items.map((item) => item.id === updated.id ? updated : item))
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'تعذر إلغاء التسجيل')
    } finally {
      setActionId('')
    }
  }

  async function remove(session: AuthSession) {
    if (!window.confirm(`حذف جلسة «${session.name}» نهائيًا؟`)) return
    setActionId(session.id)
    try {
      await api.deleteAuthSession(session.id)
      setSessions((items) => items.filter((item) => item.id !== session.id))
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'تعذر حذف الجلسة')
    } finally {
      setActionId('')
    }
  }

  return (
    <section className="workspace sessions-workspace">
      <div className="map-breadcrumb">
        <button className="ghost-button" onClick={onBack}><ArrowRight aria-hidden="true" /> المشاريع</button>
        <span>/</span><strong>{project.name}</strong><code>{project.base_url}</code>
      </div>

      <div className="session-intro">
        <div className="session-heading"><span className="map-project-icon"><KeyRound /></span><div><p className="eyebrow">هويات الاختبار</p><h2>جلسات تسجيل الدخول</h2><p>سجّل الدخول بنفسك في نافذة منفصلة، ثم احفظ الجلسة لاستخدامها أثناء الزحف.</p></div></div>
        <span className="scope-badge"><LockKeyhole /> مشفّرة بحساب ويندوز</span>
      </div>

      {error && <div className="error-banner map-error" role="alert"><CircleAlert /><span>{error}</span><button onClick={() => setError('')} aria-label="إغلاق الخطأ">×</button></div>}

      <div className="session-layout">
        <form className="session-create" onSubmit={startSession}>
          <div className="section-heading compact"><div><p className="eyebrow">جلسة جديدة</p><h2>افتح متصفح الدخول</h2></div><MonitorUp /></div>
          <label className="field"><span>اسم الجلسة</span><input value={name} onChange={(event) => setName(event.target.value)} autoComplete="off" placeholder="مثل: مدير النظام" /></label>
          <label className="field"><span>صفحة تسجيل الدخول</span><input value={loginUrl} onChange={(event) => setLoginUrl(event.target.value)} inputMode="url" spellCheck="false" /></label>
          <button className="primary-button full" disabled={creating || name.trim().length < 2}>
            {creating ? <LoaderCircle className="spin" /> : <MonitorUp />}{creating ? 'جارٍ فتح النافذة' : 'فتح نافذة تسجيل الدخول'}
          </button>
          <div className="privacy-note"><ShieldCheck /><p><strong>كلمة المرور لا تمر عبر مرصد.</strong><span>تُدخلها داخل المتصفح المفتوح. يُحفظ فقط وضع الجلسة مشفّرًا محليًا.</span></p></div>
        </form>

        <div className="session-list-panel">
          <div className="section-heading compact"><div><p className="eyebrow">لهذا المشروع</p><h2>الجلسات <span className="heading-count">{sessions.length}</span></h2></div><button className="icon-button" onClick={refresh} disabled={loading} aria-label="تحديث الجلسات"><RefreshCw className={loading ? 'spin' : ''} /></button></div>
          {loading && !sessions.length ? <div className="tree-loading">جارٍ تحميل الجلسات…</div> : !sessions.length ? (
            <div className="empty-state session-empty"><span><KeyRound /></span><strong>لا توجد جلسات محفوظة</strong><p>الزحف يعمل كزائر افتراضيًا. أنشئ جلسة فقط عندما تحتاج اختبار صفحات تتطلب دخولًا.</p></div>
          ) : <div className="session-list">{sessions.map((session) => (
            <article className={`session-row session-${session.status}`} key={session.id}>
              <span className="session-state">{session.status === 'ready' ? <ShieldCheck /> : session.status === 'recording' ? <MonitorUp /> : <KeyRound />}</span>
              <div className="session-main"><div><strong>{session.name}</strong><span className={`session-status status-${session.status}`}>{statusText[session.status]}</span></div><code>{session.login_url}</code>{session.error && <small className="session-error">{session.error}</small>}{session.status === 'ready' && <small>{session.cookies_count} ملف ارتباط، {session.origins_count} أصل تخزين{session.last_used_at ? ' · استُخدمت في زحف سابق' : ''}</small>}</div>
              <div className="session-actions">
                {session.status === 'recording' && <><button className="primary-button" onClick={() => capture(session)} disabled={actionId === session.id}><Save /> حفظ بعد الدخول</button><button className="ghost-button" onClick={() => cancel(session)} disabled={actionId === session.id}><XCircle /> إلغاء</button></>}
                {session.status !== 'recording' && <button className="ghost-button danger-action" onClick={() => remove(session)} disabled={actionId === session.id}>{actionId === session.id ? <LoaderCircle className="spin" /> : <Trash2 />} حذف</button>}
              </div>
              {session.status === 'recording' && <p className="recording-hint">أكمل تسجيل الدخول في النافذة التي فُتحت، وتأكد من ظهور الصفحة المطلوبة، ثم اضغط «حفظ بعد الدخول».</p>}
            </article>
          ))}</div>}
        </div>
      </div>
    </section>
  )
}

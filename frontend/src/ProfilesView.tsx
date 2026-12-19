import { Boxes, Check, Clipboard, LoaderCircle, Play, RefreshCw, ShieldAlert } from 'lucide-react'
import type { ScanProfile } from './types'

interface Props {
  profiles: ScanProfile[]
  target: string
  confirmed: boolean
  loading: boolean
  runningProfileId: string
  onTargetChanged: (target: string) => void
  onConfirmedChanged: (confirmed: boolean) => void
  onRefresh: () => Promise<void>
  onRun: (profile: ScanProfile) => Promise<void>
  onCopyInstall: (command: string) => Promise<void>
  copied: string
}

const riskText = { passive: 'سلبي', active: 'نشط', restricted: 'مقيّد' }

export default function ProfilesView({
  profiles, target, confirmed, loading, runningProfileId,
  onTargetChanged, onConfirmedChanged, onRefresh, onRun, onCopyInstall, copied,
}: Props) {
  return (
    <section className="workspace profiles-workspace">
      <div className="toolbar">
        <div>
          <h2>حزم فحص جاهزة</h2>
          <p>كل حزمة تشغّل عدة أدوات Kali حقيقية بتسلسل واحد وتحفظ المخرجات في سجل المهام.</p>
        </div>
        <button className="secondary-button" onClick={onRefresh} disabled={loading}>
          <RefreshCw className={loading ? 'spin' : ''} /> تحديث الأدوات
        </button>
      </div>

      <div className="profile-target">
        <label className="field grow">
          <span>الهدف المحلي</span>
          <input value={target} onChange={(event) => onTargetChanged(event.target.value)} inputMode="url" spellCheck="false" />
        </label>
        <label className="confirm-row profile-confirm">
          <input type="checkbox" checked={confirmed} onChange={(event) => onConfirmedChanged(event.target.checked)} />
          <span>أؤكد أن الهدف المحلي مملوك لي ومصرح باختباره. الحزم قد ترسل طلبات كثيرة ومحدودة المعدل.</span>
        </label>
      </div>

      {loading ? (
        <div className="empty-state profile-empty"><span><LoaderCircle className="spin" /></span><strong>قراءة أدوات Kali</strong><p>يتم فحص الأدوات المثبتة داخل التوزيعة المختارة.</p></div>
      ) : (
        <div className="profile-grid">
          {profiles.map((profile) => {
            const missing = profile.tools.filter((tool) => !tool.installed)
            const runnable = profile.tools.some((tool) => tool.installed && tool.executable)
            return (
              <article className="profile-card" key={profile.id}>
                <div className="tool-card-head">
                  <span className="tool-icon"><Boxes /></span>
                  <span className={`risk risk-${profile.risk}`}>{riskText[profile.risk]}</span>
                </div>
                <h3>{profile.name}</h3>
                <p>{profile.description}</p>
                <div className="profile-tools">
                  {profile.tools.map((tool) => (
                    <div key={tool.id}>
                      <span className={`status-dot ${tool.installed ? 'safe' : 'muted-dot'}`} />
                      <span>{tool.name}</span>
                      <code>{tool.binary}</code>
                    </div>
                  ))}
                </div>
                {!!missing.length && (
                  <div className="profile-missing">
                    <ShieldAlert />
                    <span>{missing.length} أداة غير مثبتة. ستُتخطى أثناء التشغيل.</span>
                  </div>
                )}
                <div className="profile-actions">
                  <button className="primary-button full" disabled={!target || !confirmed || !runnable || runningProfileId === profile.id} onClick={() => onRun(profile)}>
                    {runningProfileId === profile.id ? <LoaderCircle className="spin" /> : <Play />}
                    تشغيل الحزمة
                  </button>
                  {missing[0] && (
                    <button className="ghost-button full" onClick={() => onCopyInstall(missing[0].install_command)}>
                      {copied === missing[0].install_command ? <Check /> : <Clipboard />}
                      {copied === missing[0].install_command ? 'تم النسخ' : 'نسخ تثبيت أول أداة ناقصة'}
                    </button>
                  )}
                </div>
              </article>
            )
          })}
        </div>
      )}
    </section>
  )
}

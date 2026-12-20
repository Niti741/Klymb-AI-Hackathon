import React, { useEffect, useState } from 'react'
import { ShieldCheck, MapPin, Clock, CheckCircle2, Bell, KeyRound, CalendarCheck } from 'lucide-react'
import { api } from '@/services/api'
import { useAuth } from '@/context/AuthContext'
import { AlertBanner, Badge, Button, Card, InputField, LoadingState } from '@/components/ui/common'
import { statusBadgeClasses } from '@/utils/format'

export const VolunteerPortalPage: React.FC = () => {
  const { dataVersion, refreshUser, notify } = useAuth()
  const [data, setData] = useState<any | null>(null)
  const [loading, setLoading] = useState(true)
  const [acking, setAcking] = useState(false)
  const [pwForm, setPwForm] = useState({ current: '', next: '' })
  const [pwSaving, setPwSaving] = useState(false)

  const load = () => {
    setLoading(true)
    api
      .getVolunteerPortal()
      .then(setData)
      .catch((e) => notify(e.message, 'error'))
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    load()
  }, [dataVersion])

  const handleAck = async () => {
    setAcking(true)
    try {
      await api.acknowledgeRules('volunteer')
      notify('Volunteer guidelines acknowledged.', 'success')
      load()
    } catch (e: any) {
      notify(e.message, 'error')
    } finally {
      setAcking(false)
    }
  }

  const handleChangePw = async (e: React.FormEvent) => {
    e.preventDefault()
    setPwSaving(true)
    try {
      await api.changePassword(pwForm.current, pwForm.next)
      await refreshUser()
      setPwForm({ current: '', next: '' })
      notify('Password updated securely.', 'success')
      load()
    } catch (err: any) {
      notify(err.message || 'Password change failed.', 'error')
    } finally {
      setPwSaving(false)
    }
  }

  if (loading && !data) return <LoadingState label="Loading your Volunteer Portal..." />
  if (!data) return null

  if (data.preview) {
    return (
      <div className="space-y-4 max-w-2xl">
        <h2 className="text-xl font-bold text-[#172033]">Volunteer Portal Preview</h2>
        <AlertBanner type="info" message={data.message} />
      </div>
    )
  }

  const v = data.volunteer

  return (
    <div className="space-y-6 max-w-5xl">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <div className="inline-flex items-center gap-1.5 text-xs font-medium text-[#2563EB] mb-1">
            <ShieldCheck className="h-3.5 w-3.5" /> Volunteer Portal · Restricted Access
          </div>
          <h2 className="text-xl font-bold text-[#172033]">Welcome, {v.name}</h2>
          <p className="text-sm text-[#64748B]">
            {data.festival_name} · ID <span className="font-mono font-semibold text-[#172033]">{v.volunteer_code}</span> · {v.department}
          </p>
        </div>
        <Badge className={statusBadgeClasses(v.assignment_status)}>{v.assignment_status}</Badge>
      </div>

      {/* Mandatory first-login password change */}
      {data.must_change_password && (
        <Card className="p-5 border-[#FDE68A] bg-[#FFFBEB]/60 space-y-3">
          <div className="flex items-center gap-2 text-sm font-semibold text-[#92400E]">
            <KeyRound className="h-4 w-4" /> Action Required: Update Temporary Password
          </div>
          <p className="text-xs text-[#92400E]">
            For your security, please replace your one-time temporary password with a personal password (minimum 8 characters).
          </p>
          <form onSubmit={handleChangePw} className="grid grid-cols-1 sm:grid-cols-3 gap-3 items-end">
            <InputField label="Temporary Password" type="password" value={pwForm.current} onChange={(e) => setPwForm({ ...pwForm, current: e.target.value })} required />
            <InputField label="New Personal Password" type="password" minLength={8} value={pwForm.next} onChange={(e) => setPwForm({ ...pwForm, next: e.target.value })} required />
            <Button type="submit" variant="primary" size="sm" loading={pwSaving}>Update Password</Button>
          </form>
        </Card>
      )}

      {/* Personal Profile & Responsibilities */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <Card className="p-4 space-y-2 md:col-span-2">
          <h3 className="text-sm font-semibold text-[#172033]">Your Profile & Assigned Responsibilities</h3>
          <div className="grid grid-cols-2 gap-3 text-xs pt-1">
            <div><span className="text-[#64748B]">Volunteer ID:</span> <strong className="font-mono">{v.volunteer_code}</strong></div>
            <div><span className="text-[#64748B]">Shift Window:</span> <strong>{v.shift_window}</strong></div>
            <div><span className="text-[#64748B]">Email:</span> <strong>{v.email || '—'}</strong></div>
            <div><span className="text-[#64748B]">Phone:</span> <strong>{v.phone || '—'}</strong></div>
          </div>
          <div className="text-xs text-[#475569] bg-[#F8FAFC] border border-[#E2E8F0] rounded-lg p-3 mt-2">
            <strong>Responsibilities:</strong> {v.responsibilities}
          </div>
          <div className="flex flex-wrap gap-1 pt-1">
            {v.skills.map((s: string) => (
              <span key={s} className="px-2 py-0.5 rounded bg-[#EFF6FF] text-[#2563EB] text-[10px] font-medium">{s}</span>
            ))}
          </div>
        </Card>

        <Card className="p-4 flex flex-col justify-between gap-3">
          <div>
            <h3 className="text-sm font-semibold text-[#172033]">Volunteer Guidelines</h3>
            <p className="text-xs text-[#64748B] mt-1">
              Confirm that you have read reporting times, communication protocols, and emergency escalation policies.
            </p>
          </div>
          {data.rules_acknowledged ? (
            <Badge className="bg-[#F0FDF4] text-[#15803D] border-[#BBF7D0] w-fit">
              <CheckCircle2 className="h-3.5 w-3.5" /> Guidelines Acknowledged
            </Badge>
          ) : (
            <Button variant="success" size="sm" loading={acking} onClick={handleAck}>
              <CheckCircle2 className="h-3.5 w-3.5" /> Acknowledge Guidelines
            </Button>
          )}
        </Card>
      </div>

      {/* Assigned Event Shifts */}
      <Card className="p-5 space-y-3">
        <h3 className="text-sm font-semibold text-[#172033] flex items-center gap-1.5">
          <CalendarCheck className="h-4 w-4 text-[#2563EB]" /> My Assigned Events & Venues ({data.shifts.length})
        </h3>
        {data.shifts.length === 0 ? (
          <p className="text-xs text-[#64748B] py-4">
            You are currently in the standby reserve pool. Stay alert for incident deployment notifications.
          </p>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {data.shifts.map((s: any) => (
              <div key={`${s.event_code}-${s.slot}`} className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3.5 space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-xs font-semibold text-[#2563EB]">{s.event_code}</span>
                  <Badge className={statusBadgeClasses(s.status)}>{s.status}</Badge>
                </div>
                <div className="text-sm font-semibold text-[#172033]">{s.event_name}</div>
                <div className="text-xs text-[#475569] flex items-center gap-1.5">
                  <Clock className="h-3.5 w-3.5 text-[#64748B]" /> {s.slot}
                </div>
                <div className="text-xs text-[#475569] flex items-center gap-1.5">
                  <MapPin className="h-3.5 w-3.5 text-[#64748B]" /> {s.venue_name} · {s.venue_location}
                </div>
                {s.update_note && (
                  <div className="text-[11px] text-[#64748B] pt-1 border-t border-[#E2E8F0]">{s.update_note}</div>
                )}
              </div>
            ))}
          </div>
        )}
      </Card>

      {/* Important Notifications */}
      <Card className="p-5 space-y-3">
        <h3 className="text-sm font-semibold text-[#172033] flex items-center gap-1.5">
          <Bell className="h-4 w-4 text-[#2563EB]" /> Event Updates & Alerts
        </h3>
        {data.notifications.length === 0 ? (
          <p className="text-xs text-[#64748B]">No alerts right now.</p>
        ) : (
          <div className="space-y-2">
            {data.notifications.map((n: any) => (
              <div key={n.id} className="rounded-lg border border-[#E2E8F0] bg-white p-3 text-xs">
                <div className="font-semibold text-[#172033]">{n.title}</div>
                <p className="text-[#475569] mt-0.5">{n.message}</p>
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  )
}


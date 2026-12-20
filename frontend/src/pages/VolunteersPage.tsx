import React, { useCallback, useEffect, useState } from 'react'
import { Users, UserCheck, UserMinus, UserX, Search, KeyRound, UserPlus, ShieldOff, ChevronLeft, ChevronRight } from 'lucide-react'
import { api } from '@/services/api'
import { useAuth } from '@/context/AuthContext'
import type { VolunteerItem } from '@/types'
import { AlertBanner, Badge, Button, Card, InputField, KpiCard, LoadingState, Modal, SelectField } from '@/components/ui/common'
import { statusBadgeClasses } from '@/utils/format'

const PAGE_SIZE = 15

export const VolunteersPage: React.FC = () => {
  const { dataVersion, bumpDataVersion, canEdit, notify } = useAuth()
  const [vols, setVols] = useState<VolunteerItem[]>([])
  const [loading, setLoading] = useState(true)
  const [filter, setFilter] = useState('All')
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(1)
  const [busyId, setBusyId] = useState<number | null>(null)
  const [accountTarget, setAccountTarget] = useState<VolunteerItem | null>(null)
  const [accountForm, setAccountForm] = useState({ email: '', phone: '', department: 'Operations', responsibilities: '' })
  const [issuedCred, setIssuedCred] = useState<{ volunteer_code: string; email: string; temporary_password: string } | null>(null)

  const load = useCallback(() => {
    setLoading(true)
    api
      .getVolunteers()
      .then(setVols)
      .catch((e) => notify(e.message, 'error'))
      .finally(() => setLoading(false))
  }, [notify])

  useEffect(() => {
    load()
  }, [dataVersion, load])

  const handleToggle = async (vol: VolunteerItem) => {
    setBusyId(vol.id)
    try {
      await api.setVolunteerAvailability(vol.id, !vol.is_available, 'Updated via Workforce Management')
      notify(`${vol.volunteer_code} marked ${!vol.is_available ? 'available' : 'unavailable'}.`, 'success')
      bumpDataVersion()
    } catch (e: any) {
      notify(e.message || 'Sign in to update availability.', 'error')
    } finally {
      setBusyId(null)
    }
  }

  const handleCreateAccount = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!accountTarget) return
    setBusyId(accountTarget.id)
    try {
      const res = await api.createVolunteerAccount(accountTarget.id, accountForm)
      setIssuedCred(res)
      setAccountTarget(null)
      notify(`Created Volunteer Portal account for ${res.volunteer_code}.`, 'success')
      bumpDataVersion()
    } catch (err: any) {
      notify(err.message || 'Could not create volunteer account.', 'error')
    } finally {
      setBusyId(null)
    }
  }

  const handleResetPw = async (vol: VolunteerItem) => {
    setBusyId(vol.id)
    try {
      const res = await api.resetVolunteerPassword(vol.id)
      setIssuedCred(res)
      notify(`Temporary password reset for ${vol.volunteer_code}.`, 'success')
    } catch (err: any) {
      notify(err.message, 'error')
    } finally {
      setBusyId(null)
    }
  }

  const handleAccountStatus = async (vol: VolunteerItem, status: 'Active' | 'Deactivated' | 'Revoked') => {
    setBusyId(vol.id)
    try {
      await api.setVolunteerAccountStatus(vol.id, status)
      notify(`${vol.volunteer_code} account set to ${status}.`, 'info')
      bumpDataVersion()
    } catch (err: any) {
      notify(err.message, 'error')
    } finally {
      setBusyId(null)
    }
  }

  if (loading && vols.length === 0) return <LoadingState label="Loading Workforce Management..." />

  const assignedCnt = vols.filter((v) => v.assignment_status === 'Assigned').length
  const unassignedCnt = vols.filter((v) => v.assignment_status === 'Unassigned').length
  const unavailCnt = vols.filter((v) => !v.is_available).length

  const filtered = vols.filter((v) => {
    if (filter !== 'All' && v.assignment_status !== filter) return false
    if (search.trim()) {
      const s = search.toLowerCase()
      return (
        v.name.toLowerCase().includes(s) ||
        v.volunteer_code.toLowerCase().includes(s) ||
        v.skills.some((k) => k.toLowerCase().includes(s))
      )
    }
    return true
  })

  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE))
  const safePage = Math.min(page, totalPages)
  const pageRows = filtered.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE)

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-xl font-bold text-[#172033] tracking-tight">Workforce Management & Accounts</h2>
        <p className="text-sm text-[#64748B]">
          Conflict-free shift allocation balanced by the Scheduling Engine, plus secure one-time Volunteer Portal account provisioning.
        </p>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard title="Total Workforce" value={vols.length} icon={<Users className="h-4 w-4" />} accent="blue" />
        <KpiCard title="Assigned" value={assignedCnt} subtitle="Zero overlapping shifts" icon={<UserCheck className="h-4 w-4" />} accent="blue" />
        <KpiCard title="Unassigned Reserve" value={unassignedCnt} subtitle="Ready for incident deployment" icon={<UserMinus className="h-4 w-4" />} accent="green" />
        <KpiCard title="Unavailable" value={unavailCnt} icon={<UserX className="h-4 w-4" />} accent="red" />
      </div>

      <Card className="p-3 flex flex-col sm:flex-row gap-2">
        <div className="relative flex-1">
          <Search className="h-3.5 w-3.5 text-[#94A3B8] absolute left-3 top-2.5" />
          <input
            value={search}
            onChange={(e) => { setSearch(e.target.value); setPage(1) }}
            placeholder="Filter workforce table by ID, name, or skill..."
            className="w-full h-9 pl-8 pr-3 text-xs rounded-lg border border-[#E2E8F0] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20 focus:border-[#2563EB]"
          />
        </div>
        <SelectField value={filter} onChange={(e) => { setFilter(e.target.value); setPage(1) }} className="sm:w-48 text-xs">
          {['All', 'Assigned', 'Unassigned', 'Unavailable'].map((st) => (
            <option key={st} value={st}>Status: {st}</option>
          ))}
        </SelectField>
      </Card>

      <Card className="overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#F8FAFC] text-[#64748B] border-b border-[#E2E8F0]">
              <tr>
                <th className="py-3 px-4 font-semibold">Volunteer</th>
                <th className="py-3 px-3 font-semibold">Skills / Dept</th>
                <th className="py-3 px-3 font-semibold">Assigned Shifts</th>
                <th className="py-3 px-3 font-semibold text-center">Hours</th>
                <th className="py-3 px-3 font-semibold">Shift Status</th>
                <th className="py-3 px-3 font-semibold">Portal Account</th>
                <th className="py-3 px-4 font-semibold text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#F1F5F9]">
              {pageRows.map((vl) => (
                <tr key={vl.id} className="hover:bg-[#F8FAFC]">
                  <td className="py-3 px-4 whitespace-nowrap">
                    <div className="font-mono text-[#64748B]">{vl.volunteer_code}</div>
                    <div className="font-medium text-[#172033]">{vl.name}</div>
                  </td>
                  <td className="py-3 px-3">
                    <div className="text-[11px] font-medium text-[#475569] mb-1">{vl.department || 'Operations'}</div>
                    <div className="flex flex-wrap gap-1">
                      {vl.skills.map((s) => (
                        <span key={s} className="px-2 py-0.5 rounded bg-[#F1F5F9] text-[#475569] text-[10px] font-medium">
                          {s}
                        </span>
                      ))}
                    </div>
                  </td>
                  <td className="py-3 px-3 min-w-[200px]">
                    {vl.shifts.length === 0 ? (
                      <span className="text-[#94A3B8]">Reserve pool</span>
                    ) : (
                      <div className="space-y-1">
                        {vl.shifts.map((sh) => (
                          <div key={`${sh.event_code}-${sh.day}`} className="flex items-center gap-1.5 text-[11px]">
                            <span className="px-1.5 py-0.5 rounded bg-[#EFF6FF] text-[#2563EB] font-mono font-medium">
                              {sh.event_code}
                            </span>
                            <span className="text-[#475569] truncate">{sh.slot}</span>
                          </div>
                        ))}
                      </div>
                    )}
                  </td>
                  <td className="py-3 px-3 text-center tabular-nums text-[#172033] font-medium whitespace-nowrap">
                    {vl.assigned_hours}h / {vl.max_hours}h
                  </td>
                  <td className="py-3 px-3">
                    <Badge className={statusBadgeClasses(vl.assignment_status)}>{vl.assignment_status}</Badge>
                  </td>
                  <td className="py-3 px-3 whitespace-nowrap">
                    <Badge className={statusBadgeClasses(vl.account_status || 'Planned')}>
                      {vl.account_status || 'No Account'}
                    </Badge>
                  </td>
                  <td className="py-3 px-4 text-right whitespace-nowrap">
                    <div className="inline-flex items-center gap-1">
                      {canEdit && !vl.has_account && (
                        <Button
                          variant="secondary"
                          size="sm"
                          onClick={() => {
                            setAccountTarget(vl)
                            setAccountForm({
                              email: vl.email || '',
                              phone: vl.phone || '',
                              department: vl.department || 'Operations',
                              responsibilities: vl.responsibilities || '',
                            })
                          }}
                          title="Create Volunteer Portal login"
                        >
                          <UserPlus className="h-3.5 w-3.5" /> Portal
                        </Button>
                      )}
                      {canEdit && vl.has_account && (
                        <>
                          <Button variant="ghost" size="sm" onClick={() => handleResetPw(vl)} title="Reset temp password">
                            <KeyRound className="h-3.5 w-3.5 text-[#2563EB]" />
                          </Button>
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => handleAccountStatus(vl, vl.account_status === 'Active' ? 'Deactivated' : 'Active')}
                            title={vl.account_status === 'Active' ? 'Deactivate portal access' : 'Reactivate access'}
                          >
                            <ShieldOff className="h-3.5 w-3.5 text-[#F59E0B]" />
                          </Button>
                        </>
                      )}
                      <Button
                        variant="outline"
                        size="sm"
                        disabled={!canEdit}
                        loading={busyId === vl.id}
                        onClick={() => handleToggle(vl)}
                      >
                        {vl.is_available ? 'Away' : 'Restore'}
                      </Button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="px-4 py-3 border-t border-[#E2E8F0] flex items-center justify-between text-xs text-[#64748B]">
          <span>
            Showing {(safePage - 1) * PAGE_SIZE + 1}–{Math.min(safePage * PAGE_SIZE, filtered.length)} of {filtered.length}
          </span>
          <div className="flex items-center gap-1.5">
            <Button variant="outline" size="sm" disabled={safePage <= 1} onClick={() => setPage((p) => p - 1)}>
              <ChevronLeft className="h-3.5 w-3.5" />
            </Button>
            <span className="px-2 font-medium text-[#172033]">
              Page {safePage} / {totalPages}
            </span>
            <Button variant="outline" size="sm" disabled={safePage >= totalPages} onClick={() => setPage((p) => p + 1)}>
              <ChevronRight className="h-3.5 w-3.5" />
            </Button>
          </div>
        </div>
      </Card>

      <Modal
        open={Boolean(accountTarget)}
        onClose={() => setAccountTarget(null)}
        title={`Provision Volunteer Portal Account (${accountTarget?.volunteer_code})`}
        subtitle="Generates a unique cryptographic temporary password with mandatory change on first login."
      >
        <form onSubmit={handleCreateAccount} className="space-y-3">
          <InputField label="Email Address" type="email" value={accountForm.email} onChange={(e) => setAccountForm({ ...accountForm, email: e.target.value })} required />
          <div className="grid grid-cols-2 gap-3">
            <InputField label="Phone" value={accountForm.phone} onChange={(e) => setAccountForm({ ...accountForm, phone: e.target.value })} placeholder="+91 98..." />
            <InputField label="Assigned Department" value={accountForm.department} onChange={(e) => setAccountForm({ ...accountForm, department: e.target.value })} />
          </div>
          <InputField label="Responsibilities Note" value={accountForm.responsibilities} onChange={(e) => setAccountForm({ ...accountForm, responsibilities: e.target.value })} placeholder="e.g. Crowd guidance & main gate check-in" />
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setAccountTarget(null)}>Cancel</Button>
            <Button type="submit" loading={busyId === accountTarget?.id}>Create Account</Button>
          </div>
        </form>
      </Modal>

      <Modal
        open={Boolean(issuedCred)}
        onClose={() => setIssuedCred(null)}
        title={`Temporary Credentials Issued — ${issuedCred?.volunteer_code}`}
        subtitle="Copy and share securely now. This temporary password will not be shown again."
        maxWidth="max-w-md"
      >
        {issuedCred && (
          <div className="space-y-3 text-xs">
            <AlertBanner
              type="warning"
              message="Mandatory password change is enforced when this volunteer signs in for the first time."
            />
            <div className="p-3 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] space-y-1.5 font-mono">
              <div><span className="text-[#64748B]">Email:</span> <strong className="text-[#172033]">{issuedCred.email}</strong></div>
              <div><span className="text-[#64748B]">Temp Password:</span> <strong className="text-[#2563EB]">{issuedCred.temporary_password}</strong></div>
            </div>
            <div className="flex justify-end">
              <Button size="sm" onClick={() => setIssuedCred(null)}>Done</Button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  )
}

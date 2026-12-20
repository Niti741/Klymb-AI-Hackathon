import React, { useEffect, useState } from 'react'
import { Building2, MapPin, Users, IndianRupee, Lock, Unlock, AlertTriangle } from 'lucide-react'
import { api } from '@/services/api'
import { useAuth } from '@/context/AuthContext'
import type { VenueItem } from '@/types'
import { AlertBanner, Badge, Button, Card, ConfirmModal, LoadingState } from '@/components/ui/common'
import { formatINR, statusBadgeClasses } from '@/utils/format'

export const VenuesPage: React.FC = () => {
  const { dataVersion, bumpDataVersion, canEdit, notify } = useAuth()
  const [venues, setVenues] = useState<VenueItem[]>([])
  const [loading, setLoading] = useState(true)
  const [toggleTarget, setToggleTarget] = useState<VenueItem | null>(null)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    setLoading(true)
    api
      .getVenues()
      .then(setVenues)
      .catch((e) => notify(e.message, 'error'))
      .finally(() => setLoading(false))
  }, [dataVersion])

  const handleToggle = async () => {
    if (!toggleTarget) return
    setSaving(true)
    try {
      const nextOpen = !toggleTarget.is_available
      await api.setVenueStatus(
        toggleTarget.id,
        nextOpen,
        nextOpen ? 'Manually reopened by organizer.' : 'Manually closed by organizer. Re-optimize schedule to relocate upcoming events.'
      )
      notify(
        `${toggleTarget.venue_code} ${nextOpen ? 'reopened' : 'closed'}. Run Re-Optimize in Schedule to update assignments.`,
        'success'
      )
      setToggleTarget(null)
      bumpDataVersion()
    } catch (e: any) {
      notify(e.message || 'Action failed.', 'error')
    } finally {
      setSaving(false)
    }
  }

  if (loading && venues.length === 0) return <LoadingState label="Loading campus venues..." />

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-xl font-bold text-[#172033] tracking-tight">Venues & Utilization</h2>
        <p className="text-sm text-[#64748B]">
          All 10 campus venues with live seating capacities, equipment status, operating costs, and availability controls.
        </p>
      </div>

      {!canEdit && (
        <AlertBanner type="info" message="Sign in as Lead Organizer or Admin to close or reopen venues." />
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
        {venues.map((v) => (
          <Card key={v.id} className="p-4 flex flex-col gap-3">
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <span className="font-mono text-xs text-[#64748B]">{v.venue_code}</span>
                  <Badge className={statusBadgeClasses(v.status)}>{v.status}</Badge>
                </div>
                <h3 className="text-sm font-semibold text-[#172033] mt-1 truncate">{v.name}</h3>
                <div className="flex items-center gap-1 text-xs text-[#64748B] mt-0.5">
                  <MapPin className="h-3 w-3 shrink-0" />
                  <span className="truncate">{v.location}</span>
                </div>
              </div>
              <div className="h-9 w-9 rounded-lg bg-[#EFF6FF] text-[#2563EB] flex items-center justify-center shrink-0">
                <Building2 className="h-4 w-4" />
              </div>
            </div>

            <div className="grid grid-cols-3 gap-2 text-xs bg-[#F8FAFC] border border-[#E2E8F0] rounded-lg p-2.5">
              <div>
                <div className="text-[#64748B] flex items-center gap-1">
                  <Users className="h-3 w-3" /> Cap
                </div>
                <div className="font-bold text-[#172033]">{v.capacity}</div>
              </div>
              <div>
                <div className="text-[#64748B] flex items-center gap-1">
                  <IndianRupee className="h-3 w-3" /> Cost
                </div>
                <div className="font-bold text-[#172033]">{formatINR(v.operating_cost)}</div>
              </div>
              <div>
                <div className="text-[#64748B]">Booked</div>
                <div className="font-bold text-[#172033]">{v.booked_hours}h ({v.utilization_pct}%)</div>
              </div>
            </div>

            {/* Utilization Bar */}
            <div className="h-1.5 rounded-full bg-[#F1F5F9] overflow-hidden">
              <div
                className={`h-full rounded-full ${v.is_available ? 'bg-[#2563EB]' : 'bg-[#DC2626]'}`}
                style={{ width: `${Math.min(100, v.utilization_pct)}%` }}
              />
            </div>

            {/* Equipment */}
            <div className="flex flex-wrap gap-1">
              {v.equipment.map((eq) => {
                const failed = v.failed_equipment.includes(eq)
                return (
                  <span
                    key={eq}
                    className={`px-2 py-0.5 rounded-md text-[10px] font-medium border ${
                      failed
                        ? 'bg-[#FEF2F2] text-[#DC2626] border-[#FECACA] line-through'
                        : 'bg-[#F8FAFC] text-[#475569] border-[#E2E8F0]'
                    }`}
                  >
                    {failed && <AlertTriangle className="h-2.5 w-2.5 inline mr-0.5" />}
                    {eq}
                  </span>
                )
              })}
            </div>

            {/* Assigned Events */}
            <div className="border-t border-[#F1F5F9] pt-2.5 flex-1">
              <div className="text-[11px] font-semibold text-[#64748B] mb-1.5">
                Assigned Events ({v.events_count})
              </div>
              {v.assigned_events.length === 0 ? (
                <div className="text-xs text-[#94A3B8]">No upcoming events assigned.</div>
              ) : (
                <div className="space-y-1 max-h-28 overflow-y-auto pr-1">
                  {v.assigned_events.map((ae) => (
                    <div key={ae.event_code} className="flex items-center justify-between text-[11px] gap-2">
                      <span className="truncate text-[#172033]">
                        <span className="font-mono text-[#64748B] mr-1">{ae.event_code}</span>
                        {ae.name}
                      </span>
                      <span className="text-[#64748B] shrink-0">{ae.slot.split(' · ')[1]}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="pt-2 border-t border-[#F1F5F9]">
              <Button
                variant={v.is_available ? 'outline' : 'success'}
                size="sm"
                className="w-full"
                disabled={!canEdit}
                onClick={() => setToggleTarget(v)}
              >
                {v.is_available ? (
                  <>
                    <Lock className="h-3.5 w-3.5 text-[#DC2626]" /> Close Venue
                  </>
                ) : (
                  <>
                    <Unlock className="h-3.5 w-3.5" /> Reopen Venue
                  </>
                )}
              </Button>
            </div>
          </Card>
        ))}
      </div>

      <ConfirmModal
        open={!!toggleTarget}
        onClose={() => setToggleTarget(null)}
        onConfirm={handleToggle}
        loading={saving}
        danger={Boolean(toggleTarget?.is_available)}
        title={toggleTarget?.is_available ? `Close ${toggleTarget?.name}?` : `Reopen ${toggleTarget?.name}?`}
        description={
          toggleTarget?.is_available
            ? 'Closing this venue prevents future schedule assignments here. Run the OR-Tools optimizer afterwards to relocate any upcoming events cleanly.'
            : 'Reopening this venue restores it to the available capacity pool for future optimization runs.'
        }
        confirmLabel={toggleTarget?.is_available ? 'Close Venue' : 'Reopen Venue'}
      />
    </div>
  )
}


import React, { useMemo, useState } from 'react'
import {
  ZoomIn,
  ZoomOut,
  Lock,
  Users,
  Clock,
  Building2,
  AlertTriangle,
  Play,
  SkipBack,
  SkipForward,
  CheckCircle2,
  XCircle,
} from 'lucide-react'
import type { RevisionItem, VenueItem } from '@/types'
import { Badge, Button, Card, Modal, SelectField, AlertBanner } from '@/components/ui/common'
import { formatINR, formatMinutes, statusBadgeClasses } from '@/utils/format'

const START_MIN = 540   // 09:00
const END_MIN = 1200    // 20:00
const TOTAL_MINS = END_MIN - START_MIN
const SLOT_STEP = 30

interface TimelineBoardProps {
  snapshots: any[]
  venues: VenueItem[]
  revisions: RevisionItem[]
  canEdit: boolean
  onMoveEvent: (eventId: number, venueId: number, day: number, startMinute: number) => Promise<void>
  onLoadRevision: (revisionId: number) => Promise<void>
}

export const TimelineBoard: React.FC<TimelineBoardProps> = ({
  snapshots,
  venues,
  revisions,
  canEdit,
  onMoveEvent,
  onLoadRevision,
}) => {
  const [day, setDay] = useState(1)
  const [zoom, setZoom] = useState(100)
  const [venueFilter, setVenueFilter] = useState('All')
  const [categoryFilter, setCategoryFilter] = useState('All')
  const [statusFilter, setStatusFilter] = useState('All')
  const [selectedEvent, setSelectedEvent] = useState<any | null>(null)
  const [dragEvent, setDragEvent] = useState<any | null>(null)
  const [dragTarget, setDragTarget] = useState<{ venueId: number; minute: number } | null>(null)
  const [moveError, setMoveError] = useState<string | null>(null)
  const [moving, setMoving] = useState(false)
  const [compareIdx, setCompareIdx] = useState<number>(0)
  const [playing, setPlaying] = useState(false)

  // Chronological order for Revision Comparison Mode (Original -> Update 1 -> Update 2 -> Update 3)
  const chronoRevs = useMemo(() => [...revisions].sort((a, b) => a.revision_number - b.revision_number), [revisions])

  const categories = useMemo(
    () => ['All', ...Array.from(new Set(snapshots.map((s) => s.category || 'General'))).sort()],
    [snapshots]
  )

  const filteredSnaps = useMemo(
    () =>
      snapshots.filter((s) => {
        if (s.day !== day) return false
        if (venueFilter !== 'All' && s.venue_code !== venueFilter) return false
        if (categoryFilter !== 'All' && (s.category || 'General') !== categoryFilter) return false
        if (statusFilter !== 'All' && s.status !== statusFilter) return false
        return true
      }),
    [snapshots, day, venueFilter, categoryFilter, statusFilter]
  )

  const visibleVenues = useMemo(
    () =>
      venues.filter((v) => {
        if (venueFilter !== 'All' && v.venue_code !== venueFilter) return false
        return true
      }),
    [venues, venueFilter]
  )

  const cancelledOnDay = useMemo(
    () => snapshots.filter((s) => s.status === 'Cancelled'),
    [snapshots]
  )

  const boardWidthPx = Math.round(980 * (zoom / 100))

  // Current-time vertical indicator (clamped neatly inside operating window for live clarity)
  const now = new Date()
  const nowMins = now.getHours() * 60 + now.getMinutes()
  const currentIndicatorMin = nowMins >= START_MIN && nowMins <= END_MIN ? nowMins : 780 // 13:00 demo marker when off-hours
  const indicatorPct = ((currentIndicatorMin - START_MIN) / TOTAL_MINS) * 100

  const handleDropOnLane = async (e: React.DragEvent, venue: VenueItem) => {
    e.preventDefault()
    setDragTarget(null)
    if (!dragEvent || !canEdit || dragEvent.was_locked_completed) return
    const rect = (e.currentTarget as HTMLDivElement).getBoundingClientRect()
    const ratio = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width))
    const rawMin = START_MIN + ratio * TOTAL_MINS
    const snapped = Math.round(rawMin / SLOT_STEP) * SLOT_STEP
    const clampedStart = Math.max(START_MIN, Math.min(END_MIN - (dragEvent.duration_minutes || 60), snapped))

    setMoveError(null)
    setMoving(true)
    try {
      await onMoveEvent(dragEvent.event_id, venue.id, day, clampedStart)
    } catch (err: any) {
      setMoveError(err.message || 'Move rejected by constraint validator.')
    } finally {
      setMoving(false)
      setDragEvent(null)
    }
  }

  const stepRevision = async (idx: number) => {
    if (!chronoRevs[idx]) return
    setCompareIdx(idx)
    await onLoadRevision(chronoRevs[idx].id)
  }

  const playRevisions = async () => {
    if (chronoRevs.length < 2 || playing) return
    setPlaying(true)
    for (let i = 0; i < chronoRevs.length; i++) {
      setCompareIdx(i)
      await onLoadRevision(chronoRevs[i].id)
      if (i < chronoRevs.length - 1) {
        await new Promise((res) => setTimeout(res, 1100))
      }
    }
    setPlaying(false)
  }

  const hours = Array.from({ length: 12 }, (_, i) => 9 + i)

  return (
    <div className="space-y-4">
      {/* Interactive Toolbar */}
      <Card className="p-3.5 flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-lg border border-[#E2E8F0] p-0.5 bg-[#F8FAFC]">
            {[1, 2].map((d) => (
              <button
                key={d}
                onClick={() => setDay(d)}
                className={`px-3 py-1 rounded-md text-xs font-medium cursor-pointer transition-colors ${
                  day === d ? 'bg-white text-[#2563EB] shadow-xs' : 'text-[#64748B]'
                }`}
              >
                Day {d}
              </button>
            ))}
          </div>

          <SelectField value={venueFilter} onChange={(e) => setVenueFilter(e.target.value)} className="w-40 h-8 text-xs">
            <option value="All">All Venues</option>
            {venues.map((v) => (
              <option key={v.venue_code} value={v.venue_code}>
                {v.venue_code} ({v.capacity})
              </option>
            ))}
          </SelectField>

          <SelectField value={categoryFilter} onChange={(e) => setCategoryFilter(e.target.value)} className="w-36 h-8 text-xs">
            {categories.map((c) => (
              <option key={c} value={c}>
                {c === 'All' ? 'All Categories' : c}
              </option>
            ))}
          </SelectField>

          <SelectField value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="w-32 h-8 text-xs">
            {['All', 'Scheduled', 'Completed', 'Moved', 'Cancelled'].map((st) => (
              <option key={st} value={st}>
                {st === 'All' ? 'All Status' : st}
              </option>
            ))}
          </SelectField>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex items-center gap-1 rounded-lg border border-[#E2E8F0] bg-white px-2 h-8 text-xs">
            <button
              onClick={() => setZoom((z) => Math.max(70, z - 15))}
              className="p-0.5 text-[#64748B] hover:text-[#172033] cursor-pointer"
              aria-label="Zoom out"
            >
              <ZoomOut className="h-3.5 w-3.5" />
            </button>
            <span className="font-mono text-[11px] w-10 text-center text-[#172033]">{zoom}%</span>
            <button
              onClick={() => setZoom((z) => Math.min(160, z + 15))}
              className="p-0.5 text-[#64748B] hover:text-[#172033] cursor-pointer"
              aria-label="Zoom in"
            >
              <ZoomIn className="h-3.5 w-3.5" />
            </button>
          </div>
          {canEdit && (
            <span className="text-[11px] text-[#64748B]">
              Drag & drop events onto open lanes (backend-validated)
            </span>
          )}
        </div>
      </Card>

      {/* Animated Revision Comparison Stepper */}
      {chronoRevs.length >= 2 && (
        <Card className="p-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3 bg-[#EFF6FF]/45 border-[#BFDBFE]">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-semibold text-[#1D4ED8]">Revision Playback:</span>
            {chronoRevs.map((r, i) => (
              <button
                key={r.id}
                onClick={() => stepRevision(i)}
                className={`px-2.5 py-1 rounded-md text-xs font-mono font-medium cursor-pointer border transition-all ${
                  compareIdx === i
                    ? 'bg-[#2563EB] text-white border-[#2563EB]'
                    : 'bg-white text-[#475569] border-[#E2E8F0] hover:border-[#2563EB]'
                }`}
              >
                {r.revision_code}
              </button>
            ))}
          </div>
          <div className="flex items-center gap-1.5">
            <Button variant="outline" size="sm" disabled={compareIdx <= 0} onClick={() => stepRevision(compareIdx - 1)}>
              <SkipBack className="h-3.5 w-3.5" />
            </Button>
            <Button variant="primary" size="sm" loading={playing} onClick={playRevisions}>
              <Play className="h-3.5 w-3.5" /> Animate Movements
            </Button>
            <Button variant="outline" size="sm" disabled={compareIdx >= chronoRevs.length - 1} onClick={() => stepRevision(compareIdx + 1)}>
              <SkipForward className="h-3.5 w-3.5" />
            </Button>
          </div>
        </Card>
      )}

      {moveError && (
        <AlertBanner
          type="error"
          title="Schedule Move Rejected (Hard Constraint Violated)"
          message={moveError}
        />
      )}

      {/* Gantt Board */}
      <Card className="p-4 overflow-hidden">
        <div className="flex flex-wrap items-center gap-4 text-[11px] text-[#64748B] mb-3">
          <span className="inline-flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm bg-[#DBEAFE] border border-[#93C5FD]" /> Scheduled</span>
          <span className="inline-flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm bg-[#DCFCE7] border border-[#86EFAC]" /> Completed (Immutable)</span>
          <span className="inline-flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm bg-[#FEF3C7] border border-[#FCD34D]" /> Moved / Adjusted</span>
          <span className="inline-flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm bg-[#FEE2E2] border border-[#FCA5A5]" /> Closed Venue / Cancelled</span>
          <span className="inline-flex items-center gap-1.5"><span className="h-3 w-0.5 bg-[#DC2626]" /> Time Marker ({formatMinutes(currentIndicatorMin)})</span>
          {moving && <span className="text-[#2563EB] font-medium">Validating constraints with backend...</span>}
        </div>

        <div className="overflow-x-auto pb-2">
          <div style={{ width: `${boardWidthPx + 190}px` }} className="space-y-1.5">
            {/* Horizontal Time Axis */}
            <div className="flex items-center">
              <div className="w-[186px] shrink-0 text-[11px] font-semibold text-[#64748B] px-2">Venue Lane (Cap)</div>
              <div className="flex-1 relative h-6 border-b border-[#E2E8F0]">
                {hours.map((h, i) => (
                  <div
                    key={h}
                    style={{ left: `${(i / 11) * 100}%` }}
                    className="absolute top-0 text-[10px] font-mono text-[#64748B] -translate-x-1/2"
                  >
                    {`${String(h).padStart(2, '0')}:00`}
                  </div>
                ))}
              </div>
            </div>

            {/* Vertical Venue Lanes */}
            {visibleVenues.map((venue) => {
              const items = filteredSnaps.filter((s) => s.venue_code === venue.venue_code && s.status !== 'Cancelled')
              const isDropHover = dragTarget?.venueId === venue.id
              return (
                <div key={venue.id} className="flex items-stretch gap-2">
                  {/* Venue Label */}
                  <div className={`w-[178px] shrink-0 rounded-lg border px-2.5 py-2 flex flex-col justify-center ${
                    !venue.is_available ? 'bg-[#FEF2F2] border-[#FECACA]' : 'bg-white border-[#E2E8F0]'
                  }`}>
                    <div className="flex items-center justify-between gap-1">
                      <span className="font-mono text-[10px] text-[#64748B]">{venue.venue_code}</span>
                      <span className={`text-[10px] font-medium ${venue.is_available ? 'text-[#16A34A]' : 'text-[#DC2626]'}`}>
                        {venue.is_available ? `Cap ${venue.capacity}` : 'CLOSED'}
                      </span>
                    </div>
                    <div className="text-xs font-medium text-[#172033] truncate">{venue.name.replace('Venue A: ', '').replace('Venue B: ', '')}</div>
                  </div>

                  {/* Interactive Time Grid Lane */}
                  <div
                    onDragOver={(e) => {
                      if (!canEdit || !dragEvent) return
                      e.preventDefault()
                      setDragTarget({ venueId: venue.id, minute: 0 })
                    }}
                    onDragLeave={() => setDragTarget(null)}
                    onDrop={(e) => handleDropOnLane(e, venue)}
                    className={`flex-1 h-16 rounded-lg border relative overflow-hidden transition-colors ${
                      !venue.is_available
                        ? 'bg-[#FEF2F2]/60 border-[#FECACA]'
                        : isDropHover
                        ? 'bg-[#EFF6FF] border-[#2563EB] border-dashed'
                        : 'bg-[#F8FAFC] border-[#E2E8F0]'
                    }`}
                  >
                    {/* Hourly grid lines */}
                    {hours.slice(1, -1).map((_, i) => (
                      <div
                        key={i}
                        style={{ left: `${((i + 1) / 11) * 100}%` }}
                        className="absolute top-0 bottom-0 w-px bg-[#E2E8F0]/70 pointer-events-none"
                      />
                    ))}

                    {/* Current-time vertical marker */}
                    <div
                      style={{ left: `${indicatorPct}%` }}
                      className="absolute top-0 bottom-0 w-0.5 bg-[#DC2626]/70 pointer-events-none z-10"
                    />

                    {/* Event Cards */}
                    {items.map((ev) => {
                      const start = ev.start_minute ?? START_MIN
                      const end = ev.end_minute ?? start + 60
                      const leftPct = ((start - START_MIN) / TOTAL_MINS) * 100
                      const widthPct = Math.max(4.5, ((end - start) / TOTAL_MINS) * 100)
                      const locked = Boolean(ev.was_locked_completed)
                      const cardColor = locked
                        ? 'bg-[#DCFCE7] border-[#4ADE80] text-[#14532D]'
                        : ev.status === 'Moved'
                        ? 'bg-[#FEF3C7] border-[#FBBF24] text-[#78350F]'
                        : 'bg-[#DBEAFE] border-[#60A5FA] text-[#1E3A8A]'

                      return (
                        <button
                          key={ev.event_code}
                          type="button"
                          draggable={canEdit && !locked}
                          onDragStart={() => {
                            setMoveError(null)
                            setDragEvent(ev)
                          }}
                          onDragEnd={() => {
                            setDragEvent(null)
                            setDragTarget(null)
                          }}
                          onClick={() => setSelectedEvent(ev)}
                          style={{ left: `${leftPct}%`, width: `${widthPct}%` }}
                          className={`absolute top-1.5 bottom-1.5 rounded-lg border px-2 py-1 text-left overflow-hidden shadow-xs transition-all duration-500 hover:shadow-md hover:z-20 cursor-pointer ${cardColor} ${
                            canEdit && !locked ? 'active:opacity-75' : ''
                          }`}
                          title={`${ev.event_code} ${ev.event_name} (${ev.slot})`}
                        >
                          <div className="flex items-center justify-between gap-1 text-[10px] font-bold leading-none">
                            <span className="truncate flex items-center gap-0.5">
                              {locked && <Lock className="h-2.5 w-2.5 shrink-0" />}
                              {ev.event_code}
                            </span>
                            <span className="inline-flex items-center gap-0.5 opacity-80 shrink-0">
                              <Users className="h-2.5 w-2.5" />
                              {ev.volunteer_count}
                            </span>
                          </div>
                          <div className="text-[11px] font-medium truncate mt-0.5 leading-tight">{ev.event_name}</div>
                          <div className="text-[9px] opacity-75 truncate mt-0.5">
                            {ev.expected_attendees || 0}/{venue.capacity} · {ev.duration_minutes || end - start}m
                          </div>
                        </button>
                      )
                    })}
                  </div>
                </div>
              )
            })}
          </div>
        </div>
      </Card>

      {/* Cancelled Events Strip */}
      {cancelledOnDay.length > 0 && (
        <Card className="p-3.5 border-[#FECACA] bg-[#FEF2F2]/50">
          <div className="text-xs font-semibold text-[#B91C1C] flex items-center gap-1.5 mb-2">
            <XCircle className="h-3.5 w-3.5" /> Cancelled Events ({cancelledOnDay.length}) — Excluded from Active Venues
          </div>
          <div className="flex flex-wrap gap-2">
            {cancelledOnDay.map((c) => (
              <button
                key={c.event_code}
                onClick={() => setSelectedEvent(c)}
                className="px-2.5 py-1.5 rounded-lg bg-white border border-[#FECACA] text-xs text-left hover:shadow-xs cursor-pointer"
              >
                <span className="font-mono text-[#DC2626] font-semibold mr-1.5">{c.event_code}</span>
                <span className="text-[#172033]">{c.event_name}</span>
              </button>
            ))}
          </div>
        </Card>
      )}

      {/* Event Inspector Modal */}
      <Modal
        open={Boolean(selectedEvent)}
        onClose={() => setSelectedEvent(null)}
        title={selectedEvent ? `${selectedEvent.event_code} — ${selectedEvent.event_name}` : ''}
        subtitle={selectedEvent?.slot || 'Unscheduled'}
        maxWidth="max-w-lg"
      >
        {selectedEvent && (
          <div className="space-y-4 text-xs">
            <div className="flex flex-wrap items-center gap-2">
              <Badge className={statusBadgeClasses(selectedEvent.status)}>{selectedEvent.status}</Badge>
              <Badge className="bg-[#F1F5F9] text-[#475569] border-[#E2E8F0]">{selectedEvent.category || 'General'}</Badge>
              {selectedEvent.was_locked_completed && (
                <Badge className="bg-[#F0FDF4] text-[#15803D] border-[#BBF7D0]">
                  <Lock className="h-3 w-3" /> Frozen Immutable
                </Badge>
              )}
            </div>

            <div className="grid grid-cols-2 gap-2.5">
              <div className="p-2.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0]">
                <div className="text-[#64748B] flex items-center gap-1"><Building2 className="h-3 w-3" /> Venue & Capacity</div>
                <div className="font-semibold text-[#172033] mt-0.5">
                  {selectedEvent.venue_name ? `${selectedEvent.venue_name} (cap ${selectedEvent.venue_capacity ?? '—'})` : 'Unassigned'}
                </div>
              </div>
              <div className="p-2.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0]">
                <div className="text-[#64748B] flex items-center gap-1"><Clock className="h-3 w-3" /> Duration & Attendance</div>
                <div className="font-semibold text-[#172033] mt-0.5">
                  {selectedEvent.duration_minutes || 60} min · {selectedEvent.expected_attendees || 0} attendees
                </div>
              </div>
              <div className="p-2.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0]">
                <div className="text-[#64748B] flex items-center gap-1"><Users className="h-3 w-3" /> Assigned Workforce</div>
                <div className="font-semibold text-[#172033] mt-0.5">
                  {selectedEvent.volunteer_count} / {selectedEvent.min_volunteers ?? selectedEvent.volunteer_count} min
                  {selectedEvent.volunteer_codes?.length > 0 && (
                    <span className="block text-[10px] font-normal text-[#64748B] mt-0.5">{selectedEvent.volunteer_codes.join(', ')}</span>
                  )}
                </div>
              </div>
              <div className="p-2.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0]">
                <div className="text-[#64748B]">Total Event Cost</div>
                <div className="font-semibold text-[#172033] mt-0.5">{formatINR(selectedEvent.total_cost)}</div>
              </div>
            </div>

            {selectedEvent.speaker_name && (
              <div className="text-[#475569]">
                <strong>Speaker:</strong> {selectedEvent.speaker_name}
              </div>
            )}

            {selectedEvent.required_equipment?.length > 0 && (
              <div className="flex flex-wrap gap-1 items-center">
                <span className="font-semibold text-[#172033] mr-1">Equipment:</span>
                {selectedEvent.required_equipment.map((eq: string) => (
                  <span key={eq} className="px-2 py-0.5 rounded bg-[#F1F5F9] text-[#475569] text-[10px]">
                    {eq}
                  </span>
                ))}
              </div>
            )}

            <div className="rounded-lg bg-[#EFF6FF] border border-[#BFDBFE] p-3 text-[#1E40AF] flex items-start gap-2">
              {selectedEvent.status === 'Cancelled' ? (
                <AlertTriangle className="h-4 w-4 text-[#DC2626] shrink-0 mt-0.5" />
              ) : (
                <CheckCircle2 className="h-4 w-4 text-[#2563EB] shrink-0 mt-0.5" />
              )}
              <div>
                <div className="font-semibold text-[11px] uppercase tracking-wide mb-0.5">Decision Rationale</div>
                <div className="leading-snug">{selectedEvent.reason || 'Verified feasible by OR-Tools CP-SAT.'}</div>
              </div>
            </div>
          </div>
        )}
      </Modal>
    </div>
  )
}


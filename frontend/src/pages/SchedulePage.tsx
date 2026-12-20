import React, { useCallback, useEffect, useState } from 'react'
import {
  RefreshCw,
  GitCompare,
  Sparkles,
  Calendar,
  List,
  CheckCircle2,
  Lock,
} from 'lucide-react'
import { api } from '@/services/api'
import { useAuth } from '@/context/AuthContext'
import type { RevisionItem, VenueItem } from '@/types'
import { AlertBanner, Badge, Button, Card, LoadingState, SelectField } from '@/components/ui/common'
import { TimelineBoard } from '@/components/TimelineBoard'
import { formatINR, statusBadgeClasses } from '@/utils/format'

export const SchedulePage: React.FC = () => {
  const { dataVersion, bumpDataVersion, canEdit, notify } = useAuth()
  const [current, setCurrent] = useState<RevisionItem | null>(null)
  const [revisions, setRevisions] = useState<RevisionItem[]>([])
  const [venues, setVenues] = useState<VenueItem[]>([])
  const [selectedRevId, setSelectedRevId] = useState<number | null>(null)
  const [compareA, setCompareA] = useState<number | ''>('')
  const [compareB, setCompareB] = useState<number | ''>('')
  const [comparison, setComparison] = useState<any | null>(null)
  const [viewMode, setViewMode] = useState<'timeline' | 'table'>('timeline')
  const [loading, setLoading] = useState(true)
  const [optimizing, setOptimizing] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const [sched, revs, vens] = await Promise.all([
        api.getSchedule(),
        api.getRevisions(),
        api.getVenues(),
      ])
      setRevisions(revs)
      setVenues(vens)
      setCurrent(sched)
      if (sched?.id) setSelectedRevId(sched.id)
      if (revs.length >= 2) {
        setCompareB(revs[0].id)
        setCompareA(revs[1].id)
      }
    } catch (e: any) {
      notify(e.message || 'Failed to load Resource Allocation Timeline.', 'error')
    } finally {
      setLoading(false)
    }
  }, [notify])

  useEffect(() => {
    load()
  }, [dataVersion, load])

  const loadRevision = async (revId: number) => {
    setSelectedRevId(revId)
    try {
      const r = await api.getRevision(revId)
      setCurrent(r)
    } catch (e: any) {
      notify(e.message || 'Failed to load revision.', 'error')
    }
  }

  const handleMoveEvent = async (eventId: number, venueId: number, day: number, startMinute: number) => {
    const res = await api.moveEvent(eventId, venueId, day, startMinute)
    notify(`Moved ${res.event_code} to ${res.venue_name} (${res.slot}). All constraints verified.`, 'success')
    bumpDataVersion()
  }

  const handleOptimize = async () => {
    setOptimizing(true)
    try {
      const r = await api.optimizeSchedule()
      setCurrent(r)
      notify(`Scheduling Engine complete (${r.revision_code}): ${r.hard_violations} hard violations.`, 'success')
      bumpDataVersion()
    } catch (e: any) {
      notify(e.message || 'Sign in as Festival Organizer or Admin to optimize.', 'error')
    } finally {
      setOptimizing(false)
    }
  }

  const handleCompare = async () => {
    if (!compareA || !compareB || compareA === compareB) return
    try {
      const res = await api.compareRevisions(Number(compareA), Number(compareB))
      setComparison(res)
    } catch (e: any) {
      notify(e.message || 'Comparison failed.', 'error')
    }
  }

  if (loading && !current) return <LoadingState label="Loading Resource Allocation Timeline..." />

  const snapshots = current?.snapshots || []

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-[#172033] tracking-tight">Resource Allocation Timeline</h2>
          <p className="text-sm text-[#64748B] mt-0.5">
            Interactive Gantt view powered by the Scheduling Engine (Google OR-Tools CP-SAT). Every drag-and-drop move is validated server-side.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-lg border border-[#E2E8F0] bg-white p-0.5">
            <button
              onClick={() => setViewMode('timeline')}
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-medium cursor-pointer ${
                viewMode === 'timeline' ? 'bg-[#EFF6FF] text-[#2563EB]' : 'text-[#64748B]'
              }`}
            >
              <Calendar className="h-3.5 w-3.5" /> Gantt Timeline
            </button>
            <button
              onClick={() => setViewMode('table')}
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-medium cursor-pointer ${
                viewMode === 'table' ? 'bg-[#EFF6FF] text-[#2563EB]' : 'text-[#64748B]'
              }`}
            >
              <List className="h-3.5 w-3.5" /> Table
            </button>
          </div>
          <Button variant="primary" size="sm" onClick={handleOptimize} loading={optimizing} disabled={!canEdit}>
            <RefreshCw className="h-3.5 w-3.5" /> Run Scheduling Engine
          </Button>
        </div>
      </div>

      {current && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          <Card className="p-4 lg:col-span-2 flex flex-col gap-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2">
                <SelectField
                  value={selectedRevId ?? ''}
                  onChange={(e) => loadRevision(Number(e.target.value))}
                  className="w-52 font-mono text-xs"
                >
                  {revisions.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.revision_code} · {r.trigger_type}
                    </option>
                  ))}
                </SelectField>
                <Badge className="bg-[#F0FDF4] text-[#15803D] border-[#BBF7D0]">
                  <CheckCircle2 className="h-3 w-3" /> {current.solver_status} ({current.solver_time_ms}ms)
                </Badge>
              </div>
              <span className="text-xs text-[#64748B]">
                Score: <strong className="text-[#172033]">{current.score_total.toFixed(1)}/100</strong>
              </span>
            </div>
            <p className="text-xs text-[#475569]">{current.trigger_description}</p>
            <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 text-xs">
              <div className="rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] p-2">
                <div className="text-[#64748B]">Completed</div>
                <div className="font-bold text-[#16A34A] text-sm">{current.events_completed}</div>
              </div>
              <div className="rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] p-2">
                <div className="text-[#64748B]">Scheduled</div>
                <div className="font-bold text-[#2563EB] text-sm">{current.events_scheduled}</div>
              </div>
              <div className="rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] p-2">
                <div className="text-[#64748B]">Moved</div>
                <div className="font-bold text-[#F59E0B] text-sm">{current.events_moved}</div>
              </div>
              <div className="rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] p-2">
                <div className="text-[#64748B]">Cancelled</div>
                <div className="font-bold text-[#DC2626] text-sm">{current.events_cancelled}</div>
              </div>
              <div className="rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] p-2">
                <div className="text-[#64748B]">Remaining</div>
                <div className="font-bold text-[#172033] text-sm">{formatINR(current.remaining_funds)}</div>
              </div>
            </div>
          </Card>

          <Card className="p-4 flex flex-col gap-2">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-[#172033] flex items-center gap-1.5">
                <Sparkles className="h-3.5 w-3.5 text-[#2563EB]" /> AI Decision Summary
              </span>
              {current.ai_explanation && (
                <Badge className="bg-[#EFF6FF] text-[#2563EB] border-[#BFDBFE] text-[10px]">
                  {current.ai_explanation.source === 'nvidia_nim' ? 'NVIDIA NIM' : 'Fallback'}
                </Badge>
              )}
            </div>
            {current.ai_explanation ? (
              <>
                <p className="text-xs text-[#475569] leading-relaxed">{current.ai_explanation.summary}</p>
                <div className="text-[11px] text-[#64748B] mt-auto pt-2 border-t border-[#F1F5F9]">
                  {current.ai_explanation.financial_summary}
                </div>
              </>
            ) : (
              <p className="text-xs text-[#64748B]">
                Run a revision or incident update to generate an AI Operations Assistant explanation.
              </p>
            )}
          </Card>
        </div>
      )}

      {current && current.hard_violations > 0 && (
        <AlertBanner
          type="error"
          title="Hard Constraint Violation Detected"
          message={`${current.hard_violations} violation(s) found by the independent verifier. Re-run the Scheduling Engine immediately.`}
        />
      )}

      {viewMode === 'timeline' ? (
        <TimelineBoard
          snapshots={snapshots}
          venues={venues}
          revisions={revisions}
          canEdit={canEdit}
          onMoveEvent={handleMoveEvent}
          onLoadRevision={loadRevision}
        />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#F8FAFC] text-[#64748B] border-b border-[#E2E8F0]">
                <tr>
                  <th className="py-3 px-4 font-semibold">Event</th>
                  <th className="py-3 px-3 font-semibold">Time Slot</th>
                  <th className="py-3 px-3 font-semibold">Venue</th>
                  <th className="py-3 px-3 font-semibold">Speaker</th>
                  <th className="py-3 px-3 font-semibold">Workforce</th>
                  <th className="py-3 px-3 font-semibold text-right">Cost</th>
                  <th className="py-3 px-3 font-semibold">Status</th>
                  <th className="py-3 px-4 font-semibold">Decision Rationale</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F1F5F9]">
                {snapshots.map((s) => (
                  <tr key={s.event_code} className="hover:bg-[#F8FAFC]">
                    <td className="py-3 px-4 whitespace-nowrap">
                      <div className="flex items-center gap-1.5">
                        {s.was_locked_completed && (
                          <span title="Locked completed" className="inline-flex">
                            <Lock className="h-3 w-3 text-[#16A34A]" />
                          </span>
                        )}
                        <span className="font-mono text-[#64748B]">{s.event_code}</span>
                      </div>
                      <div className="font-medium text-[#172033]">{s.event_name}</div>
                    </td>
                    <td className="py-3 px-3 text-[#475569] whitespace-nowrap">{s.slot}</td>
                    <td className="py-3 px-3 text-[#475569] whitespace-nowrap">
                      {s.venue_name ? `${s.venue_name} (${s.venue_code})` : '—'}
                    </td>
                    <td className="py-3 px-3 text-[#475569] whitespace-nowrap">{s.speaker_name || '—'}</td>
                    <td className="py-3 px-3 text-[#475569]">
                      <span className="font-medium text-[#172033]">{s.volunteer_count}</span>
                      {s.volunteer_codes?.length > 0 && (
                        <span className="text-[10px] text-[#64748B] block max-w-[140px] truncate">
                          {s.volunteer_codes.join(', ')}
                        </span>
                      )}
                    </td>
                    <td className="py-3 px-3 text-right tabular-nums font-medium text-[#172033]">
                      {formatINR(s.total_cost)}
                    </td>
                    <td className="py-3 px-3">
                      <Badge className={statusBadgeClasses(s.status)}>{s.status}</Badge>
                    </td>
                    <td className="py-3 px-4 text-[#64748B] max-w-xs">{s.reason}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {/* Revision Diff Comparison */}
      {revisions.length >= 2 && (
        <Card className="p-4 space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div>
              <h3 className="text-sm font-semibold text-[#172033] flex items-center gap-1.5">
                <GitCompare className="h-4 w-4 text-[#2563EB]" /> Revision Comparison Diff
              </h3>
              <p className="text-xs text-[#64748B]">Compare any two Audit Trail revisions side-by-side.</p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <SelectField value={compareA} onChange={(e) => setCompareA(Number(e.target.value))} className="w-36 text-xs font-mono">
                {revisions.map((r) => (
                  <option key={r.id} value={r.id}>{r.revision_code}</option>
                ))}
              </SelectField>
              <span className="text-xs text-[#64748B]">vs</span>
              <SelectField value={compareB} onChange={(e) => setCompareB(Number(e.target.value))} className="w-36 text-xs font-mono">
                {revisions.map((r) => (
                  <option key={r.id} value={r.id}>{r.revision_code}</option>
                ))}
              </SelectField>
              <Button variant="secondary" size="sm" onClick={handleCompare}>Compare</Button>
            </div>
          </div>

          {comparison && (
            <div className="space-y-3">
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
                <div className="p-2.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0]">
                  <span className="text-[#64748B]">Budget Delta</span>
                  <div className="font-bold text-[#172033]">{formatINR(comparison.delta.budget)}</div>
                </div>
                <div className="p-2.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0]">
                  <span className="text-[#64748B]">Spending Delta</span>
                  <div className="font-bold text-[#172033]">{formatINR(comparison.delta.spending)}</div>
                </div>
                <div className="p-2.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0]">
                  <span className="text-[#64748B]">Cancelled Delta</span>
                  <div className="font-bold text-[#172033]">{comparison.delta.cancelled}</div>
                </div>
                <div className="p-2.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0]">
                  <span className="text-[#64748B]">Score Delta</span>
                  <div className="font-bold text-[#172033]">{comparison.delta.score.toFixed(1)}</div>
                </div>
              </div>
              {comparison.event_diffs.length === 0 ? (
                <p className="text-xs text-[#64748B]">No event differences between these two revisions.</p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="text-[#64748B] border-b border-[#E2E8F0]">
                      <tr>
                        <th className="py-2 pr-3 font-medium">Event</th>
                        <th className="py-2 pr-3 font-medium">Before ({comparison.rev_a.revision_code})</th>
                        <th className="py-2 pr-3 font-medium">After ({comparison.rev_b.revision_code})</th>
                        <th className="py-2 font-medium">Reason</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#F1F5F9]">
                      {comparison.event_diffs.map((d: any) => (
                        <tr key={d.event_code}>
                          <td className="py-2 pr-3 font-medium text-[#172033] whitespace-nowrap">{d.event_code} · {d.event_name}</td>
                          <td className="py-2 pr-3 text-[#64748B]">{d.before.status} · {d.before.venue || '—'} · {d.before.slot}</td>
                          <td className="py-2 pr-3 text-[#172033] font-medium">{d.after.status} · {d.after.venue || '—'} · {d.after.slot}</td>
                          <td className="py-2 text-[#475569]">{d.reason}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}
        </Card>
      )}
    </div>
  )
}

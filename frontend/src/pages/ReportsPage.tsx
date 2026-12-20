import React, { useEffect, useState } from 'react'
import { Download, FileSpreadsheet, FileText, Award, CheckCircle2, History, ShieldCheck } from 'lucide-react'
import { api, API_BASE_URL } from '@/services/api'
import { useAuth } from '@/context/AuthContext'
import { AlertBanner, Badge, Button, Card, KpiCard, LoadingState } from '@/components/ui/common'
import { formatINR, statusBadgeClasses } from '@/utils/format'

export const ReportsPage: React.FC = () => {
  const { dataVersion, user, notify } = useAuth()
  const [report, setReport] = useState<any | null>(null)
  const [auditLogs, setAuditLogs] = useState<any[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    setLoading(true)
    Promise.all([
      api.getReport(),
      user ? api.getAuditLogs(60).catch(() => []) : Promise.resolve([]),
    ])
      .then(([rep, logs]) => {
        setReport(rep)
        setAuditLogs(logs)
      })
      .catch((e) => notify(e.message, 'error'))
      .finally(() => setLoading(false))
  }, [dataVersion, user])

  if (loading && !report) return <LoadingState label="Generating analytics & verified score report..." />
  if (!report) return null

  const sc = report.score

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-[#172033] tracking-tight">Reports, Scoring & Audit Log</h2>
          <p className="text-sm text-[#64748B]">
            Transparent hackathon evaluation rubric (100 pts) verified directly against live database records.
          </p>
        </div>
        <div className="flex flex-wrap gap-2 no-print">
          <a href={`${API_BASE_URL}/api/reports/export/csv`} download="festrescue-report.csv">
            <Button variant="outline" size="sm">
              <FileSpreadsheet className="h-3.5 w-3.5 text-[#16A34A]" /> Export CSV
            </Button>
          </a>
          <a href={`${API_BASE_URL}/api/reports/export/pdf`} download="festrescue-report.pdf">
            <Button variant="primary" size="sm">
              <FileText className="h-3.5 w-3.5" /> Export PDF
            </Button>
          </a>
        </div>
      </div>

      {/* Summary KPIs */}
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
        <KpiCard title="Evaluation Score" value={`${sc.total_score.toFixed(1)}/100`} subtitle={`Grade ${sc.grade}`} icon={<Award className="h-4 w-4" />} accent="blue" />
        <KpiCard title="Saved Events" value={report.saved_events} subtitle={`${report.completed_events} confirmed completed`} icon={<CheckCircle2 className="h-4 w-4" />} accent="green" />
        <KpiCard title="Cancelled Events" value={report.cancelled_events} subtitle={`${report.hard_violations} hard violations`} icon={<ShieldCheck className="h-4 w-4" />} accent={report.cancelled_events > 0 ? 'orange' : 'green'} />
        <KpiCard title="Total Spending" value={formatINR(report.total_spending)} subtitle={`Remaining: ${formatINR(report.remaining_funds)}`} icon={<Download className="h-4 w-4" />} accent="slate" />
        <KpiCard title="Unassigned Vols" value={report.unassigned_volunteers} subtitle={`Of ${report.total_volunteers} total`} icon={<History className="h-4 w-4" />} accent="green" />
      </div>

      {/* Detailed 100-Point Scoring Breakdown */}
      <Card className="p-5 space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="text-sm font-semibold text-[#172033]">Official 100-Point Score Breakdown</h3>
            <p className="text-xs text-[#64748B]">Points are never inflated. Infeasible assignments receive automatic penalties.</p>
          </div>
          <Badge className={sc.is_feasible ? 'bg-[#F0FDF4] text-[#15803D] border-[#BBF7D0]' : 'bg-[#FEF2F2] text-[#B91C1C] border-[#FECACA]'}>
            {sc.is_feasible ? 'Schedule Verified Feasible' : `${sc.hard_violations} Violation(s)`}
          </Badge>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
          {sc.breakdown.map((b: any) => {
            const pct = (b.score / b.max_score) * 100
            return (
              <div key={b.key} className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3.5 space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-[#172033]">{b.label}</span>
                  <span className="text-sm font-bold text-[#2563EB] tabular-nums">
                    {b.score.toFixed(1)} / {b.max_score}
                  </span>
                </div>
                <div className="h-2 rounded-full bg-[#E2E8F0] overflow-hidden">
                  <div
                    className={`h-full rounded-full ${pct >= 85 ? 'bg-[#16A34A]' : pct >= 60 ? 'bg-[#2563EB]' : 'bg-[#F59E0B]'}`}
                    style={{ width: `${Math.min(100, pct)}%` }}
                  />
                </div>
                <ul className="text-[11px] text-[#475569] space-y-1">
                  {b.reasons.map((rs: string, i: number) => (
                    <li key={i}>• {rs}</li>
                  ))}
                </ul>
              </div>
            )
          })}
        </div>
      </Card>

      {/* Revisions Timeline */}
      <Card className="p-5 space-y-3">
        <h3 className="text-sm font-semibold text-[#172033]">Revision History Timeline</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="text-[#64748B] border-b border-[#E2E8F0]">
              <tr>
                <th className="py-2 pr-3 font-semibold">Revision</th>
                <th className="py-2 pr-3 font-semibold">Trigger</th>
                <th className="py-2 pr-3 font-semibold text-center">Comp / Sched / Mov / Canc</th>
                <th className="py-2 pr-3 font-semibold text-right">Spending / Budget</th>
                <th className="py-2 pr-3 font-semibold text-right">Remaining</th>
                <th className="py-2 font-semibold text-right">Score</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#F1F5F9]">
              {report.revisions_timeline.map((r: any) => (
                <tr key={r.revision_code}>
                  <td className="py-2.5 pr-3 font-mono font-semibold text-[#2563EB] whitespace-nowrap">{r.revision_code}</td>
                  <td className="py-2.5 pr-3 text-[#172033] max-w-md">{r.trigger_description}</td>
                  <td className="py-2.5 pr-3 text-center tabular-nums whitespace-nowrap">
                    <span className="text-[#16A34A] font-semibold">{r.events_completed}</span> /{' '}
                    <span className="text-[#2563EB] font-semibold">{r.events_scheduled}</span> /{' '}
                    <span className="text-[#F59E0B] font-semibold">{r.events_moved}</span> /{' '}
                    <span className="text-[#DC2626] font-semibold">{r.events_cancelled}</span>
                  </td>
                  <td className="py-2.5 pr-3 text-right tabular-nums whitespace-nowrap">
                    {formatINR(r.total_spending)} / {formatINR(r.available_budget)}
                  </td>
                  <td className="py-2.5 pr-3 text-right tabular-nums font-medium text-[#16A34A] whitespace-nowrap">
                    {formatINR(r.remaining_funds)}
                  </td>
                  <td className="py-2.5 text-right tabular-nums font-bold text-[#172033]">{r.score_total.toFixed(1)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      {/* Full Schedule Export Preview Table */}
      <Card className="overflow-hidden">
        <div className="px-5 py-3.5 border-b border-[#E2E8F0]">
          <h3 className="text-sm font-semibold text-[#172033]">Final Schedule Report Table</h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#F8FAFC] text-[#64748B] border-b border-[#E2E8F0]">
              <tr>
                <th className="py-2.5 px-4 font-semibold">Event ID</th>
                <th className="py-2.5 px-3 font-semibold">Event Name</th>
                <th className="py-2.5 px-3 font-semibold">Time Slot</th>
                <th className="py-2.5 px-3 font-semibold">Venue</th>
                <th className="py-2.5 px-3 font-semibold">Vols</th>
                <th className="py-2.5 px-3 font-semibold text-right">Cost</th>
                <th className="py-2.5 px-3 font-semibold">Status</th>
                <th className="py-2.5 px-4 font-semibold">Reason for Changes</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#F1F5F9]">
              {report.schedule_rows.map((row: any) => (
                <tr key={row.event_code} className="hover:bg-[#F8FAFC]">
                  <td className="py-2.5 px-4 font-mono text-[#64748B] whitespace-nowrap">{row.event_code}</td>
                  <td className="py-2.5 px-3 font-medium text-[#172033]">{row.event_name}</td>
                  <td className="py-2.5 px-3 text-[#475569] whitespace-nowrap">{row.time_slot}</td>
                  <td className="py-2.5 px-3 text-[#475569] whitespace-nowrap">{row.venue}</td>
                  <td className="py-2.5 px-3 text-[#475569]">{row.volunteer_count}</td>
                  <td className="py-2.5 px-3 text-right tabular-nums">{formatINR(row.event_cost)}</td>
                  <td className="py-2.5 px-3"><Badge className={statusBadgeClasses(row.status)}>{row.status}</Badge></td>
                  <td className="py-2.5 px-4 text-[#64748B] max-w-xs">{row.reason}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      {/* Security & Audit Log */}
      <Card className="p-5 space-y-3">
        <h3 className="text-sm font-semibold text-[#172033]">Security & Change Audit Log</h3>
        {!user ? (
          <AlertBanner type="info" message="Sign in to view the protected chronological audit log." />
        ) : (
          <div className="space-y-2 max-h-72 overflow-y-auto">
            {auditLogs.map((l) => (
              <div key={l.id} className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-3.5 py-2 text-xs flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                <div>
                  <span className="font-mono text-[#2563EB] font-medium mr-2">{l.action}</span>
                  <span className="text-[#172033]">{l.description}</span>
                </div>
                <span className="text-[11px] text-[#64748B] shrink-0">{l.actor_email}</span>
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  )
}


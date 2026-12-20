import React, { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  Users,
  CalendarCheck,
  Building2,
  UserCheck,
  CheckCircle2,
  Clock,
  ArrowLeftRight,
  XCircle,
  Wallet,
  TrendingUp,
  UserMinus,
  ShieldAlert,
  Activity,
  Award,
  ArrowRight,
  RefreshCw,
} from 'lucide-react'
import {
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
  Tooltip,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
} from 'recharts'
import { api } from '@/services/api'
import { useAuth } from '@/context/AuthContext'
import type { DashboardData } from '@/types'
import { Badge, Button, Card, KpiCard, LoadingState, AlertBanner } from '@/components/ui/common'
import { formatINR, priorityBadgeClasses, statusBadgeClasses } from '@/utils/format'

export const OverviewPage: React.FC = () => {
  const { dataVersion, bumpDataVersion, canEdit, notify } = useAuth()
  const navigate = useNavigate()
  const [data, setData] = useState<DashboardData | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [optimizing, setOptimizing] = useState(false)

  const load = () => {
    setLoading(true)
    setError(null)
    api
      .getDashboard()
      .then(setData)
      .catch((e) => setError(e.message || 'Failed to load dashboard data.'))
      .finally(() => setLoading(false))
  }

  useEffect(load, [dataVersion])

  const handleOptimize = async () => {
    setOptimizing(true)
    try {
      await api.optimizeSchedule()
      notify('OR-Tools CP-SAT schedule re-optimized cleanly.', 'success')
      bumpDataVersion()
    } catch (e: any) {
      notify(e.message || 'Sign in as Organizer or Admin to optimize.', 'error')
    } finally {
      setOptimizing(false)
    }
  }

  if (loading && !data) return <LoadingState label="Loading live festival command center..." />
  if (error || !data) {
    return (
      <div className="space-y-4">
        <AlertBanner type="error" title="Backend Connection Error" message={error || 'No data returned.'} />
        <Button onClick={load} variant="outline">
          <RefreshCw className="h-4 w-4" /> Retry
        </Button>
      </div>
    )
  }

  const m = data.metrics

  return (
    <div className="space-y-6">
      {/* Header & Health Indicator */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-[#172033] tracking-tight">Festival Command Overview</h2>
          <p className="text-sm text-[#64748B] mt-0.5">
            Live database metrics verified by Google OR-Tools CP-SAT · Revision{' '}
            <span className="font-mono font-medium text-[#172033]">{data.festival.current_revision_code || '—'}</span>
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-white border border-[#E2E8F0] text-xs">
            <Activity
              className={`h-3.5 w-3.5 ${
                data.health.color === 'green'
                  ? 'text-[#16A34A]'
                  : data.health.color === 'orange'
                  ? 'text-[#F59E0B]'
                  : 'text-[#DC2626]'
              }`}
            />
            <span className="text-[#64748B]">Health:</span>
            <Badge className={statusBadgeClasses(data.health.status)}>{data.health.status}</Badge>
          </div>
          <Button variant="outline" size="sm" onClick={() => navigate('/crisis')}>
            <ShieldAlert className="h-3.5 w-3.5 text-[#DC2626]" /> Crisis Control Center
          </Button>
          {canEdit && (
            <Button variant="primary" size="sm" onClick={handleOptimize} loading={optimizing}>
              <RefreshCw className="h-3.5 w-3.5" /> Re-Optimize
            </Button>
          )}
        </div>
      </div>

      {/* Primary KPI Strip */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard
          title="Total Attendees"
          value={m.total_attendees.toLocaleString('en-IN')}
          subtitle={`Across ${m.total_events} scheduled festival events`}
          icon={<Users className="h-4 w-4" />}
          accent="blue"
        />
        <KpiCard
          title="Remaining Budget"
          value={formatINR(m.remaining_budget)}
          subtitle={`Of ${formatINR(m.revised_budget)} available (${m.budget_utilization_pct}% used)`}
          icon={<Wallet className="h-4 w-4" />}
          accent={m.remaining_budget < 0 ? 'red' : m.budget_utilization_pct > 95 ? 'orange' : 'green'}
        />
        <KpiCard
          title="Evaluation Score"
          value={`${data.score.total_score.toFixed(1)}/100`}
          subtitle={`Grade ${data.score.grade} · ${m.hard_violations} hard violations`}
          icon={<Award className="h-4 w-4" />}
          accent="blue"
        />
        <KpiCard
          title="Total Spending"
          value={formatINR(m.total_spending)}
          subtitle={
            m.revised_budget < m.initial_budget
              ? `Budget cut ${formatINR(m.initial_budget - m.revised_budget)}`
              : `Initial pool ${formatINR(m.initial_budget)}`
          }
          icon={<TrendingUp className="h-4 w-4" />}
          accent="slate"
        />
      </div>

      {/* Secondary Status Counters */}
      <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-3">
        {[
          { label: 'Total Events', val: m.total_events, icon: CalendarCheck, color: 'text-[#2563EB]' },
          { label: 'Venues Open', val: `${m.open_venues}/${m.total_venues}`, icon: Building2, color: 'text-[#172033]' },
          { label: 'Volunteers', val: m.total_volunteers, icon: UserCheck, color: 'text-[#172033]' },
          { label: 'Completed', val: m.completed_events, icon: CheckCircle2, color: 'text-[#16A34A]' },
          { label: 'Upcoming', val: m.upcoming_events, icon: Clock, color: 'text-[#2563EB]' },
          { label: 'Moved', val: m.moved_events, icon: ArrowLeftRight, color: 'text-[#F59E0B]' },
          { label: 'Cancelled', val: m.cancelled_events, icon: XCircle, color: 'text-[#DC2626]' },
        ].map((item) => {
          const Icon = item.icon
          return (
            <Card key={item.label} className="px-3.5 py-3 flex items-center gap-2.5">
              <Icon className={`h-4 w-4 shrink-0 ${item.color}`} />
              <div className="min-w-0">
                <div className="text-[11px] text-[#64748B] truncate">{item.label}</div>
                <div className="text-base font-bold text-[#172033] tabular-nums">{item.val}</div>
              </div>
            </Card>
          )
        })}
      </div>

      {/* Completion Progress Banner + Reserve Volunteers */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <Card className="p-4 lg:col-span-2 flex flex-col justify-between gap-3">
          <div className="flex items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold text-[#172033]">Festival Completion & Feasibility</h3>
              <p className="text-xs text-[#64748B]">{data.health.message}</p>
            </div>
            <div className="text-right shrink-0">
              <div className="text-lg font-bold text-[#172033] tabular-nums">{m.feasibility_pct}%</div>
              <div className="text-[11px] text-[#64748B]">Feasibly scheduled</div>
            </div>
          </div>
          <div className="space-y-2">
            <div>
              <div className="flex justify-between text-[11px] text-[#64748B] mb-1">
                <span>Confirmed Completed ({m.completed_events}/{m.total_events})</span>
                <span className="font-medium text-[#16A34A]">{m.completion_pct}%</span>
              </div>
              <div className="h-2 rounded-full bg-[#F1F5F9] overflow-hidden">
                <div
                  className="h-full rounded-full bg-[#16A34A] transition-all duration-300"
                  style={{ width: `${Math.min(100, m.completion_pct)}%` }}
                />
              </div>
            </div>
            <div>
              <div className="flex justify-between text-[11px] text-[#64748B] mb-1">
                <span>Feasible Active Schedule ({m.completed_events + m.upcoming_events}/{m.total_events})</span>
                <span className="font-medium text-[#2563EB]">{m.feasibility_pct}%</span>
              </div>
              <div className="h-2 rounded-full bg-[#F1F5F9] overflow-hidden">
                <div
                  className="h-full rounded-full bg-[#2563EB] transition-all duration-300"
                  style={{ width: `${Math.min(100, m.feasibility_pct)}%` }}
                />
              </div>
            </div>
          </div>
        </Card>

        <Card className="p-4 flex flex-col justify-between gap-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-[#172033]">Reserve Staffing</h3>
            <UserMinus className="h-4 w-4 text-[#16A34A]" />
          </div>
          <div className="grid grid-cols-3 gap-2 text-center">
            <div className="rounded-lg bg-[#EFF6FF] p-2.5">
              <div className="text-lg font-bold text-[#2563EB] tabular-nums">{m.assigned_volunteers}</div>
              <div className="text-[11px] text-[#64748B]">Assigned</div>
            </div>
            <div className="rounded-lg bg-[#F0FDF4] p-2.5">
              <div className="text-lg font-bold text-[#16A34A] tabular-nums">{m.unassigned_volunteers}</div>
              <div className="text-[11px] text-[#64748B]">Unassigned</div>
            </div>
            <div className="rounded-lg bg-[#FEF2F2] p-2.5">
              <div className="text-lg font-bold text-[#DC2626] tabular-nums">{m.unavailable_volunteers}</div>
              <div className="text-[11px] text-[#64748B]">Unavailable</div>
            </div>
          </div>
          <Button variant="outline" size="sm" onClick={() => navigate('/volunteers')} className="w-full">
            View Volunteer Allocation <ArrowRight className="h-3.5 w-3.5" />
          </Button>
        </Card>
      </div>

      {/* Charts Row 1 */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <Card className="p-4">
          <h3 className="text-sm font-semibold text-[#172033] mb-1">Budget Utilization</h3>
          <p className="text-xs text-[#64748B] mb-3">Initial pool: {formatINR(m.initial_budget)}</p>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={data.charts.budget_utilization.filter((x) => x.value > 0)}
                  dataKey="value"
                  nameKey="name"
                  innerRadius={52}
                  outerRadius={80}
                  paddingAngle={2}
                >
                  {data.charts.budget_utilization
                    .filter((x) => x.value > 0)
                    .map((entry, idx) => (
                      <Cell key={idx} fill={entry.fill} />
                    ))}
                </Pie>
                <Tooltip formatter={(val: any) => formatINR(Number(val))} />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <div className="flex flex-wrap justify-center gap-3 mt-1">
            {data.charts.budget_utilization
              .filter((x) => x.value > 0)
              .map((entry) => (
                <div key={entry.name} className="flex items-center gap-1.5 text-xs text-[#475569]">
                  <span className="h-2.5 w-2.5 rounded-full" style={{ background: entry.fill }} />
                  {entry.name}: {formatINR(entry.value)}
                </div>
              ))}
          </div>
        </Card>

        <Card className="p-4">
          <h3 className="text-sm font-semibold text-[#172033] mb-1">Event Status Distribution</h3>
          <p className="text-xs text-[#64748B] mb-3">All {m.total_events} festival events</p>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={data.charts.event_status.filter((x) => x.value > 0)}
                  dataKey="value"
                  nameKey="name"
                  innerRadius={52}
                  outerRadius={80}
                  paddingAngle={2}
                >
                  {data.charts.event_status
                    .filter((x) => x.value > 0)
                    .map((entry, idx) => (
                      <Cell key={idx} fill={entry.fill} />
                    ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <div className="flex flex-wrap justify-center gap-3 mt-1">
            {data.charts.event_status
              .filter((x) => x.value > 0)
              .map((entry) => (
                <div key={entry.name} className="flex items-center gap-1.5 text-xs text-[#475569]">
                  <span className="h-2.5 w-2.5 rounded-full" style={{ background: entry.fill }} />
                  {entry.name} ({entry.value})
                </div>
              ))}
          </div>
        </Card>

        <Card className="p-4">
          <h3 className="text-sm font-semibold text-[#172033] mb-1">Volunteer Allocation</h3>
          <p className="text-xs text-[#64748B] mb-3">Distribution across {m.total_volunteers} volunteers</p>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.charts.volunteer_allocation} margin={{ top: 10, right: 12, left: -12, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="name" tick={{ fontSize: 11, fill: '#64748B' }} />
                <YAxis tick={{ fontSize: 11, fill: '#64748B' }} />
                <Tooltip />
                <Bar dataKey="value" radius={[6, 6, 0, 0]}>
                  {data.charts.volunteer_allocation.map((entry, idx) => (
                    <Cell key={idx} fill={entry.fill} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      {/* Charts Row 2: Venue Utilization */}
      <Card className="p-4">
        <div className="flex items-center justify-between mb-3">
          <div>
            <h3 className="text-sm font-semibold text-[#172033]">Venue Utilization (% of 2-Day Window)</h3>
            <p className="text-xs text-[#64748B]">Hours booked across all 10 campus venues</p>
          </div>
          <Button variant="ghost" size="sm" onClick={() => navigate('/venues')}>
            Manage Venues <ArrowRight className="h-3.5 w-3.5" />
          </Button>
        </div>
        <div className="h-64">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data.charts.venue_utilization} margin={{ top: 5, right: 16, left: -10, bottom: 20 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
              <XAxis
                dataKey="venue_code"
                tick={{ fontSize: 11, fill: '#64748B' }}
              />
              <YAxis tick={{ fontSize: 11, fill: '#64748B' }} unit="%" />
              <Tooltip
                formatter={(val: any, _name: any, props: any) => [
                  `${val}% (${props.payload.events_count} events · ${props.payload.booked_hours}h)`,
                  props.payload.name,
                ]}
              />
              <Bar dataKey="utilization_pct" radius={[6, 6, 0, 0]}>
                {data.charts.venue_utilization.map((v, idx) => (
                  <Cell
                    key={idx}
                    fill={v.status === 'Closed' ? '#DC2626' : v.utilization_pct > 25 ? '#2563EB' : '#93C5FD'}
                  />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Card>

      {/* Upcoming Events & Score Breakdown */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <Card className="p-4 lg:col-span-2">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-sm font-semibold text-[#172033]">Upcoming & Active Events</h3>
            <Button variant="ghost" size="sm" onClick={() => navigate('/schedule')}>
              Full Timetable <ArrowRight className="h-3.5 w-3.5" />
            </Button>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="text-[#64748B] border-b border-[#E2E8F0]">
                <tr>
                  <th className="py-2 pr-3 font-medium">Event</th>
                  <th className="py-2 pr-3 font-medium">Priority</th>
                  <th className="py-2 pr-3 font-medium">Time Slot</th>
                  <th className="py-2 pr-3 font-medium">Venue</th>
                  <th className="py-2 font-medium text-right">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F1F5F9]">
                {data.upcoming_events.map((ev) => (
                  <tr key={ev.event_code} className="hover:bg-[#F8FAFC]">
                    <td className="py-2.5 pr-3">
                      <span className="font-mono text-[#64748B] mr-1.5">{ev.event_code}</span>
                      <span className="font-medium text-[#172033]">{ev.name}</span>
                    </td>
                    <td className="py-2.5 pr-3">
                      <Badge className={priorityBadgeClasses(ev.priority)}>{ev.priority}</Badge>
                    </td>
                    <td className="py-2.5 pr-3 text-[#475569] whitespace-nowrap">{ev.slot}</td>
                    <td className="py-2.5 pr-3 text-[#475569]">{ev.venue}</td>
                    <td className="py-2.5 text-right">
                      <Badge className={statusBadgeClasses(ev.status)}>{ev.status}</Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

        <Card className="p-4">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-sm font-semibold text-[#172033]">Scoring Rubric</h3>
            <Badge className="bg-[#EFF6FF] text-[#2563EB] border-[#BFDBFE]">
              {data.score.total_score.toFixed(1)} / 100
            </Badge>
          </div>
          <div className="space-y-3">
            {data.score.breakdown.map((b) => {
              const pct = (b.score / b.max_score) * 100
              return (
                <div key={b.key}>
                  <div className="flex justify-between text-xs mb-1">
                    <span className="font-medium text-[#172033] truncate pr-2">{b.label}</span>
                    <span className="tabular-nums text-[#475569] font-semibold">
                      {b.score.toFixed(1)}/{b.max_score}
                    </span>
                  </div>
                  <div className="h-1.5 rounded-full bg-[#F1F5F9] overflow-hidden">
                    <div
                      className={`h-full rounded-full ${
                        pct >= 85 ? 'bg-[#16A34A]' : pct >= 60 ? 'bg-[#2563EB]' : 'bg-[#F59E0B]'
                      }`}
                      style={{ width: `${Math.min(100, pct)}%` }}
                    />
                  </div>
                </div>
              )
            })}
          </div>
          <Button variant="outline" size="sm" onClick={() => navigate('/reports')} className="w-full mt-4">
            Open Full Score Audit
          </Button>
        </Card>
      </div>
    </div>
  )
}


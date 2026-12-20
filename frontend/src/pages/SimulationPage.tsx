import React, { useState } from 'react'
import { FlaskConical, Play, CheckCircle2, Trash2, GitCompare } from 'lucide-react'
import { api } from '@/services/api'
import { useAuth } from '@/context/AuthContext'
import { AlertBanner, Badge, Button, Card, ConfirmModal, InputField, SelectField } from '@/components/ui/common'
import { formatINR, statusBadgeClasses } from '@/utils/format'

const PRESETS = [
  { label: '3 Venues Close', type: 'venue_closure', params: { count: 3 } },
  { label: '15 Volunteers Unavailable', type: 'volunteer_shortage', params: { count: 15 } },
  { label: 'Budget Cut by 30%', type: 'budget_reduction', params: { percentage: 30 } },
  { label: '2 Speakers Cancel', type: 'speaker_cancellation', params: { count: 2 } },
  { label: 'Sponsor Withdraws ₹1.5L', type: 'sponsor_withdrawal', params: { amount: 150000 } },
]

export const SimulationPage: React.FC = () => {
  const { bumpDataVersion, canEdit, notify } = useAuth()
  const [scenarioType, setScenarioType] = useState('budget_reduction')
  const [paramValue, setParamValue] = useState(30)
  const [result, setResult] = useState<any | null>(null)
  const [running, setRunning] = useState(false)
  const [applying, setApplying] = useState(false)
  const [confirmOpen, setConfirmOpen] = useState(false)
  const [showCompare, setShowCompare] = useState(true)

  const buildParams = (type = scenarioType, val = paramValue) => {
    if (type === 'budget_reduction') return { percentage: Number(val) }
    if (type === 'sponsor_withdrawal') return { amount: Number(val) }
    return { count: Number(val) }
  }

  const runScenario = async (type = scenarioType, params = buildParams()) => {
    setRunning(true)
    try {
      const res = await api.runSimulation(type, params)
      setResult(res)
      notify('Simulation complete — live schedule was NOT modified.', 'success')
    } catch (e: any) {
      notify(e.message || 'Simulation failed.', 'error')
    } finally {
      setRunning(false)
    }
  }

  const handleApply = async () => {
    if (!result) return
    setApplying(true)
    try {
      await api.applySimulation(result.scenario_type, result.params, true)
      notify('Simulation applied to live schedule and logged as a new revision.', 'success')
      setConfirmOpen(false)
      setResult(null)
      bumpDataVersion()
    } catch (e: any) {
      notify(e.message || 'Sign in as Lead Organizer or Admin to apply.', 'error')
    } finally {
      setApplying(false)
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-bold text-[#172033] tracking-tight flex items-center gap-2">
          <FlaskConical className="h-5 w-5 text-[#2563EB]" /> What-If Simulation Lab
        </h2>
        <p className="text-sm text-[#64748B]">
          Test disruptions safely in a read-only sandbox before committing changes to the live festival schedule.
        </p>
      </div>

      {/* Presets */}
      <Card className="p-4 space-y-3">
        <div className="text-xs font-semibold text-[#172033]">Quick Preset Scenarios</div>
        <div className="flex flex-wrap gap-2">
          {PRESETS.map((p) => (
            <Button
              key={p.label}
              variant="outline"
              size="sm"
              loading={running && scenarioType === p.type}
              onClick={() => {
                setScenarioType(p.type)
                const v = (p.params as any).percentage ?? (p.params as any).amount ?? (p.params as any).count
                setParamValue(v)
                runScenario(p.type, p.params)
              }}
            >
              {p.label}
            </Button>
          ))}
        </div>
      </Card>

      {/* Custom Simulation Controls */}
      <Card className="p-5 space-y-4">
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 items-end">
          <SelectField label="Scenario Type" value={scenarioType} onChange={(e) => setScenarioType(e.target.value)}>
            <option value="budget_reduction">Budget Reduction (%)</option>
            <option value="venue_closure">Venues Close (count)</option>
            <option value="volunteer_shortage">Volunteer Shortage (count)</option>
            <option value="speaker_cancellation">Speaker Cancellation (count)</option>
            <option value="sponsor_withdrawal">Sponsor Withdrawal (INR)</option>
          </SelectField>
          <InputField
            label={
              scenarioType === 'budget_reduction'
                ? 'Reduction Percentage (%)'
                : scenarioType === 'sponsor_withdrawal'
                ? 'Withdrawal Amount (INR)'
                : 'Affected Count'
            }
            type="number"
            min={1}
            value={paramValue}
            onChange={(e) => setParamValue(Number(e.target.value))}
          />
          <Button variant="primary" onClick={() => runScenario()} loading={running}>
            <Play className="h-3.5 w-3.5" /> Run Simulation
          </Button>
        </div>
      </Card>

      {result && (
        <div className="space-y-4">
          <AlertBanner
            type={result.impact.is_feasible ? 'info' : 'warning'}
            title={`Sandbox Simulation Ready (${result.solver_status} in ${result.solver_time_ms}ms)`}
            message={result.notes.join(' ')}
          />

          <div className="flex flex-wrap gap-2">
            <Button variant="secondary" size="sm" onClick={() => setShowCompare((c) => !c)}>
              <GitCompare className="h-3.5 w-3.5" /> {showCompare ? 'Hide' : 'Compare'} Results
            </Button>
            <Button variant="success" size="sm" disabled={!canEdit} onClick={() => setConfirmOpen(true)}>
              <CheckCircle2 className="h-3.5 w-3.5" /> Apply Scenario
            </Button>
            <Button variant="outline" size="sm" onClick={() => setResult(null)}>
              <Trash2 className="h-3.5 w-3.5" /> Discard Scenario
            </Button>
          </div>

          {showCompare && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <Card className="p-4 space-y-2">
                <h3 className="text-sm font-semibold text-[#172033]">Original Live Schedule</h3>
                <div className="grid grid-cols-2 gap-2 text-xs">
                  <div className="p-2.5 rounded bg-[#F8FAFC]">Budget: <strong>{formatINR(result.original.budget)}</strong></div>
                  <div className="p-2.5 rounded bg-[#F8FAFC]">Spending: <strong>{formatINR(result.original.spending)}</strong></div>
                  <div className="p-2.5 rounded bg-[#F8FAFC]">Active Events: <strong>{result.original.active_events}</strong></div>
                  <div className="p-2.5 rounded bg-[#F8FAFC]">Cancelled: <strong>{result.original.cancelled_events}</strong></div>
                </div>
              </Card>
              <Card className="p-4 space-y-2 border-[#BFDBFE]">
                <h3 className="text-sm font-semibold text-[#2563EB]">Simulated Outcome</h3>
                <div className="grid grid-cols-2 gap-2 text-xs">
                  <div className="p-2.5 rounded bg-[#EFF6FF]">Budget: <strong>{formatINR(result.simulated.budget)}</strong></div>
                  <div className="p-2.5 rounded bg-[#EFF6FF]">Spending: <strong>{formatINR(result.simulated.spending)}</strong></div>
                  <div className="p-2.5 rounded bg-[#EFF6FF]">Events Saved: <strong>{result.impact.events_saved}</strong></div>
                  <div className="p-2.5 rounded bg-[#EFF6FF]">Cancelled: <strong>{result.simulated.events_cancelled}</strong></div>
                </div>
                <div className="text-xs text-[#64748B] pt-1">
                  Events affected: <strong>{result.impact.events_affected}</strong> · Unassigned volunteers:{' '}
                  <strong>{result.simulated.unassigned_volunteers}</strong> · Violations:{' '}
                  <strong>{result.simulated.hard_violations}</strong>
                </div>
              </Card>
            </div>
          )}

          <Card className="overflow-hidden">
            <div className="px-4 py-3 border-b border-[#E2E8F0] flex items-center justify-between">
              <h3 className="text-sm font-semibold text-[#172033]">Simulated Event Assignments</h3>
              <span className="text-xs text-[#64748B]">Changed events highlighted</span>
            </div>
            <div className="overflow-x-auto max-h-96">
              <table className="w-full text-left text-xs">
                <thead className="bg-[#F8FAFC] text-[#64748B] border-b border-[#E2E8F0] sticky top-0">
                  <tr>
                    <th className="py-2.5 px-4 font-semibold">Event</th>
                    <th className="py-2.5 px-3 font-semibold">Venue</th>
                    <th className="py-2.5 px-3 font-semibold">Slot</th>
                    <th className="py-2.5 px-3 font-semibold text-right">Cost</th>
                    <th className="py-2.5 px-3 font-semibold">Status</th>
                    <th className="py-2.5 px-4 font-semibold">Reason</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#F1F5F9]">
                  {result.assignments.map((a: any) => (
                    <tr
                      key={a.event_code}
                      className={a.change_type === 'cancelled' ? 'bg-[#FEF2F2]/50' : a.change_type === 'moved' ? 'bg-[#FFFBEB]/50' : ''}
                    >
                      <td className="py-2.5 px-4 font-medium text-[#172033] whitespace-nowrap">
                        <span className="font-mono text-[#64748B] mr-1.5">{a.event_code}</span>
                        {a.event_name}
                      </td>
                      <td className="py-2.5 px-3 text-[#475569] whitespace-nowrap">{a.venue_name || '—'}</td>
                      <td className="py-2.5 px-3 text-[#475569] whitespace-nowrap">{a.slot}</td>
                      <td className="py-2.5 px-3 text-right tabular-nums">{formatINR(a.total_cost)}</td>
                      <td className="py-2.5 px-3">
                        <Badge className={statusBadgeClasses(a.status)}>{a.status}</Badge>
                      </td>
                      <td className="py-2.5 px-4 text-[#64748B]">{a.reason}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </div>
      )}

      <ConfirmModal
        open={confirmOpen}
        onClose={() => setConfirmOpen(false)}
        onConfirm={handleApply}
        loading={applying}
        title="Apply Simulated Scenario to Live Festival?"
        description="This will commit the disruption to the live database, create a new immutable Schedule Revision, and update the dashboard for all organizers."
        confirmLabel="Confirm & Apply to Live Schedule"
      />
    </div>
  )
}


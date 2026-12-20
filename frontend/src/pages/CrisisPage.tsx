import React, { useEffect, useState } from 'react'
import {
  ShieldAlert,
  Play,
  Sparkles,
  CheckCircle2,
  XCircle,
  ArrowRight,
  RotateCcw,
  UserX,
  Building2,
  TrendingDown,
  AlertTriangle,
} from 'lucide-react'
import { api } from '@/services/api'
import { useAuth } from '@/context/AuthContext'
import type { DisruptionItem, SpeakerItem, VenueItem, RevisionItem } from '@/types'
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  ConfirmModal,
  InputField,
  LoadingState,
  SelectField,
  TextareaField,
} from '@/components/ui/common'
import { formatINR, statusBadgeClasses } from '@/utils/format'

export const CrisisPage: React.FC = () => {
  const { dataVersion, bumpDataVersion, canEdit, isAdmin, notify } = useAuth()
  const [disruptions, setDisruptions] = useState<DisruptionItem[]>([])
  const [venues, setVenues] = useState<VenueItem[]>([])
  const [speakers, setSpeakers] = useState<SpeakerItem[]>([])
  const [latestRev, setLatestRev] = useState<RevisionItem | null>(null)
  const [exactResult, setExactResult] = useState<any | null>(null)
  const [loading, setLoading] = useState(true)
  const [busyAction, setBusyAction] = useState<string | null>(null)
  const [resetConfirm, setResetConfirm] = useState(false)

  // Custom disruption form
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [dtype, setDtype] = useState('venue_closure')
  const [severity, setSeverity] = useState('High')
  const [selectedVenueCode, setSelectedVenueCode] = useState('VEN-06')
  const [selectedSpeakerCode, setSelectedSpeakerCode] = useState('SPK-10')
  const [financialAmount, setFinancialAmount] = useState(50000)
  const [volunteerCount, setVolunteerCount] = useState(8)
  const [failedEquip, setFailedEquip] = useState('projector')
  const [aiClassifying, setAiClassifying] = useState(false)
  const [aiClassResult, setAiClassResult] = useState<any | null>(null)

  const load = async () => {
    setLoading(true)
    try {
      const [ds, vs, sps, sch] = await Promise.all([
        api.getDisruptions(),
        api.getVenues(),
        api.getSpeakers(),
        api.getSchedule(),
      ])
      setDisruptions(ds)
      setVenues(vs)
      setSpeakers(sps)
      setLatestRev(sch?.id ? sch : null)
    } catch (e: any) {
      notify(e.message, 'error')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
  }, [dataVersion])

  const handleDemoStep = async (step: 1 | 2 | 3) => {
    setBusyAction(`step-${step}`)
    try {
      const res = await api.runDemoStep(step)
      notify(`Processed Update ${step} (${res.disruption_code} → ${res.revision.revision_code}).`, 'success')
      bumpDataVersion()
    } catch (e: any) {
      notify(e.message || 'Sign in as Lead Organizer or Admin to run crisis updates.', 'error')
    } finally {
      setBusyAction(null)
    }
  }

  const handleExactCase = async () => {
    setBusyAction('exact')
    try {
      const res = await api.runExactDemoCase()
      setExactResult(res)
      notify(
        `Exact Demo Case verified (${res.revision_code}): Venue A rejected, ${res.venue_b_selected ? 'Venue B selected' : 'alternate handled'}.`,
        'success'
      )
      bumpDataVersion()
    } catch (e: any) {
      notify(e.message || 'Could not run Exact Demo Case.', 'error')
    } finally {
      setBusyAction(null)
    }
  }

  const handleAIClassify = async () => {
    if (!description.trim()) {
      notify('Enter a disruption description first for AI classification.', 'info')
      return
    }
    setAiClassifying(true)
    try {
      const res = await api.classifyDisruption(description)
      setAiClassResult(res)
      setDtype(res.disruption_type)
      setSeverity(res.severity || 'High')
      if (res.estimated_financial_impact > 0) setFinancialAmount(res.estimated_financial_impact)
      notify(`Classified as ${res.disruption_type.replaceAll('_', ' ')} (${res.source === 'nvidia_nim' ? 'NVIDIA NIM' : 'Fallback'}).`, 'success')
    } catch (e: any) {
      notify(e.message, 'error')
    } finally {
      setAiClassifying(false)
    }
  }

  const handleCustomSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setBusyAction('custom')
    let affected_resources: Record<string, any> = {}
    let financial_impact = 0
    if (dtype === 'venue_closure') affected_resources = { venue_codes: [selectedVenueCode] }
    else if (dtype === 'speaker_cancellation') affected_resources = { speaker_codes: [selectedSpeakerCode] }
    else if (dtype === 'sponsor_withdrawal') {
      affected_resources = { sponsor_code: 'SPN-02', amount: Number(financialAmount) }
      financial_impact = Number(financialAmount)
    } else if (dtype === 'budget_reduction') {
      affected_resources = { amount: Number(financialAmount) }
      financial_impact = Number(financialAmount)
    } else if (dtype === 'volunteer_shortage') affected_resources = { count: Number(volunteerCount) }
    else if (dtype === 'equipment_failure') {
      affected_resources = { venue_code: selectedVenueCode, equipment: failedEquip.split(',').map((s) => s.trim().toLowerCase()).filter(Boolean) }
    } else if (dtype === 'composite') {
      affected_resources = {
        sub_disruptions: [
          { type: 'speaker_cancellation', affected_resources: { speaker_codes: [selectedSpeakerCode] } },
          { type: 'venue_closure', affected_resources: { venue_codes: [selectedVenueCode] } },
        ],
      }
    }

    try {
      const res = await api.submitDisruption({
        title,
        description,
        disruption_type: dtype,
        severity,
        affected_resources,
        financial_impact,
      })
      notify(`Disruption ${res.disruption.update_code} processed → ${res.revision.revision_code}.`, 'success')
      setTitle('')
      setDescription('')
      setAiClassResult(null)
      bumpDataVersion()
    } catch (e: any) {
      notify(e.message || 'Could not process disruption.', 'error')
    } finally {
      setBusyAction(null)
    }
  }

  const handleReset = async () => {
    setBusyAction('reset')
    try {
      await api.resetFestival()
      setExactResult(null)
      setResetConfirm(false)
      notify('Festival reset to clean ₹5,00,000 baseline (30 events, 10 venues, 50 volunteers).', 'success')
      bumpDataVersion()
    } catch (e: any) {
      notify(e.message || 'Admin role required to reset festival.', 'error')
    } finally {
      setBusyAction(null)
    }
  }

  if (loading && disruptions.length === 0 && !latestRev) {
    return <LoadingState label="Loading Crisis Control Center..." />
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-[#172033] tracking-tight flex items-center gap-2">
            <ShieldAlert className="h-5 w-5 text-[#DC2626]" /> Crisis Control Center
          </h2>
          <p className="text-sm text-[#64748B]">
            Process disruptions sequentially: completed events freeze, resources recalculate, OR-Tools re-optimizes cleanly.
          </p>
        </div>
        {isAdmin && (
          <Button variant="outline" size="sm" onClick={() => setResetConfirm(true)}>
            <RotateCcw className="h-3.5 w-3.5" /> Reset Demo Baseline
          </Button>
        )}
      </div>

      {!canEdit && (
        <AlertBanner
          type="info"
          message="Sign in as Lead Organizer or Admin (top right) to trigger live crisis recovery updates."
        />
      )}

      {/* Hackathon 3-Step Sequential Demo Scenario */}
      <Card className="p-5 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold text-[#172033]">Official 3-Step Hackathon Crisis Scenario</h3>
            <p className="text-xs text-[#64748B]">
              Execute in strict sequence (1 → 2 → 3). Completed events remain frozen immutable across every revision.
            </p>
          </div>
          <Badge className="bg-[#EFF6FF] text-[#2563EB] border-[#BFDBFE]">
            {disruptions.length} disruption(s) logged
          </Badge>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {[
            {
              step: 1 as const,
              title: 'Update 1: Speaker Cancellation',
              desc: 'Locks EVT-01 & EVT-02 as Completed, then cancels SPK-10 & SPK-05. OR-Tools auto-assigns backup speakers where available.',
              icon: UserX,
              accent: 'bg-[#FFFBEB] text-[#D97706]',
            },
            {
              step: 2 as const,
              title: 'Update 2: Two Venues Close',
              desc: 'Closes AI Computing Center (VEN-06) and Cultural Studio B (VEN-07). Relocates upcoming events respecting capacity & equipment.',
              icon: Building2,
              accent: 'bg-[#FEF2F2] text-[#DC2626]',
            },
            {
              step: 3 as const,
              title: 'Update 3: Sponsor Withdraws',
              desc: 'CloudScale India (SPN-02) withdraws ₹1,50,000. Cuts budget ₹5L → ₹3.5L and optimizes within the strict hard cap.',
              icon: TrendingDown,
              accent: 'bg-[#FEF2F2] text-[#DC2626]',
            },
          ].map((item) => {
            const Icon = item.icon
            return (
              <div key={item.step} className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4 flex flex-col gap-3">
                <div className="flex items-start gap-2.5">
                  <div className={`h-8 w-8 rounded-lg flex items-center justify-center shrink-0 ${item.accent}`}>
                    <Icon className="h-4 w-4" />
                  </div>
                  <div>
                    <div className="text-xs font-semibold text-[#172033]">{item.title}</div>
                    <p className="text-[11px] text-[#64748B] mt-1 leading-relaxed">{item.desc}</p>
                  </div>
                </div>
                <Button
                  variant="primary"
                  size="sm"
                  className="w-full mt-auto"
                  disabled={!canEdit || busyAction !== null}
                  loading={busyAction === `step-${item.step}`}
                  onClick={() => handleDemoStep(item.step)}
                >
                  <Play className="h-3 w-3" /> Run Update {item.step}
                </Button>
              </div>
            )
          })}
        </div>
      </Card>

      {/* Exact Demo Case Verification Panel */}
      <Card className="p-5 space-y-4 border-[#BFDBFE] bg-[#EFF6FF]/40">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <Badge className="bg-[#EFF6FF] text-[#2563EB] border-[#BFDBFE]">Exact Constraint Test Case</Badge>
            </div>
            <h3 className="text-sm font-semibold text-[#172033] mt-1">
              ₹5,00,000 → ₹3,50,000 Budget Cut + 200-Seat Workshop Relocation
            </h3>
            <p className="text-xs text-[#64748B] mt-0.5">
              Closes workshop EVT-08&apos;s venue and forces evaluation of <strong>Venue A (cap 120 — must reject)</strong> vs{' '}
              <strong>Venue B (cap 220 — verify availability, budget, staffing)</strong>.
            </p>
          </div>
          <Button
            variant="secondary"
            size="sm"
            disabled={!canEdit || busyAction !== null}
            loading={busyAction === 'exact'}
            onClick={handleExactCase}
          >
            Run Exact Demo Case <ArrowRight className="h-3.5 w-3.5" />
          </Button>
        </div>

        {exactResult && (
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3 pt-2">
            <div className="rounded-lg bg-white border border-[#FECACA] p-3 text-xs space-y-1">
              <div className="flex items-center justify-between font-semibold text-[#DC2626]">
                <span>Venue A (Cap {exactResult.evaluations.venue_a.capacity})</span>
                <XCircle className="h-4 w-4" />
              </div>
              <div className="text-[#475569]">{exactResult.evaluations.venue_a.rejected_reason}</div>
            </div>
            <div className={`rounded-lg bg-white border p-3 text-xs space-y-1 ${exactResult.venue_b_selected ? 'border-[#BBF7D0]' : 'border-[#E2E8F0]'}`}>
              <div className={`flex items-center justify-between font-semibold ${exactResult.venue_b_selected ? 'text-[#16A34A]' : 'text-[#172033]'}`}>
                <span>Venue B (Cap {exactResult.evaluations.venue_b.capacity})</span>
                <CheckCircle2 className="h-4 w-4" />
              </div>
              <div className="text-[#475569]">
                {exactResult.venue_b_selected
                  ? `Selected! Moved ${exactResult.workshop.event_code} to ${exactResult.workshop.new_venue}.`
                  : `Outcome: ${exactResult.workshop.new_venue || exactResult.workshop.new_status}`}
              </div>
            </div>
            <div className="rounded-lg bg-white border border-[#E2E8F0] p-3 text-xs space-y-1">
              <div className="font-semibold text-[#172033]">Verification Outcome</div>
              <div className="text-[#475569]">
                Spend: <strong>{formatINR(exactResult.total_spending)}</strong> / {formatINR(exactResult.revised_budget)}
              </div>
              <div className="text-[#475569]">
                Violations: <strong>{exactResult.hard_violations}</strong> · Score: <strong>{exactResult.score_total.toFixed(1)}/100</strong>
              </div>
            </div>
          </div>
        )}
      </Card>

      {/* Custom Disruption + AI Explanation */}
      <div className="grid grid-cols-1 lg:grid-cols-5 gap-4">
        <Card className="p-5 lg:col-span-3 space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-[#172033]">Report Custom Disruption</h3>
            <Button type="button" variant="outline" size="sm" onClick={handleAIClassify} loading={aiClassifying}>
              <Sparkles className="h-3.5 w-3.5 text-[#2563EB]" /> AI Auto-Classify
            </Button>
          </div>

          {aiClassResult && (
            <AlertBanner
              type="info"
              title={`Classified (${aiClassResult.source === 'nvidia_nim' ? 'NVIDIA NIM' : 'Deterministic Fallback'})`}
              message={`${aiClassResult.summary} (type: ${aiClassResult.disruption_type}, severity: ${aiClassResult.severity})`}
            />
          )}

          <form onSubmit={handleCustomSubmit} className="space-y-3">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <InputField label="Update Title" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="e.g. Projector failure in Auditorium" required />
              <div className="grid grid-cols-2 gap-2">
                <SelectField label="Disruption Type" value={dtype} onChange={(e) => setDtype(e.target.value)}>
                  <option value="speaker_cancellation">Speaker Cancellation</option>
                  <option value="venue_closure">Venue Closure</option>
                  <option value="sponsor_withdrawal">Sponsor Withdrawal</option>
                  <option value="budget_reduction">Budget Reduction</option>
                  <option value="volunteer_shortage">Volunteer Shortage</option>
                  <option value="equipment_failure">Equipment Failure</option>
                  <option value="composite">Composite Multi-Crisis</option>
                </SelectField>
                <SelectField label="Severity" value={severity} onChange={(e) => setSeverity(e.target.value)}>
                  {['Low', 'Medium', 'High', 'Critical'].map((s) => (
                    <option key={s} value={s}>{s}</option>
                  ))}
                </SelectField>
              </div>
            </div>

            <TextareaField
              label="Description"
              rows={2}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Describe the incident clearly for audit logs and AI classification..."
              required
            />

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {(dtype === 'venue_closure' || dtype === 'equipment_failure' || dtype === 'composite') && (
                <SelectField label="Affected Venue" value={selectedVenueCode} onChange={(e) => setSelectedVenueCode(e.target.value)}>
                  {venues.map((v) => (
                    <option key={v.id} value={v.venue_code}>
                      {v.venue_code} — {v.name} (cap {v.capacity})
                    </option>
                  ))}
                </SelectField>
              )}
              {(dtype === 'speaker_cancellation' || dtype === 'composite') && (
                <SelectField label="Affected Speaker" value={selectedSpeakerCode} onChange={(e) => setSelectedSpeakerCode(e.target.value)}>
                  {speakers.map((s) => (
                    <option key={s.id} value={s.speaker_code}>
                      {s.speaker_code} — {s.name} ({s.expertise})
                    </option>
                  ))}
                </SelectField>
              )}
              {(dtype === 'sponsor_withdrawal' || dtype === 'budget_reduction') && (
                <InputField
                  label="Financial Impact (INR)"
                  type="number"
                  min={0}
                  value={financialAmount}
                  onChange={(e) => setFinancialAmount(Number(e.target.value))}
                />
              )}
              {dtype === 'volunteer_shortage' && (
                <InputField
                  label="Unavailable Volunteers Count"
                  type="number"
                  min={1}
                  max={40}
                  value={volunteerCount}
                  onChange={(e) => setVolunteerCount(Number(e.target.value))}
                />
              )}
              {dtype === 'equipment_failure' && (
                <InputField
                  label="Failed Equipment (comma-separated)"
                  value={failedEquip}
                  onChange={(e) => setFailedEquip(e.target.value)}
                />
              )}
            </div>

            <Button type="submit" variant="danger" size="sm" disabled={!canEdit} loading={busyAction === 'custom'}>
              <AlertTriangle className="h-3.5 w-3.5" /> Process Disruption & Re-Optimize
            </Button>
          </form>
        </Card>

        {/* Latest AI Decision Explanation */}
        <Card className="p-5 lg:col-span-2 flex flex-col gap-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-[#172033] flex items-center gap-1.5">
              <Sparkles className="h-4 w-4 text-[#2563EB]" /> Recovery Explanation
            </h3>
            {latestRev?.ai_explanation && (
              <Badge className="bg-[#EFF6FF] text-[#2563EB] border-[#BFDBFE] text-[10px]">
                {latestRev.ai_explanation.source === 'nvidia_nim' ? 'NVIDIA NIM' : 'Fallback'}
              </Badge>
            )}
          </div>
          {latestRev?.ai_explanation ? (
            <div className="space-y-3 text-xs">
              <p className="text-[#172033] leading-relaxed font-medium">{latestRev.ai_explanation.summary}</p>
              <div className="rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] p-3 text-[#475569] whitespace-pre-line leading-relaxed max-h-44 overflow-y-auto">
                {latestRev.ai_explanation.detailed_explanation}
              </div>
              {latestRev.ai_explanation.recommendations?.length > 0 && (
                <div>
                  <div className="font-semibold text-[#172033] mb-1">Recommended Next Actions</div>
                  <ul className="space-y-1 text-[#475569] list-disc pl-4">
                    {latestRev.ai_explanation.recommendations.map((r, i) => (
                      <li key={i}>{r}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          ) : (
            <p className="text-xs text-[#64748B]">
              Process any disruption above to view an explainable recovery report generated from the verified OR-Tools solution.
            </p>
          )}
        </Card>
      </div>

      {/* Disruption History Timeline */}
      <Card className="p-5">
        <h3 className="text-sm font-semibold text-[#172033] mb-3">Chronological Disruption Timeline</h3>
        {disruptions.length === 0 ? (
          <div className="text-xs text-[#64748B] py-6 text-center">
            No disruptions processed yet. Run Update 1, 2, or 3 above to test sequential recovery.
          </div>
        ) : (
          <div className="space-y-3">
            {disruptions.map((d) => (
              <div key={d.id} className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3.5 flex flex-col sm:flex-row sm:items-start justify-between gap-2">
                <div className="space-y-1 min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs font-semibold text-[#172033]">{d.update_code}</span>
                    <span className="text-xs font-semibold text-[#172033]">{d.title}</span>
                    <Badge className={statusBadgeClasses(d.processing_status)}>{d.processing_status}</Badge>
                    <Badge className="bg-white text-[#475569] border-[#E2E8F0] capitalize">
                      {d.disruption_type.replaceAll('_', ' ')}
                    </Badge>
                  </div>
                  <p className="text-xs text-[#475569]">{d.description}</p>
                  {d.summary && <p className="text-xs font-medium text-[#2563EB]">{d.summary}</p>}
                </div>
                {d.financial_impact > 0 && (
                  <div className="text-xs font-bold text-[#DC2626] shrink-0">
                    -{formatINR(d.financial_impact)}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </Card>

      <ConfirmModal
        open={resetConfirm}
        onClose={() => setResetConfirm(false)}
        onConfirm={handleReset}
        loading={busyAction === 'reset'}
        danger
        title="Reset Festival to Initial Baseline?"
        description="This resets the demo to ₹5,00,000 budget, 30 events, 10 open venues, and 50 available volunteers, clearing disruption history so you can repeat the live demo."
        confirmLabel="Reset Festival"
      />
    </div>
  )
}


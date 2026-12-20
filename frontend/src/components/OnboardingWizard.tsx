import React, { useState } from 'react'
import { CheckCircle2, ArrowRight, ArrowLeft, Sparkles } from 'lucide-react'
import { api } from '@/services/api'
import { useAuth } from '@/context/AuthContext'
import { AlertBanner, Button, Card, InputField, SelectField } from '@/components/ui/common'

export const OnboardingWizard: React.FC<{ onDone: () => void }> = ({ onDone }) => {
  const { refreshUser, bumpDataVersion, notify } = useAuth()
  const [step, setStep] = useState(1)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [form, setForm] = useState({
    name: '',
    festival_date: '2026-12-28',
    total_attendees: 1500,
    venues_count: 6,
    volunteers_count: 25,
    initial_budget: 300000,
    event_categories: 'Keynote, Workshop, Competition, Cultural, Networking',
    day_start_hour: 9,
    day_end_hour: 20,
    days: 2,
    currency: 'INR',
  })

  const handleComplete = async () => {
    setError(null)
    setSaving(true)
    try {
      await api.completeOnboarding({
        ...form,
        total_attendees: Number(form.total_attendees),
        venues_count: Number(form.venues_count),
        volunteers_count: Number(form.volunteers_count),
        initial_budget: Number(form.initial_budget),
        day_start_hour: Number(form.day_start_hour),
        day_end_hour: Number(form.day_end_hour),
        days: Number(form.days),
        event_categories: form.event_categories.split(',').map((s) => s.trim()).filter(Boolean),
      })
      await refreshUser()
      bumpDataVersion()
      notify('Your isolated festival workspace is live!', 'success')
      onDone()
    } catch (err: any) {
      setError(err.message || 'Onboarding failed.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="max-w-2xl mx-auto py-6">
      <Card className="p-6 space-y-6">
        <div>
          <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#2563EB] bg-[#EFF6FF] border border-[#BFDBFE] rounded-full px-3 py-1 mb-2">
            <Sparkles className="h-3.5 w-3.5" /> First-Time Workspace Setup
          </div>
          <h2 className="text-xl font-bold text-[#172033]">Configure Your Festival Workspace</h2>
          <p className="text-sm text-[#64748B] mt-0.5">
            Your data is completely isolated from the public AURA &apos;26 demo records.
          </p>
        </div>

        {/* Progress Indicator */}
        <div className="flex items-center gap-2">
          {[1, 2, 3].map((n) => (
            <div key={n} className="flex-1 flex items-center gap-2">
              <div className={`h-7 w-7 rounded-full flex items-center justify-center text-xs font-bold shrink-0 ${
                step >= n ? 'bg-[#2563EB] text-white' : 'bg-[#F1F5F9] text-[#64748B]'
              }`}>
                {step > n ? <CheckCircle2 className="h-4 w-4" /> : n}
              </div>
              <span className="text-xs font-medium text-[#475569] hidden sm:inline">
                {n === 1 ? 'Identity & Dates' : n === 2 ? 'Scale & Resources' : 'Hours & Budget'}
              </span>
              {n < 3 && <div className={`flex-1 h-0.5 ${step > n ? 'bg-[#2563EB]' : 'bg-[#E2E8F0]'}`} />}
            </div>
          ))}
        </div>

        {error && <AlertBanner type="error" message={error} />}

        {step === 1 && (
          <div className="space-y-4">
            <InputField label="Festival Name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="e.g. TechNova 2026" required />
            <div className="grid grid-cols-2 gap-3">
              <InputField label="Festival Start Date" type="date" value={form.festival_date} onChange={(e) => setForm({ ...form, festival_date: e.target.value })} />
              <SelectField label="Duration (Days)" value={form.days} onChange={(e) => setForm({ ...form, days: Number(e.target.value) })}>
                {[1, 2, 3, 4, 5].map((d) => <option key={d} value={d}>{d} Day(s)</option>)}
              </SelectField>
            </div>
            <InputField label="Event Categories (comma-separated)" value={form.event_categories} onChange={(e) => setForm({ ...form, event_categories: e.target.value })} />
          </div>
        )}

        {step === 2 && (
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <InputField label="Expected Attendees" type="number" min={50} value={form.total_attendees} onChange={(e) => setForm({ ...form, total_attendees: Number(e.target.value) })} />
            <InputField label="Available Venues" type="number" min={1} max={30} value={form.venues_count} onChange={(e) => setForm({ ...form, venues_count: Number(e.target.value) })} />
            <InputField label="Volunteers" type="number" min={1} max={200} value={form.volunteers_count} onChange={(e) => setForm({ ...form, volunteers_count: Number(e.target.value) })} />
          </div>
        )}

        {step === 3 && (
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-3">
              <InputField label="Initial Budget" type="number" min={10000} value={form.initial_budget} onChange={(e) => setForm({ ...form, initial_budget: Number(e.target.value) })} />
              <SelectField label="Currency" value={form.currency} onChange={(e) => setForm({ ...form, currency: e.target.value })}>
                <option value="INR">INR (₹)</option>
                <option value="USD">USD ($)</option>
                <option value="EUR">EUR (€)</option>
              </SelectField>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <InputField label="Operating Start Hour (0–23)" type="number" min={6} max={12} value={form.day_start_hour} onChange={(e) => setForm({ ...form, day_start_hour: Number(e.target.value) })} />
              <InputField label="Operating End Hour (0–23)" type="number" min={14} max={23} value={form.day_end_hour} onChange={(e) => setForm({ ...form, day_end_hour: Number(e.target.value) })} />
            </div>
          </div>
        )}

        <div className="flex items-center justify-between pt-2 border-t border-[#E2E8F0]">
          <Button variant="outline" size="sm" disabled={step === 1} onClick={() => setStep((s) => s - 1)}>
            <ArrowLeft className="h-3.5 w-3.5" /> Back
          </Button>
          {step < 3 ? (
            <Button variant="primary" size="sm" disabled={step === 1 && form.name.trim().length < 2} onClick={() => setStep((s) => s + 1)}>
              Continue <ArrowRight className="h-3.5 w-3.5" />
            </Button>
          ) : (
            <Button variant="success" size="sm" loading={saving} onClick={handleComplete}>
              <CheckCircle2 className="h-3.5 w-3.5" /> Launch Workspace
            </Button>
          )}
        </div>
      </Card>
    </div>
  )
}


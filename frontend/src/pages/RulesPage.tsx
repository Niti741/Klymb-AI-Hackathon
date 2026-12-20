import React, { useEffect, useState } from 'react'
import { BookOpen, Plus, CheckCircle2, Edit3, Trash2, Info } from 'lucide-react'
import { api } from '@/services/api'
import { useAuth } from '@/context/AuthContext'
import { AlertBanner, Badge, Button, Card, InputField, LoadingState, Modal, SelectField, TextareaField } from '@/components/ui/common'

const CATEGORIES = [
  { id: 'all', label: 'All Policies' },
  { id: 'attendee', label: 'Attendee Rules' },
  { id: 'volunteer', label: 'Volunteer Rules' },
  { id: 'organizer', label: 'Organizer Rules' },
  { id: 'event', label: 'Event Rules' },
]

export const RulesPage: React.FC = () => {
  const { user, canEdit, dataVersion, notify } = useAuth()
  const [cat, setCat] = useState('all')
  const [data, setData] = useState<{ disclaimer: string; acknowledged_categories: string[]; rules: any[] } | null>(null)
  const [loading, setLoading] = useState(true)
  const [modalOpen, setModalOpen] = useState(false)
  const [editing, setEditing] = useState<any | null>(null)
  const [saving, setSaving] = useState(false)
  const [form, setForm] = useState({
    category: 'attendee',
    title: '',
    summary: '',
    details: '',
    tooltip: '',
    is_mandatory: true,
  })

  const load = () => {
    setLoading(true)
    api
      .getRules(cat)
      .then(setData)
      .catch((e) => notify(e.message, 'error'))
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    load()
  }, [cat, dataVersion])

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault()
    setSaving(true)
    try {
      if (editing) {
        await api.updateRule(editing.id, form)
        notify(`Updated policy ${editing.rule_code}.`, 'success')
      } else {
        await api.createRule(form)
        notify('New festival policy added.', 'success')
      }
      setModalOpen(false)
      setEditing(null)
      load()
    } catch (err: any) {
      notify(err.message || 'Could not save rule.', 'error')
    } finally {
      setSaving(false)
    }
  }

  const handleDelete = async (rule: any) => {
    try {
      await api.deleteRule(rule.id)
      notify(`Deleted policy ${rule.rule_code}.`, 'info')
      load()
    } catch (err: any) {
      notify(err.message, 'error')
    }
  }

  const handleAck = async (category: string) => {
    try {
      await api.acknowledgeRules(category)
      notify(`Acknowledged ${category} policies.`, 'success')
      load()
    } catch (err: any) {
      notify(err.message, 'error')
    }
  }

  if (loading && !data) return <LoadingState label="Loading Policies & Guidelines..." />

  const acked = new Set(data?.acknowledged_categories || [])

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-[#172033] tracking-tight flex items-center gap-2">
            <BookOpen className="h-5 w-5 text-[#2563EB]" /> Policies & Guidelines
          </h2>
          <p className="text-sm text-[#64748B]">
            Configurable festival rules for attendees, workforce, organizers, and scheduled events.
          </p>
        </div>
        {canEdit && (
          <Button
            variant="primary"
            size="sm"
            onClick={() => {
              setEditing(null)
              setForm({ category: cat === 'all' ? 'attendee' : cat, title: '', summary: '', details: '', tooltip: '', is_mandatory: true })
              setModalOpen(true)
            }}
          >
            <Plus className="h-3.5 w-3.5" /> Add Policy
          </Button>
        )}
      </div>

      {data?.disclaimer && (
        <AlertBanner type="info" message={data.disclaimer} />
      )}

      {/* Category Filter Tabs */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-1.5">
          {CATEGORIES.map((c) => (
            <button
              key={c.id}
              onClick={() => setCat(c.id)}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium border cursor-pointer transition-colors ${
                cat === c.id
                  ? 'bg-[#2563EB] text-white border-[#2563EB]'
                  : 'bg-white text-[#475569] border-[#E2E8F0] hover:bg-[#F8FAFC]'
              }`}
            >
              {c.label}
            </button>
          ))}
        </div>

        {user && (
          <div className="flex items-center gap-2">
            {acked.has('volunteer') ? (
              <Badge className="bg-[#F0FDF4] text-[#15803D] border-[#BBF7D0]">
                <CheckCircle2 className="h-3 w-3" /> Volunteer Rules Acknowledged
              </Badge>
            ) : (
              <Button variant="success" size="sm" onClick={() => handleAck('volunteer')}>
                <CheckCircle2 className="h-3.5 w-3.5" /> Acknowledge Volunteer Rules
              </Button>
            )}
          </div>
        )}
      </div>

      {/* Rules Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {(data?.rules || []).map((r) => (
          <Card key={r.id} className="p-4 flex flex-col gap-2">
            <div className="flex items-start justify-between gap-2">
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="font-mono text-xs font-semibold text-[#2563EB]">{r.rule_code}</span>
                <Badge className="bg-[#F1F5F9] text-[#475569] border-[#E2E8F0] capitalize">{r.category}</Badge>
                {r.is_mandatory && (
                  <Badge className="bg-[#FFFBEB] text-[#B45309] border-[#FDE68A]">Mandatory</Badge>
                )}
              </div>
              {canEdit && (
                <div className="flex items-center gap-1">
                  <button
                    onClick={() => {
                      setEditing(r)
                      setForm({
                        category: r.category,
                        title: r.title,
                        summary: r.summary,
                        details: r.details,
                        tooltip: r.tooltip || '',
                        is_mandatory: r.is_mandatory,
                      })
                      setModalOpen(true)
                    }}
                    className="p-1 text-[#64748B] hover:text-[#2563EB] cursor-pointer"
                    aria-label="Edit policy"
                  >
                    <Edit3 className="h-3.5 w-3.5" />
                  </button>
                  <button
                    onClick={() => handleDelete(r)}
                    className="p-1 text-[#64748B] hover:text-[#DC2626] cursor-pointer"
                    aria-label="Delete policy"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              )}
            </div>
            <h3 className="text-sm font-semibold text-[#172033]">{r.title}</h3>
            <p className="text-xs font-medium text-[#475569]">{r.summary}</p>
            <p className="text-xs text-[#64748B] leading-relaxed">{r.details}</p>
            {r.tooltip && (
              <div className="text-[11px] text-[#2563EB] inline-flex items-center gap-1 mt-auto pt-2 border-t border-[#F1F5F9]">
                <Info className="h-3 w-3 shrink-0" /> Key term: {r.tooltip}
              </div>
            )}
          </Card>
        ))}
      </div>

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title={editing ? `Edit ${editing.rule_code}` : 'Add Festival Policy'}>
        <form onSubmit={handleSave} className="space-y-3">
          <SelectField label="Category" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} disabled={Boolean(editing)}>
            <option value="attendee">Attendee Rules</option>
            <option value="volunteer">Volunteer Rules</option>
            <option value="organizer">Organizer Rules</option>
            <option value="event">Event Rules</option>
          </SelectField>
          <InputField label="Policy Title" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} required />
          <InputField label="Short Summary" value={form.summary} onChange={(e) => setForm({ ...form, summary: e.target.value })} required />
          <TextareaField label="Detailed Guideline" rows={3} value={form.details} onChange={(e) => setForm({ ...form, details: e.target.value })} required />
          <InputField label="Quick Term Explanation (Tooltip)" value={form.tooltip} onChange={(e) => setForm({ ...form, tooltip: e.target.value })} />
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setModalOpen(false)}>Cancel</Button>
            <Button type="submit" loading={saving}>Save Policy</Button>
          </div>
        </form>
      </Modal>
    </div>
  )
}


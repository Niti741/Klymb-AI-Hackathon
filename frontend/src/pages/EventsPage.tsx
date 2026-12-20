import React, { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Plus, Search, CheckCircle2, Lock, Edit3 } from 'lucide-react'
import { api } from '@/services/api'
import { useAuth } from '@/context/AuthContext'
import type { EventItem } from '@/types'
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  ConfirmModal,
  InputField,
  LoadingState,
  Modal,
  SelectField,
} from '@/components/ui/common'
import { formatINR, priorityBadgeClasses, statusBadgeClasses } from '@/utils/format'

export const EventsPage: React.FC = () => {
  const { dataVersion, bumpDataVersion, canEdit, notify } = useAuth()
  const [searchParams] = useSearchParams()
  const [events, setEvents] = useState<EventItem[]>([])
  const [loading, setLoading] = useState(true)
  const [search, setSearch] = useState(searchParams.get('q') || '')
  const [statusFilter, setStatusFilter] = useState('All')
  const [createOpen, setCreateOpen] = useState(false)
  const [editEvent, setEditEvent] = useState<EventItem | null>(null)
  const [completeTarget, setCompleteTarget] = useState<EventItem | null>(null)
  const [saving, setSaving] = useState(false)

  const [form, setForm] = useState({
    name: '',
    category: 'Workshop',
    priority_label: 'High',
    expected_attendees: 150,
    duration_minutes: 60,
    min_volunteers: 2,
    required_equipment: 'projector, wifi, mic',
    operating_cost: 6000,
    equipment_cost: 1000,
    requires_speaker: false,
    speaker_expertise: '',
  })

  const load = () => {
    setLoading(true)
    api
      .getEvents({ status_filter: statusFilter, search })
      .then(setEvents)
      .catch((e) => notify(e.message, 'error'))
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    load()
  }, [dataVersion, statusFilter])

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    load()
  }

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault()
    setSaving(true)
    try {
      await api.createEvent({
        ...form,
        expected_attendees: Number(form.expected_attendees),
        required_venue_capacity: Number(form.expected_attendees),
        duration_minutes: Number(form.duration_minutes),
        min_volunteers: Number(form.min_volunteers),
        operating_cost: Number(form.operating_cost),
        equipment_cost: Number(form.equipment_cost),
        required_equipment: form.required_equipment
          .split(',')
          .map((x) => x.trim().toLowerCase())
          .filter(Boolean),
      })
      notify('Event created. Run OR-Tools Optimizer to assign venue and slot.', 'success')
      setCreateOpen(false)
      bumpDataVersion()
    } catch (err: any) {
      notify(err.message || 'Could not create event.', 'error')
    } finally {
      setSaving(false)
    }
  }

  const handleUpdate = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!editEvent) return
    setSaving(true)
    try {
      await api.updateEvent(editEvent.id, {
        name: form.name,
        priority_label: form.priority_label,
        expected_attendees: Number(form.expected_attendees),
        required_venue_capacity: Number(form.expected_attendees),
        operating_cost: Number(form.operating_cost),
        equipment_cost: Number(form.equipment_cost),
        cost_change_reason: 'Updated via Events management page',
      })
      notify(`Updated ${editEvent.event_code}. Cost changes recorded in ledger.`, 'success')
      setEditEvent(null)
      bumpDataVersion()
    } catch (err: any) {
      notify(err.message || 'Update failed.', 'error')
    } finally {
      setSaving(false)
    }
  }

  const handleConfirmComplete = async () => {
    if (!completeTarget) return
    setSaving(true)
    try {
      await api.completeEvent(completeTarget.id)
      notify(`${completeTarget.event_code} confirmed Completed and locked immutable!`, 'success')
      setCompleteTarget(null)
      bumpDataVersion()
    } catch (err: any) {
      notify(err.message || 'Cannot complete event.', 'error')
    } finally {
      setSaving(false)
    }
  }

  const openEdit = (ev: EventItem) => {
    setForm({
      name: ev.name,
      category: ev.category,
      priority_label: ev.priority_label,
      expected_attendees: ev.expected_attendees,
      duration_minutes: ev.duration_minutes,
      min_volunteers: ev.min_volunteers,
      required_equipment: ev.required_equipment.join(', '),
      operating_cost: ev.operating_cost,
      equipment_cost: ev.equipment_cost,
      requires_speaker: ev.requires_speaker,
      speaker_expertise: ev.speaker_expertise || '',
    })
    setEditEvent(ev)
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-[#172033] tracking-tight">Events Directory</h2>
          <p className="text-sm text-[#64748B]">
            Manage all {events.length} events, staffing requirements, equipment, costs, and immutable completion locks.
          </p>
        </div>
        <Button
          variant="primary"
          size="sm"
          disabled={!canEdit}
          onClick={() => {
            setForm({
              name: '',
              category: 'Workshop',
              priority_label: 'High',
              expected_attendees: 150,
              duration_minutes: 60,
              min_volunteers: 2,
              required_equipment: 'projector, wifi, mic',
              operating_cost: 6000,
              equipment_cost: 1000,
              requires_speaker: false,
              speaker_expertise: '',
            })
            setCreateOpen(true)
          }}
        >
          <Plus className="h-3.5 w-3.5" /> Add Event
        </Button>
      </div>

      {!canEdit && (
        <AlertBanner
          type="info"
          message="Read-only mode. Sign in as Lead Organizer or Admin to create, edit, or confirm completed events."
        />
      )}

      <Card className="p-3 flex flex-col sm:flex-row gap-2">
        <form onSubmit={handleSearchSubmit} className="flex-1 flex gap-2">
          <div className="relative flex-1">
            <Search className="h-3.5 w-3.5 text-[#94A3B8] absolute left-3 top-2.5" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Filter by event ID, name, or category..."
              className="w-full h-9 pl-8 pr-3 text-xs rounded-lg border border-[#E2E8F0] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20 focus:border-[#2563EB]"
            />
          </div>
          <Button type="submit" variant="outline" size="sm">
            Search
          </Button>
        </form>
        <SelectField
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="sm:w-44 text-xs"
        >
          {['All', 'Scheduled', 'Completed', 'Moved', 'Cancelled', 'Planned', 'At Risk'].map((st) => (
            <option key={st} value={st}>
              Status: {st}
            </option>
          ))}
        </SelectField>
      </Card>

      {loading ? (
        <LoadingState />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#F8FAFC] text-[#64748B] border-b border-[#E2E8F0]">
                <tr>
                  <th className="py-3 px-4 font-semibold">Event</th>
                  <th className="py-3 px-3 font-semibold">Priority</th>
                  <th className="py-3 px-3 font-semibold">Cap / Att.</th>
                  <th className="py-3 px-3 font-semibold">Venue & Slot</th>
                  <th className="py-3 px-3 font-semibold">Vols</th>
                  <th className="py-3 px-3 font-semibold">Speaker</th>
                  <th className="py-3 px-3 font-semibold text-right">Total Cost</th>
                  <th className="py-3 px-3 font-semibold">Status</th>
                  <th className="py-3 px-4 font-semibold text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#F1F5F9]">
                {events.map((ev) => (
                  <tr key={ev.id} className="hover:bg-[#F8FAFC]">
                    <td className="py-3 px-4">
                      <div className="flex items-center gap-1.5">
                        {ev.is_locked_completed && <Lock className="h-3 w-3 text-[#16A34A]" />}
                        <span className="font-mono text-[#64748B]">{ev.event_code}</span>
                        <span className="text-[10px] px-1.5 py-0.5 rounded bg-[#F1F5F9] text-[#475569]">{ev.category}</span>
                      </div>
                      <div className="font-medium text-[#172033] mt-0.5">{ev.name}</div>
                    </td>
                    <td className="py-3 px-3">
                      <Badge className={priorityBadgeClasses(ev.priority_label)}>{ev.priority_label}</Badge>
                    </td>
                    <td className="py-3 px-3 text-[#475569] tabular-nums whitespace-nowrap">
                      {ev.expected_attendees} / {ev.venue_capacity ?? '—'}
                    </td>
                    <td className="py-3 px-3 text-[#475569] whitespace-nowrap">
                      <div className="font-medium text-[#172033]">{ev.assigned_venue_name || 'Unassigned'}</div>
                      <div className="text-[11px] text-[#64748B]">{ev.time_slot}</div>
                    </td>
                    <td className="py-3 px-3 text-[#475569] tabular-nums">
                      {ev.volunteer_codes.length} / {ev.min_volunteers}
                    </td>
                    <td className="py-3 px-3 text-[#475569] whitespace-nowrap">
                      {ev.requires_speaker ? ev.assigned_speaker_name || 'Missing' : 'Not required'}
                    </td>
                    <td className="py-3 px-3 text-right font-medium text-[#172033] tabular-nums whitespace-nowrap">
                      {formatINR(ev.status === 'Cancelled' ? 0 : ev.total_cost || ev.operating_cost + ev.equipment_cost)}
                    </td>
                    <td className="py-3 px-3">
                      <Badge className={statusBadgeClasses(ev.status)}>{ev.status}</Badge>
                    </td>
                    <td className="py-3 px-4 text-right whitespace-nowrap">
                      {ev.is_locked_completed ? (
                        <span className="text-[11px] text-[#16A34A] font-medium inline-flex items-center gap-1">
                          <Lock className="h-3 w-3" /> Frozen
                        </span>
                      ) : (
                        <div className="inline-flex items-center gap-1">
                          <Button variant="ghost" size="sm" disabled={!canEdit} onClick={() => openEdit(ev)} title="Edit event">
                            <Edit3 className="h-3.5 w-3.5" />
                          </Button>
                          {ev.status !== 'Cancelled' && ev.assigned_venue_id && (
                            <Button
                              variant="outline"
                              size="sm"
                              disabled={!canEdit}
                              onClick={() => setCompleteTarget(ev)}
                              title="Confirm event completed & lock immutable"
                            >
                              <CheckCircle2 className="h-3.5 w-3.5 text-[#16A34A]" /> Complete
                            </Button>
                          )}
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {/* Create Event Modal */}
      <Modal open={createOpen} onClose={() => setCreateOpen(false)} title="Create New Event">
        <form onSubmit={handleCreate} className="space-y-3">
          <InputField label="Event Name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
          <div className="grid grid-cols-2 gap-3">
            <InputField label="Category" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} required />
            <SelectField label="Priority" value={form.priority_label} onChange={(e) => setForm({ ...form, priority_label: e.target.value })}>
              {['Critical', 'High', 'Medium', 'Low'].map((p) => (
                <option key={p} value={p}>{p}</option>
              ))}
            </SelectField>
          </div>
          <div className="grid grid-cols-3 gap-3">
            <InputField label="Attendees" type="number" min={10} value={form.expected_attendees} onChange={(e) => setForm({ ...form, expected_attendees: Number(e.target.value) })} required />
            <InputField label="Duration (min)" type="number" step={30} min={30} value={form.duration_minutes} onChange={(e) => setForm({ ...form, duration_minutes: Number(e.target.value) })} required />
            <InputField label="Min Volunteers" type="number" min={0} value={form.min_volunteers} onChange={(e) => setForm({ ...form, min_volunteers: Number(e.target.value) })} required />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <InputField label="Operating Cost (INR)" type="number" min={0} value={form.operating_cost} onChange={(e) => setForm({ ...form, operating_cost: Number(e.target.value) })} required />
            <InputField label="Equipment Cost (INR)" type="number" min={0} value={form.equipment_cost} onChange={(e) => setForm({ ...form, equipment_cost: Number(e.target.value) })} required />
          </div>
          <InputField label="Required Equipment (comma-separated)" value={form.required_equipment} onChange={(e) => setForm({ ...form, required_equipment: e.target.value })} />
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setCreateOpen(false)}>Cancel</Button>
            <Button type="submit" loading={saving}>Create Event</Button>
          </div>
        </form>
      </Modal>

      {/* Edit Event Modal */}
      <Modal open={!!editEvent} onClose={() => setEditEvent(null)} title={`Edit ${editEvent?.event_code}`}>
        <form onSubmit={handleUpdate} className="space-y-3">
          <InputField label="Event Name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
          <div className="grid grid-cols-2 gap-3">
            <SelectField label="Priority" value={form.priority_label} onChange={(e) => setForm({ ...form, priority_label: e.target.value })}>
              {['Critical', 'High', 'Medium', 'Low'].map((p) => (
                <option key={p} value={p}>{p}</option>
              ))}
            </SelectField>
            <InputField label="Expected Attendees" type="number" min={10} value={form.expected_attendees} onChange={(e) => setForm({ ...form, expected_attendees: Number(e.target.value) })} required />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <InputField label="Operating Cost (INR)" type="number" min={0} value={form.operating_cost} onChange={(e) => setForm({ ...form, operating_cost: Number(e.target.value) })} required />
            <InputField label="Equipment Cost (INR)" type="number" min={0} value={form.equipment_cost} onChange={(e) => setForm({ ...form, equipment_cost: Number(e.target.value) })} required />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setEditEvent(null)}>Cancel</Button>
            <Button type="submit" loading={saving}>Save Changes</Button>
          </div>
        </form>
      </Modal>

      <ConfirmModal
        open={!!completeTarget}
        onClose={() => setCompleteTarget(null)}
        onConfirm={handleConfirmComplete}
        loading={saving}
        title={`Confirm ${completeTarget?.event_code} Completed?`}
        description={`Marking "${completeTarget?.name}" as Completed permanently freezes its venue, time slot, volunteers, and cost across all future crisis revisions.`}
        confirmLabel="Confirm & Lock Completed"
      />
    </div>
  )
}


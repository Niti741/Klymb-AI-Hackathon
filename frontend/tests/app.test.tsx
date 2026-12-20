import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import { formatINR, formatMinutes, statusBadgeClasses, priorityBadgeClasses } from '@/utils/format'
import App from '@/App'

const mockDashboard = {
  festival: {
    id: 1,
    name: "AURA '26 Tech & Cultural Fest",
    code: 'AURA2026',
    tagline: 'Test Fest',
    status: 'Live',
    is_demo: true,
    currency: 'INR',
    days: 2,
    current_revision_code: 'REV-001',
    revision_count: 1,
  },
  metrics: {
    total_attendees: 5000,
    total_events: 30,
    total_venues: 10,
    open_venues: 10,
    closed_venues: 0,
    total_volunteers: 50,
    available_volunteers: 50,
    assigned_volunteers: 34,
    unassigned_volunteers: 16,
    unavailable_volunteers: 0,
    available_speakers: 11,
    total_speakers: 11,
    completed_events: 0,
    scheduled_events: 30,
    upcoming_events: 30,
    moved_events: 0,
    cancelled_events: 0,
    at_risk_events: 0,
    planned_events: 0,
    initial_budget: 500000,
    revised_budget: 500000,
    total_spending: 435000,
    remaining_budget: 65000,
    budget_utilization_pct: 87.0,
    completion_pct: 0,
    feasibility_pct: 100.0,
    disruptions_processed: 0,
    hard_violations: 0,
  },
  health: { status: 'Healthy', color: 'green', message: 'All constraints satisfied.' },
  score: {
    total_score: 96.5,
    max_score: 100,
    grade: 'A+',
    breakdown: [
      { key: 'completed_events', label: 'Completed & Feasible Events', score: 30, max_score: 30, reasons: ['All 30 feasible'] },
    ],
  },
  charts: {
    budget_utilization: [{ name: 'Spent', value: 435000, fill: '#2563EB' }],
    event_status: [{ name: 'Scheduled', value: 30, fill: '#2563EB' }],
    venue_utilization: [{ venue_code: 'VEN-01', name: 'Main Aud', capacity: 1200, status: 'Occupied', events_count: 3, booked_hours: 4, utilization_pct: 18 }],
    volunteer_allocation: [{ name: 'Assigned', value: 34, fill: '#2563EB' }],
    spending_by_category: [{ category: 'Cultural', amount: 100000 }],
  },
  ai_status: { configured: true, provider: 'NVIDIA NIM', base_url: '', model: 'nvidia/nemotron-3.5-lightning-30b-a3b', mode: 'live', message: 'Connected' },
  unread_notifications: 1,
  notifications: [],
  recent_changes: [],
  upcoming_events: [{ event_code: 'EVT-01', name: 'Opening Ceremony', status: 'Scheduled', priority: 'Critical', venue: 'Main Auditorium', slot: 'Day 1 · 09:00–10:00' }],
}

beforeEach(() => {
  vi.stubGlobal(
    'ResizeObserver',
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    }
  )
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      if (String(url).includes('/api/notifications')) {
        return {
          ok: true,
          json: async () => ({
            unread_count: 2,
            items: [
              { id: 1, category: 'system', title: 'Demo Ready', message: 'Isolated demo active.', severity: 'info', is_read: false, is_archived: false, created_at: new Date().toISOString() },
            ],
          }),
        }
      }
      return {
        ok: true,
        json: async () => mockDashboard,
      }
    })
  )
})

describe('Format Utilities', () => {
  it('formats INR currency properly', () => {
    expect(formatINR(500000)).toContain('5,00,000')
    expect(formatINR(350000)).toContain('3,50,000')
  })

  it('formats minutes to HH:MM', () => {
    expect(formatMinutes(540)).toBe('09:00')
    expect(formatMinutes(1200)).toBe('20:00')
    expect(formatMinutes(null)).toBe('--:--')
  })

  it('maps light-theme badge classes', () => {
    expect(statusBadgeClasses('Completed')).toContain('15803D')
    expect(statusBadgeClasses('Cancelled')).toContain('B91C1C')
    expect(priorityBadgeClasses('Critical')).toContain('DC2626')
  })
})

describe('FestRescue AI V2 Shell, Global Search & Notifications', () => {
  it('renders V2 sidebar terminology, Demo badge, global search, and unread notification badge', async () => {
    render(<App />)
    await waitFor(() => {
      expect(screen.getByText('Festival Command Overview')).toBeInTheDocument()
    })
    expect(screen.getByText('Resource Allocation Timeline')).toBeInTheDocument()
    expect(screen.getByText('Venue Operations')).toBeInTheDocument()
    expect(screen.getByText('Workforce Management')).toBeInTheDocument()
    expect(screen.getByText('Financial Overview')).toBeInTheDocument()
    expect(screen.getByText('Incident Management')).toBeInTheDocument()
    expect(screen.getByText('Policies & Guidelines')).toBeInTheDocument()
    expect(screen.getByText('Reports & Audit Trail')).toBeInTheDocument()
    expect(screen.getByText('Demo Data')).toBeInTheDocument()
    expect(screen.getByLabelText('Global search')).toBeInTheDocument()
    await waitFor(() => {
      expect(screen.getByTestId('unread-badge')).toHaveTextContent('2')
    })
  })
})

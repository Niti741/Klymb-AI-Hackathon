export interface UserInfo {
  id: number
  email: string
  full_name: string
  phone?: string | null
  organization?: string | null
  avatar_url?: string | null
  preferences?: Record<string, any>
  role: 'super_admin' | 'admin' | 'organizer' | 'volunteer' | 'viewer' | string
  is_active: boolean
  must_change_password?: boolean
  needs_onboarding?: boolean
  festival_id?: number | null
  festival?: { id: number; code: string; name: string; is_demo: boolean; currency: string } | null
  volunteer_code?: string | null
  permissions: string[]
  last_login_at?: string | null
}

export interface ScoreBreakdownItem {
  key: string
  label: string
  score: number
  max_score: number
  reasons: string[]
}

export interface AIStatus {
  configured: boolean
  credential_source?: string
  provider: string
  base_url: string
  model: string
  masked_key?: string | null
  mode: string
  connection_status?: string
  message: string
}

export interface DashboardData {
  festival: {
    id: number
    name: string
    code: string
    tagline: string
    status: string
    is_demo?: boolean
    currency?: string
    festival_date?: string | null
    days: number
    current_revision_code: string | null
    revision_count: number
  }
  metrics: {
    total_attendees: number
    total_events: number
    total_venues: number
    open_venues: number
    closed_venues: number
    total_volunteers: number
    available_volunteers: number
    assigned_volunteers: number
    unassigned_volunteers: number
    unavailable_volunteers: number
    available_speakers: number
    total_speakers: number
    completed_events: number
    scheduled_events: number
    upcoming_events: number
    moved_events: number
    cancelled_events: number
    at_risk_events: number
    planned_events: number
    initial_budget: number
    revised_budget: number
    total_spending: number
    remaining_budget: number
    budget_utilization_pct: number
    completion_pct: number
    feasibility_pct: number
    disruptions_processed: number
    hard_violations: number
  }
  health: { status: string; color: string; message: string }
  score: { total_score: number; max_score: number; grade: string; breakdown: ScoreBreakdownItem[] }
  charts: {
    budget_utilization: { name: string; value: number; fill: string }[]
    event_status: { name: string; value: number; fill: string }[]
    venue_utilization: {
      venue_code: string
      name: string
      capacity: number
      status: string
      events_count: number
      booked_hours: number
      utilization_pct: number
    }[]
    volunteer_allocation: { name: string; value: number; fill: string }[]
    spending_by_category: { category: string; amount: number }[]
  }
  ai_status: AIStatus
  unread_notifications?: number
  notifications: {
    id: string | number
    title: string
    message?: string
    type: string
    severity: string
    is_read?: boolean
    link_path?: string | null
    timestamp: string | null
  }[]
  recent_changes: any[]
  upcoming_events: {
    event_code: string
    name: string
    status: string
    priority: string
    venue: string
    slot: string
  }[]
}

export interface EventItem {
  id: number
  event_code: string
  name: string
  category: string
  description: string
  priority: number
  priority_label: string
  expected_attendees: number
  required_venue_capacity: number
  duration_minutes: number
  preferred_day: number
  preferred_start_minute: number
  scheduled_day: number | null
  start_minute: number | null
  end_minute: number | null
  time_slot: string
  min_volunteers: number
  required_equipment: string[]
  required_skills: string[]
  requires_speaker: boolean
  speaker_expertise: string | null
  preferred_speaker_name: string | null
  assigned_speaker_id: number | null
  assigned_speaker_name: string | null
  assigned_venue_id: number | null
  assigned_venue_code: string | null
  assigned_venue_name: string | null
  venue_capacity: number | null
  operating_cost: number
  equipment_cost: number
  venue_cost: number
  total_cost: number
  volunteer_ids: number[]
  volunteer_codes: string[]
  status: string
  is_locked_completed: boolean
  status_reason: string | null
}

export interface VenueItem {
  id: number
  venue_code: string
  name: string
  capacity: number
  location: string
  equipment: string[]
  failed_equipment: string[]
  operating_cost: number
  status: string
  is_available: boolean
  events_count: number
  booked_hours: number
  utilization_pct: number
  assigned_events: {
    event_code: string
    name: string
    status: string
    slot: string
    duration_minutes: number
    attendees: number
  }[]
}

export interface VolunteerItem {
  id: number
  volunteer_code: string
  name: string
  email: string
  phone?: string | null
  department?: string
  responsibilities?: string
  account_status?: string
  has_account?: boolean
  skills: string[]
  availability_days: number[]
  shift_window: string
  shift_start_minute: number
  shift_end_minute: number
  is_available: boolean
  max_hours: number
  assigned_hours: number
  assignment_status: string
  shifts: {
    event_code: string
    event_name: string
    day: number
    start_minute: number
    end_minute: number
    slot: string
    duration_hours: number
  }[]
  assigned_events_count: number
}

export interface SpeakerItem {
  id: number
  speaker_code: string
  name: string
  expertise: string
  organization: string
  is_available: boolean
  is_backup: boolean
  fee: number
  assigned_events: string[]
}

export interface RevisionItem {
  id: number
  revision_number: number
  revision_code: string
  trigger_type: string
  trigger_description: string
  parent_revision_id: number | null
  solver_status: string
  solver_time_ms: number
  available_budget: number
  total_spending: number
  remaining_funds: number
  events_scheduled: number
  events_completed: number
  events_moved: number
  events_cancelled: number
  unassigned_volunteers: number
  hard_violations: number
  score_total: number
  changes_summary: any[]
  verification_report: any
  ai_explanation: {
    source: string
    model_name: string | null
    summary: string
    detailed_explanation: string
    financial_summary: string
    risk_assessment: string
    recommendations: string[]
  } | null
  created_at: string
  snapshots?: any[]
}

export interface DisruptionItem {
  id: number
  update_code: string
  title: string
  description: string
  disruption_type: string
  severity: string
  affected_resources: Record<string, any>
  financial_impact: number
  processing_status: string
  sequence_order: number
  result_revision_id: number | null
  summary: string | null
  created_at: string
  processed_at: string | null
}

export interface NotificationItem {
  id: number
  category: string
  title: string
  message: string
  severity: string
  link_path?: string | null
  is_read: boolean
  is_archived: boolean
  created_at: string | null
  read_at?: string | null
}

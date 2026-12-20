const TOKEN_KEY = 'festrescue_token'
const USER_KEY = 'festrescue_user'

export function getStoredToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY)
  } catch {
    return null
  }
}

export function setStoredAuth(token: string, user: any) {
  try {
    localStorage.setItem(TOKEN_KEY, token)
    localStorage.setItem(USER_KEY, JSON.stringify(user))
  } catch {
    // ignore storage quota errors
  }
}

export function getStoredUser(): any | null {
  try {
    const raw = localStorage.getItem(USER_KEY)
    return raw ? JSON.parse(raw) : null
  } catch {
    return null
  }
}

export function clearStoredAuth() {
  try {
    localStorage.removeItem(TOKEN_KEY)
    localStorage.removeItem(USER_KEY)
  } catch {
    // ignore
  }
}

export class ApiError extends Error {
  status: number
  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

export const API_BASE_URL = String(import.meta.env.VITE_API_BASE_URL || '').replace(/\/+$/, '')

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getStoredToken()
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(options.headers as Record<string, string>),
  }
  if (token) {
    headers['Authorization'] = `Bearer ${token}`
  }

  const url = path.startsWith('http') ? path : `${API_BASE_URL}${path}`
  const res = await fetch(url, { ...options, headers })
  if (!res.ok) {
    let detail = `Request failed (${res.status})`
    try {
      const err = await res.json()
      detail = err.detail || err.message || detail
    } catch {
      // ignore non-JSON errors
    }
    throw new ApiError(detail, res.status)
  }
  return res.json()
}

export const api = {
  // Auth & Profile
  login: (email: string, password: string) =>
    request<{ access_token: string; user: any }>('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),
  register: (email: string, full_name: string, password: string) =>
    request<{ access_token: string; user: any }>('/api/auth/register', {
      method: 'POST',
      body: JSON.stringify({ email, full_name, password }),
    }),
  me: () => request<any>('/api/auth/me'),
  updateProfile: (payload: { full_name?: string; phone?: string; organization?: string; avatar_url?: string; preferences?: Record<string, any> }) =>
    request<any>('/api/auth/profile', { method: 'PATCH', body: JSON.stringify(payload) }),
  changePassword: (current_password: string, new_password: string) =>
    request<any>('/api/auth/change-password', { method: 'POST', body: JSON.stringify({ current_password, new_password }) }),
  forgotPassword: (email: string) =>
    request<{ message: string; dev_reset_token?: string }>('/api/auth/forgot-password', { method: 'POST', body: JSON.stringify({ email }) }),
  resetPassword: (token: string, new_password: string) =>
    request<{ message: string }>('/api/auth/reset-password', { method: 'POST', body: JSON.stringify({ token, new_password }) }),

  // Onboarding
  completeOnboarding: (payload: any) =>
    request<any>('/api/onboarding/complete', { method: 'POST', body: JSON.stringify(payload) }),

  // Global Search
  search: (q: string) => request<{ query: string; total: number; results: Record<string, any[]> }>(`/api/search?q=${encodeURIComponent(q)}`),

  // Persistent Notifications
  getNotifications: (includeArchived = false) =>
    request<{ unread_count: number; items: any[] }>(`/api/notifications?include_archived=${includeArchived}`),
  markNotificationRead: (id: number) =>
    request<any>(`/api/notifications/${id}/read`, { method: 'PATCH' }),
  markAllNotificationsRead: () =>
    request<any>('/api/notifications/read-all', { method: 'POST' }),
  archiveNotification: (id: number) =>
    request<any>(`/api/notifications/${id}`, { method: 'DELETE' }),

  // Dashboard & scoring
  getDashboard: () => request<any>('/api/dashboard'),
  getScoring: () => request<any>('/api/scoring'),

  // Events
  getEvents: (params?: { status_filter?: string; category?: string; search?: string }) => {
    const qs = new URLSearchParams()
    if (params?.status_filter) qs.set('status_filter', params.status_filter)
    if (params?.category) qs.set('category', params.category)
    if (params?.search) qs.set('search', params.search)
    return request<any[]>(`/api/events${qs.toString() ? `?${qs}` : ''}`)
  },
  createEvent: (data: any) =>
    request<any>('/api/events', { method: 'POST', body: JSON.stringify(data) }),
  updateEvent: (id: number, data: any) =>
    request<any>(`/api/events/${id}`, { method: 'PATCH', body: JSON.stringify(data) }),
  completeEvent: (id: number) =>
    request<any>(`/api/events/${id}/complete`, { method: 'POST' }),

  // Venues
  getVenues: () => request<any[]>('/api/venues'),
  setVenueStatus: (id: number, is_available: boolean, reason: string) =>
    request<any>(`/api/venues/${id}/status`, {
      method: 'PATCH',
      body: JSON.stringify({ is_available, reason }),
    }),

  // Speakers
  getSpeakers: () => request<any[]>('/api/speakers'),

  // Volunteers & Accounts
  getVolunteers: () => request<any[]>('/api/volunteers'),
  updateVolunteer: (id: number, payload: any) =>
    request<any>(`/api/volunteers/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  setVolunteerAvailability: (id: number, is_available: boolean, reason: string) =>
    request<any>(`/api/volunteers/${id}/availability`, {
      method: 'PATCH',
      body: JSON.stringify({ is_available, reason }),
    }),
  createVolunteerAccount: (id: number, payload: { email?: string; phone?: string; department?: string; responsibilities?: string }) =>
    request<any>(`/api/volunteers/${id}/account`, { method: 'POST', body: JSON.stringify(payload) }),
  resetVolunteerPassword: (id: number) =>
    request<any>(`/api/volunteers/${id}/reset-password`, { method: 'POST' }),
  setVolunteerAccountStatus: (id: number, account_status: 'Active' | 'Deactivated' | 'Revoked') =>
    request<any>(`/api/volunteers/${id}/account-status`, { method: 'PATCH', body: JSON.stringify({ account_status }) }),

  // Volunteer Portal
  getVolunteerPortal: () => request<any>('/api/volunteer-portal/me'),

  // Budget
  getBudget: () => request<any>('/api/budget'),
  addBudgetTransaction: (category: string, description: string, amount: number) =>
    request<any>('/api/budget/transactions', {
      method: 'POST',
      body: JSON.stringify({ category, description, amount }),
    }),
  adjustEventCost: (eventId: number, operating_cost: number | undefined, equipment_cost: number | undefined, reason: string) =>
    request<any>(`/api/budget/events/${eventId}/cost`, {
      method: 'POST',
      body: JSON.stringify({ operating_cost, equipment_cost, reason }),
    }),

  // Schedule, Revisions & Interactive Timeline Drag-Drop
  getSchedule: () => request<any>('/api/schedule'),
  optimizeSchedule: () => request<any>('/api/schedule/optimize', { method: 'POST' }),
  moveEvent: (eventId: number, venue_id: number, day: number, start_minute: number) =>
    request<any>(`/api/schedule/events/${eventId}/move`, {
      method: 'POST',
      body: JSON.stringify({ venue_id, day, start_minute }),
    }),
  getRevisions: () => request<any[]>('/api/schedule/revisions'),
  getRevision: (id: number) => request<any>(`/api/schedule/revisions/${id}`),
  compareRevisions: (revA: number, revB: number) =>
    request<any>(`/api/schedule/compare?rev_a=${revA}&rev_b=${revB}`),
  resetFestival: () => request<any>('/api/schedule/reset', { method: 'POST' }),

  // Incident Management (Crisis)
  getDisruptions: () => request<any[]>('/api/crisis/disruptions'),
  submitDisruption: (payload: any) =>
    request<any>('/api/crisis/disruptions', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  runDemoStep: (step: 1 | 2 | 3) =>
    request<any>(`/api/crisis/demo-step/${step}`, { method: 'POST' }),
  runExactDemoCase: () =>
    request<any>('/api/crisis/exact-demo-case', { method: 'POST' }),

  // Simulation Lab
  runSimulation: (scenario_type: string, params: Record<string, any>) =>
    request<any>('/api/simulation/run', {
      method: 'POST',
      body: JSON.stringify({ scenario_type, params }),
    }),
  applySimulation: (scenario_type: string, params: Record<string, any>, confirm: boolean) =>
    request<any>('/api/simulation/apply', {
      method: 'POST',
      body: JSON.stringify({ scenario_type, params, confirm }),
    }),

  // AI Operations Assistant & Personal Encrypted Credentials
  getAIStatus: () => request<any>('/api/ai/status'),
  getAIHealth: () => request<any>('/api/ai/health'),
  getAIModels: () => request<{ models: string[]; active_model: string }>('/api/ai/models'),
  getAICredentials: () => request<any>('/api/ai/credentials'),
  saveAICredentials: (payload: { api_key?: string; base_url?: string; model_name: string }) =>
    request<any>('/api/ai/credentials', { method: 'PUT', body: JSON.stringify(payload) }),
  testAICredentials: () => request<any>('/api/ai/credentials/test', { method: 'POST' }),
  removeAICredentials: () => request<any>('/api/ai/credentials', { method: 'DELETE' }),
  classifyDisruption: (description: string) =>
    request<any>('/api/ai/classify', { method: 'POST', body: JSON.stringify({ description }) }),
  askAI: (question: string) =>
    request<any>('/api/ai/ask', { method: 'POST', body: JSON.stringify({ question }) }),

  // Rules & Policies
  getRules: (category = 'all') => request<any>(`/api/rules?category=${encodeURIComponent(category)}`),
  createRule: (payload: any) => request<any>('/api/rules', { method: 'POST', body: JSON.stringify(payload) }),
  updateRule: (id: number, payload: any) => request<any>(`/api/rules/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  deleteRule: (id: number) => request<any>(`/api/rules/${id}`, { method: 'DELETE' }),
  acknowledgeRules: (category = 'volunteer') => request<any>('/api/rules/acknowledge', { method: 'POST', body: JSON.stringify({ category }) }),

  // Reports & Audit Trail
  getReport: () => request<any>('/api/reports'),
  getAuditLogs: (limit = 100) => request<any[]>(`/api/audit?limit=${limit}`),

  // Settings
  getSettings: () => request<any>('/api/settings'),
  updateSettings: (payload: any) =>
    request<any>('/api/settings', { method: 'PATCH', body: JSON.stringify(payload) }),
}

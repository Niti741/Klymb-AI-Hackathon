import React, { useEffect, useState } from 'react'
import { NavLink, useNavigate } from 'react-router-dom'
import {
  LayoutDashboard,
  CalendarRange,
  CalendarCheck,
  Building2,
  Users,
  Wallet,
  ShieldAlert,
  FlaskConical,
  BarChart3,
  Settings,
  HelpCircle,
  Menu,
  X,
  ChevronLeft,
  ChevronRight,
  LogOut,
  LogIn,
  Sparkles,
  Send,
  LifeBuoy,
  BookOpen,
  UserCheck,
} from 'lucide-react'
import { cn, statusBadgeClasses } from '@/utils/format'
import { useAuth } from '@/context/AuthContext'
import { Badge, Button, Modal } from '@/components/ui/common'
import { AuthModal } from '@/components/AuthModal'
import { GlobalSearchBar } from '@/components/GlobalSearchBar'
import { NotificationCenter } from '@/components/NotificationCenter'
import { api } from '@/services/api'

const ORGANIZER_NAV = [
  { to: '/', label: 'Overview', icon: LayoutDashboard },
  { to: '/schedule', label: 'Resource Allocation Timeline', icon: CalendarRange },
  { to: '/events', label: 'Events', icon: CalendarCheck },
  { to: '/venues', label: 'Venue Operations', icon: Building2 },
  { to: '/volunteers', label: 'Workforce Management', icon: Users },
  { to: '/budget', label: 'Financial Overview', icon: Wallet },
  { to: '/crisis', label: 'Incident Management', icon: ShieldAlert },
  { to: '/simulation', label: 'Simulation Lab', icon: FlaskConical },
  { to: '/rules', label: 'Policies & Guidelines', icon: BookOpen },
  { to: '/reports', label: 'Reports & Audit Trail', icon: BarChart3 },
  { to: '/settings', label: 'Settings', icon: Settings },
]

const VOLUNTEER_NAV = [
  { to: '/volunteer-portal', label: 'Volunteer Portal', icon: UserCheck },
  { to: '/rules', label: 'Policies & Guidelines', icon: BookOpen },
]

export const DashboardLayout: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user, logout, dataVersion, isVolunteer, isDemoWorkspace } = useAuth()
  const navigate = useNavigate()
  const [collapsed, setCollapsed] = useState(false)
  const [mobileOpen, setMobileOpen] = useState(false)
  const [authOpen, setAuthOpen] = useState(false)
  const [helpOpen, setHelpOpen] = useState(false)
  const [festivalMeta, setFestivalMeta] = useState({
    name: "AURA '26 Tech & Cultural Fest",
    status: 'Live',
    revCode: 'REV-001',
    isDemo: true,
    aiConfigured: false,
    aiModel: 'nvidia/nemotron-3.5-lightning-30b-a3b',
  })
  const [aiQuestion, setAiQuestion] = useState('')
  const [aiChat, setAiChat] = useState<{ role: 'user' | 'assistant'; text: string; source?: string; status?: string }[]>([])
  const [aiLoading, setAiLoading] = useState(false)

  useEffect(() => {
    if (isVolunteer) {
      api
        .getVolunteerPortal()
        .then((p) =>
          setFestivalMeta((m) => ({
            ...m,
            name: p.festival_name || m.name,
            status: 'Volunteer',
            isDemo: Boolean(user?.festival?.is_demo),
          }))
        )
        .catch(() => {})
      return
    }
    api
      .getDashboard()
      .then((d) => {
        setFestivalMeta({
          name: d.festival.name,
          status: d.festival.status,
          revCode: d.festival.current_revision_code || '—',
          isDemo: Boolean(d.festival.is_demo),
          aiConfigured: Boolean(d.ai_status?.configured),
          aiModel: d.ai_status?.model || 'nvidia/nemotron-3.5-lightning-30b-a3b',
        })
      })
      .catch(() => {})
  }, [dataVersion, isVolunteer, user])

  const handleAskAI = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!aiQuestion.trim()) return
    const q = aiQuestion.trim()
    setAiQuestion('')
    setAiChat((prev) => [...prev, { role: 'user', text: q }])
    setAiLoading(true)
    try {
      const res = await api.askAI(q)
      setAiChat((prev) => [
        ...prev,
        { role: 'assistant', text: res.answer, source: res.source, status: res.connection_status },
      ])
    } catch (err: any) {
      setAiChat((prev) => [...prev, { role: 'assistant', text: err.message || 'Could not reach AI Operations Assistant.' }])
    } finally {
      setAiLoading(false)
    }
  }

  const navItems = isVolunteer ? VOLUNTEER_NAV : ORGANIZER_NAV

  const sidebarContent = (isMobile = false) => (
    <div className="flex flex-col h-full bg-white border-r border-[#E2E8F0]">
      <div className="h-16 px-4 flex items-center justify-between border-b border-[#E2E8F0] shrink-0">
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="h-8 w-8 rounded-lg bg-[#2563EB] flex items-center justify-center shrink-0 text-white shadow-xs">
            <LifeBuoy className="h-4 w-4" />
          </div>
          {(!collapsed || isMobile) && (
            <div className="min-w-0">
              <div className="text-sm font-bold text-[#172033] leading-tight tracking-tight truncate">FestRescue AI</div>
              <div className="text-[11px] text-[#64748B] truncate">{isVolunteer ? 'Volunteer Portal' : 'Operations Platform'}</div>
            </div>
          )}
        </div>
        {isMobile ? (
          <button onClick={() => setMobileOpen(false)} className="p-1 rounded-lg hover:bg-[#F1F5F9] text-[#64748B]" aria-label="Close navigation">
            <X className="h-4 w-4" />
          </button>
        ) : (
          <button
            onClick={() => setCollapsed((c) => !c)}
            className="p-1 rounded-lg hover:bg-[#F1F5F9] text-[#64748B] cursor-pointer hidden lg:flex"
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          >
            {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          </button>
        )}
      </div>

      <nav className="flex-1 overflow-y-auto px-2.5 py-3 space-y-0.5">
        {navItems.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            end={to === '/'}
            onClick={() => isMobile && setMobileOpen(false)}
            className={({ isActive }) =>
              cn(
                'flex items-center gap-2.5 px-3 py-2 rounded-lg text-xs font-medium transition-colors',
                isActive
                  ? 'bg-[#EFF6FF] text-[#2563EB]'
                  : 'text-[#475569] hover:bg-[#F8FAFC] hover:text-[#172033]',
                collapsed && !isMobile && 'justify-center px-2'
              )
            }
            title={collapsed && !isMobile ? label : undefined}
          >
            <Icon className="h-4 w-4 shrink-0" />
            {(!collapsed || isMobile) && <span className="truncate">{label}</span>}
          </NavLink>
        ))}
      </nav>

      {(!collapsed || isMobile) && (
        <div className="p-3 border-t border-[#E2E8F0] shrink-0 space-y-2">
          <div className="rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] p-2.5 text-[11px]">
            <div className="flex items-center justify-between text-[#64748B]">
              <span>AI Operations</span>
              <span className={festivalMeta.aiConfigured ? 'text-[#16A34A] font-semibold' : 'text-[#F59E0B] font-semibold'}>
                {festivalMeta.aiConfigured ? 'Connected' : 'Fallback'}
              </span>
            </div>
            {!isVolunteer && (
              <div className="text-[#64748B] mt-1">
                Engine: <span className="font-semibold text-[#172033]">OR-Tools CP-SAT</span>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )

  return (
    <div className="min-h-screen flex bg-[#F8FAFC] text-[#172033]">
      <aside className={cn('hidden lg:block shrink-0 transition-all duration-200 sticky top-0 h-screen', collapsed ? 'w-[68px]' : 'w-64')}>
        {sidebarContent(false)}
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="w-64 h-full shadow-xl">{sidebarContent(true)}</div>
          <div className="flex-1 bg-slate-900/25" onClick={() => setMobileOpen(false)} />
        </div>
      )}

      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-16 bg-white border-b border-[#E2E8F0] sticky top-0 z-30 px-4 lg:px-6 flex items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0 shrink">
            <button
              onClick={() => setMobileOpen(true)}
              className="lg:hidden p-1.5 rounded-lg border border-[#E2E8F0] text-[#475569] hover:bg-[#F8FAFC]"
              aria-label="Open menu"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div className="flex items-center gap-2 min-w-0">
              <h1 className="text-sm sm:text-base font-semibold text-[#172033] truncate max-w-[210px] xl:max-w-xs">{festivalMeta.name}</h1>
              {isDemoWorkspace && !isVolunteer && (
                <Badge className="bg-[#FFFBEB] text-[#B45309] border-[#FDE68A] hidden sm:inline-flex">Demo Data</Badge>
              )}
              <Badge className={statusBadgeClasses(festivalMeta.status)}>{festivalMeta.status}</Badge>
            </div>
          </div>

          <div className="hidden md:flex flex-1 justify-center px-2">
            <GlobalSearchBar />
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <NotificationCenter />

            <button
              onClick={() => setHelpOpen(true)}
              className="h-8 px-2.5 rounded-lg border border-[#E2E8F0] bg-white hover:bg-[#F8FAFC] flex items-center gap-1.5 text-xs font-medium text-[#2563EB] cursor-pointer"
              aria-label="AI Operations Assistant"
              title="Open AI Operations Assistant"
            >
              <Sparkles className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">AI Assistant</span>
            </button>

            <button
              onClick={() => navigate('/rules')}
              className="h-8 w-8 rounded-lg border border-[#E2E8F0] bg-white hover:bg-[#F8FAFC] hidden sm:flex items-center justify-center text-[#475569] cursor-pointer"
              aria-label="Policies and Guidelines"
              title="Policies & Guidelines"
            >
              <HelpCircle className="h-4 w-4" />
            </button>

            {user ? (
              <div className="flex items-center gap-2 pl-2 border-l border-[#E2E8F0]">
                <div className="hidden sm:block text-right leading-tight">
                  <div className="text-xs font-semibold text-[#172033] truncate max-w-[130px]">{user.full_name}</div>
                  <div className="text-[11px] text-[#64748B] capitalize">{user.role.replaceAll('_', ' ')}</div>
                </div>
                <Button variant="outline" size="sm" onClick={() => { logout(); navigate('/') }} title="Sign out">
                  <LogOut className="h-3.5 w-3.5" />
                  <span className="hidden sm:inline">Sign Out</span>
                </Button>
              </div>
            ) : (
              <Button variant="primary" size="sm" onClick={() => setAuthOpen(true)}>
                <LogIn className="h-3.5 w-3.5" />
                Sign In
              </Button>
            )}
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-6 max-w-[1440px] w-full mx-auto">{children}</main>
      </div>

      <AuthModal
        open={authOpen}
        onClose={() => setAuthOpen(false)}
        onAuthenticated={(u) => {
          if (u.needs_onboarding) navigate('/onboarding')
          else if (u.role === 'volunteer') navigate('/volunteer-portal')
          else navigate('/')
        }}
      />

      {/* AI Operations Assistant Modal */}
      <Modal
        open={helpOpen}
        onClose={() => setHelpOpen(false)}
        title="AI Operations Assistant"
        subtitle={
          festivalMeta.aiConfigured
            ? `Live NVIDIA NIM (${festivalMeta.aiModel}) · Grounded in verified live data`
            : 'Deterministic fallback mode active · Scheduling Engine remains fully operational'
        }
        maxWidth="max-w-xl"
      >
        <div className="space-y-3">
          <div className="flex flex-wrap gap-1.5">
            {(isVolunteer
              ? ['What are my assigned shifts?', 'Where should I report?']
              : [
                  'How much budget remains?',
                  'Which events are affected by venue closures?',
                  'Which volunteers are unassigned?',
                  'Can we accommodate another 200 attendees?',
                ]
            ).map((q) => (
              <button
                key={q}
                type="button"
                onClick={() => setAiQuestion(q)}
                className="text-[11px] px-2.5 py-1 rounded-full bg-[#EFF6FF] text-[#2563EB] hover:bg-[#DBEAFE] border border-[#BFDBFE] cursor-pointer"
              >
                {q}
              </button>
            ))}
          </div>

          <div className="border border-[#E2E8F0] rounded-lg p-3 h-60 overflow-y-auto space-y-2.5 bg-[#F8FAFC]">
            {aiChat.length === 0 ? (
              <div className="text-xs text-[#64748B] text-center py-10">
                Ask any operational question. Answers are grounded strictly in live authorized festival records.
              </div>
            ) : (
              aiChat.map((m, i) => (
                <div
                  key={i}
                  className={cn(
                    'rounded-lg px-3 py-2 text-xs leading-relaxed whitespace-pre-wrap',
                    m.role === 'user'
                      ? 'bg-[#2563EB] text-white ml-10'
                      : 'bg-white border border-[#E2E8F0] text-[#172033] mr-4'
                  )}
                >
                  <div>{m.text}</div>
                  {m.source && (
                    <div className="text-[10px] text-[#64748B] mt-1">
                      Source: {m.source === 'nvidia_nim' ? 'NVIDIA NIM AI (Live)' : 'Deterministic Fallback'}
                    </div>
                  )}
                </div>
              ))
            )}
          </div>

          <form onSubmit={handleAskAI} className="flex gap-2">
            <input
              value={aiQuestion}
              onChange={(e) => setAiQuestion(e.target.value)}
              placeholder="Ask the AI Operations Assistant..."
              className="flex-1 h-9 px-3 rounded-lg border border-[#E2E8F0] text-xs focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20 focus:border-[#2563EB]"
            />
            <Button type="submit" size="sm" loading={aiLoading}>
              <Send className="h-3.5 w-3.5" /> Ask
            </Button>
          </form>
        </div>
      </Modal>
    </div>
  )
}

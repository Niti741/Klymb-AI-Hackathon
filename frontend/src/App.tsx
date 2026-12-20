import { BrowserRouter, Navigate, Route, Routes, useNavigate } from 'react-router-dom'
import { AuthProvider, useAuth } from '@/context/AuthContext'
import { DashboardLayout } from '@/layouts/DashboardLayout'
import { OverviewPage } from '@/pages/OverviewPage'
import { SchedulePage } from '@/pages/SchedulePage'
import { EventsPage } from '@/pages/EventsPage'
import { VenuesPage } from '@/pages/VenuesPage'
import { VolunteersPage } from '@/pages/VolunteersPage'
import { BudgetPage } from '@/pages/BudgetPage'
import { CrisisPage } from '@/pages/CrisisPage'
import { SimulationPage } from '@/pages/SimulationPage'
import { ReportsPage } from '@/pages/ReportsPage'
import { SettingsPage } from '@/pages/SettingsPage'
import { RulesPage } from '@/pages/RulesPage'
import { VolunteerPortalPage } from '@/pages/VolunteerPortalPage'
import { OnboardingWizard } from '@/components/OnboardingWizard'

function AppRoutes() {
  const { user, isVolunteer } = useAuth()
  const navigate = useNavigate()

  if (user?.needs_onboarding) {
    return (
      <Routes>
        <Route path="*" element={<OnboardingWizard onDone={() => navigate('/')} />} />
      </Routes>
    )
  }

  if (isVolunteer) {
    return (
      <Routes>
        <Route path="/volunteer-portal" element={<VolunteerPortalPage />} />
        <Route path="/rules" element={<RulesPage />} />
        <Route path="*" element={<Navigate to="/volunteer-portal" replace />} />
      </Routes>
    )
  }

  return (
    <Routes>
      <Route path="/" element={<OverviewPage />} />
      <Route path="/schedule" element={<SchedulePage />} />
      <Route path="/events" element={<EventsPage />} />
      <Route path="/venues" element={<VenuesPage />} />
      <Route path="/volunteers" element={<VolunteersPage />} />
      <Route path="/budget" element={<BudgetPage />} />
      <Route path="/crisis" element={<CrisisPage />} />
      <Route path="/simulation" element={<SimulationPage />} />
      <Route path="/rules" element={<RulesPage />} />
      <Route path="/reports" element={<ReportsPage />} />
      <Route path="/settings" element={<SettingsPage />} />
      <Route path="/volunteer-portal" element={<VolunteerPortalPage />} />
      <Route path="/onboarding" element={<OnboardingWizard onDone={() => navigate('/')} />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}

export function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <DashboardLayout>
          <AppRoutes />
        </DashboardLayout>
      </BrowserRouter>
    </AuthProvider>
  )
}

export default App

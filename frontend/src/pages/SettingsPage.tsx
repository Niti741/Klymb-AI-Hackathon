import React, { useCallback, useEffect, useState } from 'react'
import {
  Settings,
  Cpu,
  Sparkles,
  CheckCircle2,
  RotateCcw,
  ShieldCheck,
  User as UserIcon,
  KeyRound,
  Trash2,
  Activity,
} from 'lucide-react'
import { api } from '@/services/api'
import { useAuth } from '@/context/AuthContext'
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  ConfirmModal,
  InputField,
  LoadingState,
  SelectField,
} from '@/components/ui/common'

const STATUS_BADGE: Record<string, { label: string; cls: string }> = {
  connected: { label: 'Connected', cls: 'bg-[#F0FDF4] text-[#15803D] border-[#BBF7D0]' },
  not_configured: { label: 'Not Configured', cls: 'bg-[#F1F5F9] text-[#475569] border-[#E2E8F0]' },
  using_system_default: { label: 'Using System Default', cls: 'bg-[#EFF6FF] text-[#2563EB] border-[#BFDBFE]' },
  auth_failed: { label: 'Authentication Failed', cls: 'bg-[#FEF2F2] text-[#B91C1C] border-[#FECACA]' },
  rate_limited: { label: 'Rate Limited', cls: 'bg-[#FFFBEB] text-[#B45309] border-[#FDE68A]' },
  service_unavailable: { label: 'Service Unavailable', cls: 'bg-[#FEF2F2] text-[#B91C1C] border-[#FECACA]' },
  timeout: { label: 'Request Timeout', cls: 'bg-[#FFFBEB] text-[#B45309] border-[#FDE68A]' },
}

export const SettingsPage: React.FC = () => {
  const { user, dataVersion, bumpDataVersion, isAdmin, canEdit, refreshUser, notify } = useAuth()
  const [tab, setTab] = useState<'ai' | 'profile' | 'system'>('ai')
  const [info, setInfo] = useState<any | null>(null)
  const [creds, setCreds] = useState<any | null>(null)
  const [aiHealth, setAiHealth] = useState<any | null>(null)
  const [models, setModels] = useState<string[]>([])
  const [apiKeyInput, setApiKeyInput] = useState('')
  const [modelName, setModelName] = useState('nvidia/nemotron-3.5-lightning-30b-a3b')
  const [baseUrl, setBaseUrl] = useState('https://integrate.api.nvidia.com/v1')
  const [testingAI, setTestingAI] = useState(false)
  const [savingAI, setSavingAI] = useState(false)
  const [removeKeyConfirm, setRemoveKeyConfirm] = useState(false)

  const [name, setName] = useState('')
  const [tagline, setTagline] = useState('')
  const [attendees, setAttendees] = useState(5000)
  const [resetOpen, setResetOpen] = useState(false)

  const [profile, setProfile] = useState({
    full_name: user?.full_name || '',
    phone: user?.phone || '',
    organization: user?.organization || '',
    avatar_url: user?.avatar_url || '',
  })
  const [pwForm, setPwForm] = useState({ current: '', next: '' })
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const [settingsRes, modelsRes, healthRes] = await Promise.all([
        api.getSettings(),
        api.getAIModels().catch(() => ({ models: ['nvidia/nemotron-3.5-lightning-30b-a3b'], active_model: 'nvidia/nemotron-3.5-lightning-30b-a3b' })),
        api.getAIHealth().catch(() => null),
      ])
      setInfo(settingsRes)
      setName(settingsRes.festival.name)
      setTagline(settingsRes.festival.tagline || '')
      setAttendees(settingsRes.festival.total_attendees)
      setModels(modelsRes.models || [])
      setAiHealth(healthRes)
      if (user) {
        setProfile({
          full_name: user.full_name || '',
          phone: user.phone || '',
          organization: user.organization || '',
          avatar_url: user.avatar_url || '',
        })
        const c = await api.getAICredentials().catch(() => null)
        if (c) {
          setCreds(c)
          setModelName(c.model_name || modelsRes.active_model)
          setBaseUrl(c.base_url || 'https://integrate.api.nvidia.com/v1')
        }
      }
    } catch (e: any) {
      notify(e.message, 'error')
    } finally {
      setLoading(false)
    }
  }, [user, notify])

  useEffect(() => {
    load()
  }, [dataVersion, load])

  const handleTestAI = async () => {
    setTestingAI(true)
    try {
      const res = user ? await api.testAICredentials() : await api.getAIHealth()
      setAiHealth(res)
      notify(res.message, res.status === 'connected' ? 'success' : 'error')
      if (user) {
        const c = await api.getAICredentials().catch(() => null)
        if (c) setCreds(c)
      }
    } catch (err: any) {
      notify(err.message || 'AI health check failed.', 'error')
    } finally {
      setTestingAI(false)
    }
  }

  const handleSaveAI = async (e: React.FormEvent) => {
    e.preventDefault()
    setSavingAI(true)
    try {
      const res = await api.saveAICredentials({
        api_key: apiKeyInput.trim() || undefined,
        base_url: baseUrl.trim(),
        model_name: modelName,
      })
      setApiKeyInput('')
      setAiHealth(res.test_result)
      notify(
        res.connection_status === 'connected'
          ? 'Encrypted API key verified and activated!'
          : `Key saved (${res.connection_status}). Check connection details.`,
        res.connection_status === 'connected' ? 'success' : 'info'
      )
      await load()
      bumpDataVersion()
    } catch (err: any) {
      notify(err.message || 'Could not save credential.', 'error')
    } finally {
      setSavingAI(false)
    }
  }

  const handleRemoveKey = async () => {
    setSavingAI(true)
    try {
      await api.removeAICredentials()
      setRemoveKeyConfirm(false)
      setApiKeyInput('')
      notify('Personal NVIDIA API key cleared from encrypted storage.', 'info')
      await load()
      bumpDataVersion()
    } catch (err: any) {
      notify(err.message || 'Could not remove credential.', 'error')
    } finally {
      setSavingAI(false)
    }
  }

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault()
    setSaving(true)
    try {
      await api.updateProfile(profile)
      await refreshUser()
      notify('Profile updated successfully.', 'success')
    } catch (err: any) {
      notify(err.message, 'error')
    } finally {
      setSaving(false)
    }
  }

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault()
    setSaving(true)
    try {
      await api.changePassword(pwForm.current, pwForm.next)
      await refreshUser()
      setPwForm({ current: '', next: '' })
      notify('Password updated securely.', 'success')
    } catch (err: any) {
      notify(err.message, 'error')
    } finally {
      setSaving(false)
    }
  }

  const handleSaveSettings = async (e: React.FormEvent) => {
    e.preventDefault()
    setSaving(true)
    try {
      await api.updateSettings({ name, tagline, total_attendees: Number(attendees) })
      notify('Festival settings updated.', 'success')
      bumpDataVersion()
    } catch (err: any) {
      notify(err.message || 'Super Admin permissions required.', 'error')
    } finally {
      setSaving(false)
    }
  }

  const handleReset = async () => {
    setSaving(true)
    try {
      await api.resetFestival()
      setResetOpen(false)
      notify('Demo festival reset to clean initial baseline.', 'success')
      bumpDataVersion()
    } catch (err: any) {
      notify(err.message || 'Super Admin permissions required.', 'error')
    } finally {
      setSaving(false)
    }
  }

  if (loading || !info) return <LoadingState label="Loading settings & AI diagnostics..." />

  const statusKey = aiHealth?.status || creds?.connection_status || (info.ai.configured ? 'using_system_default' : 'not_configured')
  const badge = STATUS_BADGE[statusKey] || STATUS_BADGE.not_configured

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h2 className="text-xl font-bold text-[#172033] tracking-tight flex items-center gap-2">
          <Settings className="h-5 w-5 text-[#2563EB]" /> Settings & AI Integrations
        </h2>
        <p className="text-sm text-[#64748B]">
          Manage your profile, personal encrypted NVIDIA NIM API key, and Scheduling Engine configuration.
        </p>
      </div>

      <div className="flex flex-wrap gap-1.5 border-b border-[#E2E8F0] pb-2">
        {[
          { id: 'ai' as const, label: 'AI Integrations', icon: Sparkles },
          { id: 'profile' as const, label: 'Profile & Security', icon: UserIcon },
          { id: 'system' as const, label: 'Festival & Engine', icon: Cpu },
        ].map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            onClick={() => setTab(id)}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium cursor-pointer transition-colors ${
              tab === id ? 'bg-[#EFF6FF] text-[#2563EB]' : 'text-[#64748B] hover:bg-[#F1F5F9]'
            }`}
          >
            <Icon className="h-3.5 w-3.5" /> {label}
          </button>
        ))}
      </div>

      {tab === 'ai' && (
        <div className="space-y-4">
          <Card className="p-5 space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
              <div>
                <h3 className="text-sm font-semibold text-[#172033] flex items-center gap-1.5">
                  <Activity className="h-4 w-4 text-[#2563EB]" /> Live NVIDIA NIM Connection Status
                </h3>
                <p className="text-xs text-[#64748B]">
                  Credentials are encrypted server-side with Fernet authenticated encryption and never returned in full.
                </p>
              </div>
              <div className="flex items-center gap-2">
                <Badge className={badge.cls}>{badge.label}</Badge>
                <Button variant="outline" size="sm" onClick={handleTestAI} loading={testingAI}>
                  Test Connection
                </Button>
              </div>
            </div>

            {aiHealth && (
              <AlertBanner
                type={aiHealth.status === 'connected' ? 'success' : aiHealth.status === 'not_configured' ? 'info' : 'warning'}
                message={aiHealth.message}
              />
            )}

            <div className="grid grid-cols-1 sm:grid-cols-4 gap-3 text-xs">
              <div className="p-3 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0]">
                <div className="text-[#64748B]">Stored Key</div>
                <div className="font-mono font-semibold text-[#172033] mt-0.5 truncate">
                  {creds?.masked_key || info.ai.masked_key || 'Not set'}
                </div>
              </div>
              <div className="p-3 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0]">
                <div className="text-[#64748B]">Credential Source</div>
                <div className="font-semibold text-[#172033] mt-0.5 capitalize">
                  {creds?.has_personal_key ? 'Personal Encrypted' : info.ai.configured ? 'System Fallback' : 'None'}
                </div>
              </div>
              <div className="p-3 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0]">
                <div className="text-[#64748B]">Latency</div>
                <div className="font-semibold text-[#172033] mt-0.5">
                  {aiHealth?.latency_ms != null ? `${aiHealth.latency_ms} ms` : '—'}
                </div>
              </div>
              <div className="p-3 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0]">
                <div className="text-[#64748B]">Last Connected</div>
                <div className="font-semibold text-[#172033] mt-0.5">
                  {creds?.last_connected_at
                    ? new Date(creds.last_connected_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
                    : aiHealth?.status === 'connected'
                    ? 'Just now'
                    : '—'}
                </div>
              </div>
            </div>
          </Card>

          <Card className="p-5 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-[#172033] flex items-center gap-1.5">
                <KeyRound className="h-4 w-4 text-[#2563EB]" /> Personal NVIDIA API Key
              </h3>
              <span className="text-[11px] text-[#16A34A] font-medium inline-flex items-center gap-1">
                <ShieldCheck className="h-3.5 w-3.5" /> Server-Side Encrypted Only
              </span>
            </div>

            {!user || !canEdit ? (
              <AlertBanner
                type="info"
                message="Sign in as a Festival Organizer or Super Admin to store your own encrypted NVIDIA API key. No key is required to use scheduling or Incident Management."
              />
            ) : (
              <form onSubmit={handleSaveAI} className="space-y-3">
                <InputField
                  label={creds?.has_personal_key ? 'Update API Key (leave blank to keep current)' : 'NVIDIA API Key'}
                  type="password"
                  value={apiKeyInput}
                  onChange={(e) => setApiKeyInput(e.target.value)}
                  placeholder="nvapi-..."
                />
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <SelectField label="Model" value={modelName} onChange={(e) => setModelName(e.target.value)}>
                    {(models.length > 0 ? models : [modelName]).map((m) => (
                      <option key={m} value={m}>{m}</option>
                    ))}
                  </SelectField>
                  <InputField label="HTTPS Base URL" value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} required />
                </div>
                <div className="flex flex-wrap items-center justify-between gap-2 pt-2">
                  {creds?.has_personal_key ? (
                    <Button type="button" variant="outline" size="sm" onClick={() => setRemoveKeyConfirm(true)}>
                      <Trash2 className="h-3.5 w-3.5 text-[#DC2626]" /> Remove Personal Key
                    </Button>
                  ) : <span />}
                  <Button type="submit" variant="primary" size="sm" loading={savingAI}>
                    Validate & Save Encrypted Key
                  </Button>
                </div>
              </form>
            )}
          </Card>
        </div>
      )}

      {tab === 'profile' && (
        <div className="space-y-4">
          {!user ? (
            <AlertBanner type="info" message="Sign in to customize your profile and update your password." />
          ) : (
            <>
              <Card className="p-5 space-y-4">
                <h3 className="text-sm font-semibold text-[#172033]">Organizer Profile</h3>
                <form onSubmit={handleSaveProfile} className="space-y-3">
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <InputField label="Full Name" value={profile.full_name} onChange={(e) => setProfile({ ...profile, full_name: e.target.value })} required />
                    <InputField label="Email (read-only)" value={user.email} disabled />
                    <InputField label="Phone Number" value={profile.phone} onChange={(e) => setProfile({ ...profile, phone: e.target.value })} placeholder="+91 98..." />
                    <InputField label="Organization / College" value={profile.organization} onChange={(e) => setProfile({ ...profile, organization: e.target.value })} />
                  </div>
                  <InputField label="Profile Picture URL (optional)" value={profile.avatar_url} onChange={(e) => setProfile({ ...profile, avatar_url: e.target.value })} placeholder="https://..." />
                  <div className="flex justify-end">
                    <Button type="submit" size="sm" loading={saving}>Save Profile</Button>
                  </div>
                </form>
              </Card>

              <Card className="p-5 space-y-4">
                <h3 className="text-sm font-semibold text-[#172033]">Change Password</h3>
                <form onSubmit={handleChangePassword} className="grid grid-cols-1 sm:grid-cols-3 gap-3 items-end">
                  <InputField label="Current Password" type="password" value={pwForm.current} onChange={(e) => setPwForm({ ...pwForm, current: e.target.value })} required />
                  <InputField label="New Password (min 8 chars)" type="password" minLength={8} value={pwForm.next} onChange={(e) => setPwForm({ ...pwForm, next: e.target.value })} required />
                  <Button type="submit" variant="secondary" size="sm" loading={saving}>Update Password</Button>
                </form>
              </Card>
            </>
          )}
        </div>
      )}

      {tab === 'system' && (
        <div className="space-y-4">
          <Card className="p-5 space-y-4">
            <h3 className="text-sm font-semibold text-[#172033]">General Festival Configuration</h3>
            <form onSubmit={handleSaveSettings} className="space-y-3">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <InputField label="Festival Name" value={name} onChange={(e) => setName(e.target.value)} disabled={!isAdmin} required />
                <InputField label="Expected Total Attendees" type="number" min={100} value={attendees} onChange={(e) => setAttendees(Number(e.target.value))} disabled={!isAdmin} required />
              </div>
              <InputField label="Tagline" value={tagline} onChange={(e) => setTagline(e.target.value)} disabled={!isAdmin} />
              <div className="flex items-center justify-between pt-1">
                {!isAdmin ? (
                  <span className="text-xs text-[#64748B]">Super Admin permissions required for general settings or demo reset.</span>
                ) : <span />}
                <Button type="submit" size="sm" disabled={!isAdmin} loading={saving}>Save Settings</Button>
              </div>
            </form>
          </Card>

          <Card className="p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-[#172033] flex items-center gap-1.5">
                <Cpu className="h-4 w-4 text-[#2563EB]" /> Scheduling Engine: {info.optimizer.engine}
              </h3>
              <Badge className="bg-[#EFF6FF] text-[#2563EB] border-[#BFDBFE]">Hard Constraints Active</Badge>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs">
              {info.optimizer.hard_constraints.map((c: string) => (
                <div key={c} className="flex items-center gap-2 text-[#475569]">
                  <CheckCircle2 className="h-3.5 w-3.5 text-[#16A34A] shrink-0" />
                  <span>{c}</span>
                </div>
              ))}
            </div>
          </Card>

          {isAdmin && (
            <Card className="p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-[#FECACA]">
              <div>
                <h3 className="text-sm font-semibold text-[#DC2626]">Reset Demo Workspace</h3>
                <p className="text-xs text-[#64748B]">
                  Restores AURA &apos;26 demo baseline (₹5,00,000, 30 events, 10 open venues, 50 volunteers).
                </p>
              </div>
              <Button variant="danger" size="sm" onClick={() => setResetOpen(true)}>
                <RotateCcw className="h-3.5 w-3.5" /> Reset Baseline
              </Button>
            </Card>
          )}
        </div>
      )}

      <ConfirmModal
        open={resetOpen}
        onClose={() => setResetOpen(false)}
        onConfirm={handleReset}
        loading={saving}
        danger
        title="Confirm Demo Reset?"
        description="This clears all crisis disruptions, schedule revisions, and transaction adjustments inside the demo workspace."
        confirmLabel="Confirm Reset"
      />

      <ConfirmModal
        open={removeKeyConfirm}
        onClose={() => setRemoveKeyConfirm(false)}
        onConfirm={handleRemoveKey}
        loading={savingAI}
        danger
        title="Remove Personal API Key?"
        description="Your encrypted NVIDIA API key will be permanently cleared from the database. FestRescue AI will fall back cleanly to system configuration or deterministic explanations."
        confirmLabel="Remove Key"
      />
    </div>
  )
}

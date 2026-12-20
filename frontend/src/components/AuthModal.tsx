import React, { useState } from 'react'
import { Button, InputField, Modal, AlertBanner } from '@/components/ui/common'
import { useAuth } from '@/context/AuthContext'
import { api } from '@/services/api'
import { ShieldCheck, Compass } from 'lucide-react'

export const AuthModal: React.FC<{ open: boolean; onClose: () => void; onAuthenticated?: (u: any) => void }> = ({
  open,
  onClose,
  onAuthenticated,
}) => {
  const { login, register, notify } = useAuth()
  const [mode, setMode] = useState<'login' | 'register' | 'forgot' | 'reset'>('login')
  const [email, setEmail] = useState('')
  const [fullName, setFullName] = useState('')
  const [password, setPassword] = useState('')
  const [resetToken, setResetToken] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [infoMsg, setInfoMsg] = useState<string | null>(null)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    setInfoMsg(null)
    setLoading(true)
    try {
      if (mode === 'login') {
        const u = await login(email, password)
        onAuthenticated?.(u)
        onClose()
      } else if (mode === 'register') {
        const u = await register(email, fullName, password)
        onAuthenticated?.(u)
        onClose()
      } else if (mode === 'forgot') {
        const res = await api.forgotPassword(email)
        setInfoMsg(
          res.dev_reset_token
            ? `${res.message} Dev reset token: ${res.dev_reset_token}`
            : res.message
        )
        if (res.dev_reset_token) {
          setResetToken(res.dev_reset_token)
          setMode('reset')
        }
      } else if (mode === 'reset') {
        const res = await api.resetPassword(resetToken, password)
        notify(res.message, 'success')
        setMode('login')
        setPassword('')
      }
    } catch (err: any) {
      setError(err.message || 'Authentication failed.')
    } finally {
      setLoading(false)
    }
  }

  const fillDemo = (role: 'organizer' | 'admin') => {
    setMode('login')
    setError(null)
    if (role === 'organizer') {
      setEmail('organizer@festrescue.ai')
      setPassword('Organize@Fest2026!')
    } else {
      setEmail('admin@festrescue.ai')
      setPassword('Admin@Fest2026!')
    }
  }

  const titles = {
    login: 'Sign in to FestRescue AI',
    register: 'Create Organizer Account',
    forgot: 'Reset Your Password',
    reset: 'Set a New Password',
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={titles[mode]}
      subtitle="Role-based access isolates demo festivals, real organizer workspaces, and volunteer portals."
      maxWidth="max-w-md"
    >
      <div className="space-y-4">
        {error && <AlertBanner type="error" message={error} />}
        {infoMsg && <AlertBanner type="info" message={infoMsg} />}

        {mode === 'login' && (
          <div className="rounded-lg bg-[#EFF6FF] border border-[#BFDBFE] p-3 space-y-2">
            <div className="flex items-center gap-1.5 text-xs font-semibold text-[#1D4ED8]">
              <ShieldCheck className="h-3.5 w-3.5" />
              Isolated Demo Workspace Accounts
            </div>
            <div className="flex flex-wrap gap-2">
              <Button type="button" variant="outline" size="sm" onClick={() => fillDemo('organizer')}>
                Lead Organizer
              </Button>
              <Button type="button" variant="outline" size="sm" onClick={() => fillDemo('admin')}>
                Super Admin
              </Button>
              <Button type="button" variant="ghost" size="sm" onClick={onClose}>
                <Compass className="h-3.5 w-3.5" /> Explore Demo
              </Button>
            </div>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-3">
          {mode === 'register' && (
            <InputField
              label="Full Name"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="e.g. Aarav Patel"
              required
            />
          )}
          {mode !== 'reset' && (
            <InputField
              label="Email Address"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="name@college.edu"
              required
            />
          )}
          {mode === 'reset' && (
            <InputField
              label="Password Reset Token"
              value={resetToken}
              onChange={(e) => setResetToken(e.target.value)}
              placeholder="Paste reset token"
              required
            />
          )}
          {mode !== 'forgot' && (
            <InputField
              label={mode === 'reset' ? 'New Password (min 8 chars)' : 'Password'}
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter password"
              minLength={mode === 'login' ? 1 : 8}
              required
            />
          )}
          <Button type="submit" variant="primary" className="w-full" loading={loading}>
            {mode === 'login'
              ? 'Sign In'
              : mode === 'register'
              ? 'Create Account & Start Setup'
              : mode === 'forgot'
              ? 'Request Reset Token'
              : 'Update Password'}
          </Button>
        </form>

        <div className="flex flex-wrap items-center justify-between text-xs text-[#64748B] pt-1 gap-2">
          {mode === 'login' && (
            <>
              <button
                type="button"
                onClick={() => { setMode('forgot'); setError(null); setInfoMsg(null) }}
                className="text-[#64748B] hover:text-[#172033] hover:underline cursor-pointer"
              >
                Forgot password?
              </button>
              <button
                type="button"
                onClick={() => { setMode('register'); setError(null); setInfoMsg(null) }}
                className="text-[#2563EB] font-medium hover:underline cursor-pointer"
              >
                Create organizer account
              </button>
            </>
          )}
          {mode !== 'login' && (
            <button
              type="button"
              onClick={() => { setMode('login'); setError(null); setInfoMsg(null) }}
              className="text-[#2563EB] font-medium hover:underline cursor-pointer mx-auto"
            >
              Back to Sign In
            </button>
          )}
        </div>
      </div>
    </Modal>
  )
}

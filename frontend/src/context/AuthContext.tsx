import React, { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { api, clearStoredAuth, getStoredToken, getStoredUser, setStoredAuth } from '@/services/api'
import type { UserInfo } from '@/types'
import { CheckCircle2, AlertCircle, Info, X } from 'lucide-react'

interface Toast {
  id: number
  type: 'success' | 'error' | 'info'
  message: string
}

export interface AuthContextValue {
  user: UserInfo | null
  token: string | null
  authReady: boolean
  dataVersion: number
  bumpDataVersion: () => void
  refreshUser: () => Promise<void>
  login: (email: string, password: string) => Promise<UserInfo>
  register: (email: string, fullName: string, password: string) => Promise<UserInfo>
  logout: () => void
  canEdit: boolean
  isAdmin: boolean
  isVolunteer: boolean
  isDemoWorkspace: boolean
  notify: (message: string, type?: 'success' | 'error' | 'info') => void
}

const AuthContext = createContext<AuthContextValue | null>(null)

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [token, setToken] = useState<string | null>(() => getStoredToken())
  const [user, setUser] = useState<UserInfo | null>(() => getStoredUser())
  const [authReady, setAuthReady] = useState(() => !getStoredToken())
  const [dataVersion, setDataVersion] = useState(0)
  const [toasts, setToasts] = useState<Toast[]>([])

  const notify = useCallback((message: string, type: 'success' | 'error' | 'info' = 'info') => {
    const id = Date.now() + Math.floor(Math.random() * 1000)
    setToasts((prev) => [...prev, { id, type, message }])
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id))
    }, 4500)
  }, [])

  const bumpDataVersion = useCallback(() => setDataVersion((v) => v + 1), [])

  const refreshUser = useCallback(async () => {
    const t = getStoredToken()
    if (!t) return
    const u = await api.me()
    setStoredAuth(t, u)
    setUser(u)
  }, [])

  useEffect(() => {
    if (!token) return
    let active = true
    api
      .me()
      .then((u) => {
        if (!active) return
        setUser(u)
        setStoredAuth(token, u)
      })
      .catch(() => {
        if (!active) return
        clearStoredAuth()
        setToken(null)
        setUser(null)
      })
      .finally(() => {
        if (active) setAuthReady(true)
      })
    return () => {
      active = false
    }
  }, [token])

  const login = async (email: string, password: string) => {
    const res = await api.login(email, password)
    setStoredAuth(res.access_token, res.user)
    setToken(res.access_token)
    setUser(res.user)
    setDataVersion((v) => v + 1)
    notify(`Signed in as ${res.user.full_name} (${res.user.role}).`, 'success')
    return res.user
  }

  const register = async (email: string, fullName: string, password: string) => {
    const res = await api.register(email, fullName, password)
    setStoredAuth(res.access_token, res.user)
    setToken(res.access_token)
    setUser(res.user)
    setDataVersion((v) => v + 1)
    notify(`Account created for ${res.user.full_name}. Complete your festival setup!`, 'success')
    return res.user
  }

  const logout = () => {
    clearStoredAuth()
    setToken(null)
    setUser(null)
    setDataVersion((v) => v + 1)
    notify('Signed out safely. Viewing isolated Demo workspace.', 'info')
  }

  const role = (user?.role || '').toLowerCase()
  const isAdmin = role === 'admin' || role === 'super_admin'
  const isVolunteer = role === 'volunteer'
  const canEdit = isAdmin || role === 'organizer'
  const isDemoWorkspace = !user || !user.festival || Boolean(user.festival?.is_demo)

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        authReady,
        dataVersion,
        bumpDataVersion,
        refreshUser,
        login,
        register,
        logout,
        canEdit,
        isAdmin,
        isVolunteer,
        isDemoWorkspace,
        notify,
      }}
    >
      {children}
      <div className="fixed bottom-4 right-4 z-[60] flex flex-col gap-2 max-w-sm">
        {toasts.map((t) => (
          <div
            key={t.id}
            className={`flex items-start gap-2.5 rounded-xl border px-3.5 py-2.5 shadow-lg text-sm bg-white ${
              t.type === 'success'
                ? 'border-[#BBF7D0] text-[#166534]'
                : t.type === 'error'
                ? 'border-[#FECACA] text-[#991B1B]'
                : 'border-[#BFDBFE] text-[#1E40AF]'
            }`}
          >
            {t.type === 'success' ? (
              <CheckCircle2 className="h-4 w-4 shrink-0 mt-0.5 text-[#16A34A]" />
            ) : t.type === 'error' ? (
              <AlertCircle className="h-4 w-4 shrink-0 mt-0.5 text-[#DC2626]" />
            ) : (
              <Info className="h-4 w-4 shrink-0 mt-0.5 text-[#2563EB]" />
            )}
            <span className="flex-1 text-xs leading-snug font-medium">{t.message}</span>
            <button
              onClick={() => setToasts((prev) => prev.filter((x) => x.id !== t.id))}
              className="text-[#94A3B8] hover:text-[#172033] cursor-pointer"
              aria-label="Dismiss notification"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        ))}
      </div>
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}

import React, { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Bell, CheckCheck, Trash2, X, AlertTriangle, Info, AlertCircle, CheckCircle2 } from 'lucide-react'
import { api } from '@/services/api'
import { useAuth } from '@/context/AuthContext'
import type { NotificationItem } from '@/types'

export const NotificationCenter: React.FC = () => {
  const { dataVersion } = useAuth()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const [items, setItems] = useState<NotificationItem[]>([])
  const [unread, setUnread] = useState(0)
  const wrapRef = useRef<HTMLDivElement>(null)

  const refresh = useCallback(() => {
    api
      .getNotifications(false)
      .then((res) => {
        setItems(res.items || [])
        setUnread(res.unread_count || 0)
      })
      .catch(() => {})
  }, [])

  useEffect(() => {
    refresh()
  }, [dataVersion, refresh])

  useEffect(() => {
    const onDocClick = (e: MouseEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node)) {
        setOpen(false)
      }
    }
    document.addEventListener('mousedown', onDocClick)
    return () => document.removeEventListener('mousedown', onDocClick)
  }, [])

  const handleOpenItem = async (n: NotificationItem) => {
    if (!n.is_read) {
      try {
        await api.markNotificationRead(n.id)
        setItems((prev) => prev.map((x) => (x.id === n.id ? { ...x, is_read: true } : x)))
        setUnread((u) => Math.max(0, u - 1))
      } catch {
        // leave state untouched if persistence fails
      }
    }
    if (n.link_path) {
      setOpen(false)
      navigate(n.link_path)
    }
  }

  const handleMarkAll = async () => {
    try {
      await api.markAllNotificationsRead()
      setItems((prev) => prev.map((x) => ({ ...x, is_read: true })))
      setUnread(0)
    } catch {
      // ignore
    }
  }

  const handleArchive = async (e: React.MouseEvent, id: number, wasUnread: boolean) => {
    e.stopPropagation()
    try {
      await api.archiveNotification(id)
      setItems((prev) => prev.filter((x) => x.id !== id))
      if (wasUnread) setUnread((u) => Math.max(0, u - 1))
    } catch {
      // ignore
    }
  }

  const iconFor = (sev: string) => {
    if (sev === 'critical') return <AlertCircle className="h-3.5 w-3.5 text-[#DC2626] shrink-0 mt-0.5" />
    if (sev === 'warning') return <AlertTriangle className="h-3.5 w-3.5 text-[#F59E0B] shrink-0 mt-0.5" />
    if (sev === 'success') return <CheckCircle2 className="h-3.5 w-3.5 text-[#16A34A] shrink-0 mt-0.5" />
    return <Info className="h-3.5 w-3.5 text-[#2563EB] shrink-0 mt-0.5" />
  }

  return (
    <div ref={wrapRef} className="relative">
      <button
        onClick={() => {
          const next = !open
          setOpen(next)
          if (next) refresh()
        }}
        className="h-8 w-8 rounded-lg border border-[#E2E8F0] bg-white hover:bg-[#F8FAFC] flex items-center justify-center text-[#475569] relative cursor-pointer"
        aria-label="Notifications"
      >
        <Bell className="h-4 w-4" />
        {unread > 0 && (
          <span
            data-testid="unread-badge"
            className="min-w-[16px] h-4 px-1 rounded-full bg-[#DC2626] text-white text-[10px] font-bold flex items-center justify-center absolute -top-1 -right-1"
          >
            {unread > 9 ? '9+' : unread}
          </span>
        )}
      </button>

      {open && (
        <div className="absolute right-0 mt-2 w-80 sm:w-96 bg-white border border-[#E2E8F0] rounded-xl shadow-xl z-50 overflow-hidden">
          <div className="px-3.5 py-2.5 border-b border-[#E2E8F0] flex items-center justify-between gap-2">
            <span className="text-xs font-semibold text-[#172033]">
              Notifications {unread > 0 && <span className="text-[#DC2626]">({unread} unread)</span>}
            </span>
            <div className="flex items-center gap-1.5">
              {unread > 0 && (
                <button
                  onClick={handleMarkAll}
                  className="text-[11px] text-[#2563EB] hover:underline font-medium inline-flex items-center gap-1 cursor-pointer"
                >
                  <CheckCheck className="h-3.5 w-3.5" /> Mark all read
                </button>
              )}
              <button onClick={() => setOpen(false)} className="text-[#94A3B8] hover:text-[#172033] p-0.5 cursor-pointer" aria-label="Close notifications">
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>

          <div className="max-h-80 overflow-y-auto divide-y divide-[#F1F5F9]">
            {items.length === 0 ? (
              <div className="p-6 text-xs text-[#64748B] text-center">You&apos;re all caught up — no active notifications.</div>
            ) : (
              items.map((n) => (
                <div
                  key={n.id}
                  onClick={() => handleOpenItem(n)}
                  className={`p-3 flex items-start gap-2.5 cursor-pointer transition-colors hover:bg-[#F8FAFC] ${
                    !n.is_read ? 'bg-[#EFF6FF]/45' : 'bg-white'
                  }`}
                >
                  {iconFor(n.severity)}
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-1.5">
                      {!n.is_read && <span className="h-1.5 w-1.5 rounded-full bg-[#2563EB] shrink-0" />}
                      <span className={`text-xs truncate ${!n.is_read ? 'font-semibold text-[#172033]' : 'font-medium text-[#475569]'}`}>
                        {n.title}
                      </span>
                    </div>
                    <p className="text-[11px] text-[#64748B] mt-0.5 leading-snug line-clamp-2">{n.message}</p>
                    <div className="flex items-center justify-between mt-1 text-[10px] text-[#94A3B8]">
                      <span className="capitalize">{n.category.replaceAll('_', ' ')}</span>
                      <span>{n.created_at ? new Date(n.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : ''}</span>
                    </div>
                  </div>
                  <button
                    onClick={(e) => handleArchive(e, n.id, !n.is_read)}
                    className="text-[#94A3B8] hover:text-[#DC2626] p-1 cursor-pointer shrink-0"
                    title="Archive notification"
                    aria-label="Archive notification"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  )
}


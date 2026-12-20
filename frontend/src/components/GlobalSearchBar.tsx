import React, { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Search, X, Loader2, CalendarCheck, Building2, Users, Wallet, ShieldAlert, GitBranch } from 'lucide-react'
import { api } from '@/services/api'

const CATEGORY_META: Record<string, { label: string; icon: React.ComponentType<{ className?: string }> }> = {
  events: { label: 'Events', icon: CalendarCheck },
  venues: { label: 'Venue Operations', icon: Building2 },
  volunteers: { label: 'Workforce', icon: Users },
  sponsors: { label: 'Sponsors', icon: Wallet },
  disruptions: { label: 'Incidents', icon: ShieldAlert },
  revisions: { label: 'Revisions', icon: GitBranch },
}

export const GlobalSearchBar: React.FC = () => {
  const navigate = useNavigate()
  const [query, setQuery] = useState('')
  const [open, setOpen] = useState(false)
  const [loading, setLoading] = useState(false)
  const [results, setResults] = useState<Record<string, any[]>>({})
  const [activeIdx, setActiveIdx] = useState(0)
  const wrapRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    const onDocClick = (e: MouseEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node)) {
        setOpen(false)
      }
    }
    const onGlobalKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        inputRef.current?.focus()
        setOpen(true)
      }
    }
    document.addEventListener('mousedown', onDocClick)
    window.addEventListener('keydown', onGlobalKey)
    return () => {
      document.removeEventListener('mousedown', onDocClick)
      window.removeEventListener('keydown', onGlobalKey)
    }
  }, [])

  useEffect(() => {
    const trimmed = query.trim()
    if (!trimmed) {
      setResults({})
      setLoading(false)
      return
    }
    const timer = setTimeout(() => {
      setLoading(true)
      api
        .search(trimmed)
        .then((res) => {
          setResults(res.results || {})
          setActiveIdx(0)
        })
        .catch(() => setResults({}))
        .finally(() => setLoading(false))
    }, 220)
    return () => clearTimeout(timer)
  }, [query])

  const flatItems = useMemo(() => {
    const items: Array<{ category: string; id: number; code: string; title: string; subtitle: string; path: string }> = []
    for (const [cat, arr] of Object.entries(results)) {
      for (const item of arr || []) {
        items.push({ ...item, category: cat })
      }
    }
    return items
  }, [results])

  const selectItem = (item: { path: string }) => {
    setOpen(false)
    setQuery('')
    navigate(item.path)
  }

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (!open) return
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setActiveIdx((i) => Math.min(Math.max(0, flatItems.length - 1), i + 1))
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setActiveIdx((i) => Math.max(0, i - 1))
    } else if (e.key === 'Enter' && flatItems[activeIdx]) {
      e.preventDefault()
      selectItem(flatItems[activeIdx])
    } else if (e.key === 'Escape') {
      setOpen(false)
    }
  }

  let runningIndex = 0

  return (
    <div ref={wrapRef} className="relative w-full max-w-xs xl:max-w-sm">
      <div className="relative flex items-center">
        <Search className="h-3.5 w-3.5 text-[#94A3B8] absolute left-2.5 pointer-events-none" />
        <input
          ref={inputRef}
          value={query}
          onFocus={() => setOpen(true)}
          onChange={(e) => {
            setQuery(e.target.value)
            setOpen(true)
          }}
          onKeyDown={handleKeyDown}
          placeholder="Search events, venues, volunteers... (Ctrl+K)"
          aria-label="Global search"
          className="h-8 w-full pl-8 pr-8 text-xs rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20 focus:border-[#2563EB]"
        />
        {loading ? (
          <Loader2 className="h-3.5 w-3.5 text-[#2563EB] animate-spin absolute right-2.5" />
        ) : query ? (
          <button
            type="button"
            onClick={() => {
              setQuery('')
              setResults({})
              inputRef.current?.focus()
            }}
            className="text-[#94A3B8] hover:text-[#172033] absolute right-2 cursor-pointer"
            aria-label="Clear search"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        ) : null}
      </div>

      {open && query.trim().length > 0 && (
        <div className="absolute left-0 right-0 mt-1.5 bg-white border border-[#E2E8F0] rounded-xl shadow-xl z-50 overflow-hidden max-h-96 overflow-y-auto">
          {loading && flatItems.length === 0 ? (
            <div className="p-4 text-xs text-[#64748B] flex items-center justify-center gap-2">
              <Loader2 className="h-3.5 w-3.5 animate-spin text-[#2563EB]" /> Searching workspace...
            </div>
          ) : flatItems.length === 0 ? (
            <div className="p-4 text-xs text-[#64748B] text-center">
              No matching records found for &ldquo;{query.trim()}&rdquo;.
            </div>
          ) : (
            <div className="divide-y divide-[#F1F5F9]">
              {Object.entries(results).map(([cat, arr]) => {
                if (!arr || arr.length === 0) return null
                const meta = CATEGORY_META[cat] || { label: cat, icon: Search }
                const Icon = meta.icon
                return (
                  <div key={cat} className="p-1.5">
                    <div className="px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wide text-[#64748B] flex items-center gap-1.5">
                      <Icon className="h-3 w-3" /> {meta.label}
                    </div>
                    {arr.map((item) => {
                      const idx = runningIndex++
                      const isActive = idx === activeIdx
                      return (
                        <button
                          key={`${cat}-${item.id}`}
                          type="button"
                          onMouseEnter={() => setActiveIdx(idx)}
                          onClick={() => selectItem(item)}
                          className={`w-full text-left px-2.5 py-2 rounded-lg text-xs cursor-pointer transition-colors ${
                            isActive ? 'bg-[#EFF6FF] text-[#172033]' : 'hover:bg-[#F8FAFC]'
                          }`}
                        >
                          <div className="flex items-center gap-1.5">
                            <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-[#F1F5F9] text-[#475569]">
                              {item.code}
                            </span>
                            <span className="font-medium text-[#172033] truncate">{item.title}</span>
                          </div>
                          <div className="text-[11px] text-[#64748B] truncate mt-0.5">{item.subtitle}</div>
                        </button>
                      )
                    })}
                  </div>
                )
              })}
            </div>
          )}
        </div>
      )}
    </div>
  )
}


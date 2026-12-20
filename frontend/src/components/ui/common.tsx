import React from 'react'
import { Loader2, X, AlertCircle, CheckCircle2, Info, AlertTriangle } from 'lucide-react'
import { cn } from '@/utils/format'

export const Button: React.FC<
  React.ButtonHTMLAttributes<HTMLButtonElement> & {
    variant?: 'primary' | 'secondary' | 'ghost' | 'danger' | 'success' | 'outline'
    size?: 'sm' | 'md' | 'lg'
    loading?: boolean
  }
> = ({ variant = 'primary', size = 'md', loading = false, className, children, disabled, ...props }) => {
  const variants = {
    primary: 'bg-[#2563EB] text-white hover:bg-[#1D4ED8] border border-transparent shadow-xs',
    secondary: 'bg-[#EFF6FF] text-[#2563EB] hover:bg-[#DBEAFE] border border-[#BFDBFE]',
    outline: 'bg-white text-[#172033] hover:bg-[#F8FAFC] border border-[#E2E8F0]',
    ghost: 'bg-transparent text-[#64748B] hover:bg-[#F1F5F9] hover:text-[#172033] border border-transparent',
    danger: 'bg-[#DC2626] text-white hover:bg-[#B91C1C] border border-transparent shadow-xs',
    success: 'bg-[#16A34A] text-white hover:bg-[#15803D] border border-transparent shadow-xs',
  }
  const sizes = {
    sm: 'h-8 px-3 text-xs font-medium rounded-lg gap-1.5',
    md: 'h-9 px-4 text-sm font-medium rounded-lg gap-2',
    lg: 'h-11 px-5 text-sm font-semibold rounded-lg gap-2',
  }
  return (
    <button
      disabled={disabled || loading}
      className={cn(
        'inline-flex items-center justify-center transition-colors cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed whitespace-nowrap',
        variants[variant],
        sizes[size],
        className
      )}
      {...props}
    >
      {loading && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
      {children}
    </button>
  )
}

export const Card: React.FC<{ className?: string; children: React.ReactNode }> = ({ className, children }) => (
  <div className={cn('card-elevated bg-white border border-[#E2E8F0] rounded-xl', className)}>{children}</div>
)

export const Badge: React.FC<{ className?: string; children: React.ReactNode }> = ({ className, children }) => (
  <span
    className={cn(
      'inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-medium whitespace-nowrap',
      className
    )}
  >
    {children}
  </span>
)

export const KpiCard: React.FC<{
  title: string
  value: string | number
  subtitle?: string
  icon: React.ReactNode
  accent?: 'blue' | 'green' | 'orange' | 'red' | 'slate'
}> = ({ title, value, subtitle, icon, accent = 'blue' }) => {
  const accentMap = {
    blue: 'bg-[#EFF6FF] text-[#2563EB]',
    green: 'bg-[#F0FDF4] text-[#16A34A]',
    orange: 'bg-[#FFFBEB] text-[#F59E0B]',
    red: 'bg-[#FEF2F2] text-[#DC2626]',
    slate: 'bg-[#F1F5F9] text-[#475569]',
  }
  return (
    <Card className="p-4 flex flex-col justify-between gap-2">
      <div className="flex items-start justify-between gap-2">
        <span className="text-xs font-medium text-[#64748B] tracking-tight">{title}</span>
        <div className={cn('h-8 w-8 rounded-lg flex items-center justify-center shrink-0', accentMap[accent])}>
          {icon}
        </div>
      </div>
      <div>
        <div className="text-2xl font-bold text-[#172033] tracking-tight tabular-nums">{value}</div>
        {subtitle && <div className="text-xs text-[#64748B] mt-0.5">{subtitle}</div>}
      </div>
    </Card>
  )
}

export const AlertBanner: React.FC<{
  type?: 'info' | 'success' | 'warning' | 'error'
  title?: string
  message: string
  className?: string
}> = ({ type = 'info', title, message, className }) => {
  const cfg = {
    info: { bg: 'bg-[#EFF6FF] border-[#BFDBFE] text-[#1E40AF]', icon: <Info className="h-4 w-4 shrink-0 text-[#2563EB]" /> },
    success: { bg: 'bg-[#F0FDF4] border-[#BBF7D0] text-[#166534]', icon: <CheckCircle2 className="h-4 w-4 shrink-0 text-[#16A34A]" /> },
    warning: { bg: 'bg-[#FFFBEB] border-[#FDE68A] text-[#92400E]', icon: <AlertTriangle className="h-4 w-4 shrink-0 text-[#F59E0B]" /> },
    error: { bg: 'bg-[#FEF2F2] border-[#FECACA] text-[#991B1B]', icon: <AlertCircle className="h-4 w-4 shrink-0 text-[#DC2626]" /> },
  }[type]
  return (
    <div className={cn('flex items-start gap-2.5 rounded-lg border px-3.5 py-2.5 text-sm', cfg.bg, className)}>
      <div className="mt-0.5">{cfg.icon}</div>
      <div className="min-w-0">
        {title && <div className="font-semibold text-xs uppercase tracking-wide mb-0.5">{title}</div>}
        <div className="leading-snug">{message}</div>
      </div>
    </div>
  )
}

export const LoadingState: React.FC<{ label?: string }> = ({ label = 'Loading live data...' }) => (
  <div className="flex flex-col items-center justify-center py-16 text-[#64748B] gap-3">
    <Loader2 className="h-6 w-6 animate-spin text-[#2563EB]" />
    <span className="text-sm font-medium">{label}</span>
  </div>
)

export const EmptyState: React.FC<{ title: string; description: string; action?: React.ReactNode }> = ({
  title,
  description,
  action,
}) => (
  <div className="flex flex-col items-center justify-center py-12 px-4 text-center">
    <div className="h-10 w-10 rounded-full bg-[#F1F5F9] flex items-center justify-center mb-3 text-[#64748B]">
      <Info className="h-5 w-5" />
    </div>
    <h3 className="text-sm font-semibold text-[#172033]">{title}</h3>
    <p className="text-xs text-[#64748B] mt-1 max-w-md">{description}</p>
    {action && <div className="mt-4">{action}</div>}
  </div>
)

export const Modal: React.FC<{
  open: boolean
  onClose: () => void
  title: string
  subtitle?: string
  children: React.ReactNode
  maxWidth?: string
}> = ({ open, onClose, title, subtitle, children, maxWidth = 'max-w-lg' }) => {
  if (!open) return null
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/30 backdrop-blur-[1px]">
      <div className={cn('w-full bg-white rounded-xl border border-[#E2E8F0] shadow-xl overflow-hidden', maxWidth)}>
        <div className="flex items-start justify-between px-5 py-4 border-b border-[#E2E8F0]">
          <div>
            <h2 className="text-base font-semibold text-[#172033]">{title}</h2>
            {subtitle && <p className="text-xs text-[#64748B] mt-0.5">{subtitle}</p>}
          </div>
          <button
            onClick={onClose}
            className="p-1 rounded-lg text-[#64748B] hover:bg-[#F1F5F9] hover:text-[#172033] cursor-pointer"
            aria-label="Close modal"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        <div className="p-5 max-h-[80vh] overflow-y-auto">{children}</div>
      </div>
    </div>
  )
}

export const ConfirmModal: React.FC<{
  open: boolean
  onClose: () => void
  onConfirm: () => void
  title: string
  description: string
  confirmLabel?: string
  danger?: boolean
  loading?: boolean
}> = ({ open, onClose, onConfirm, title, description, confirmLabel = 'Confirm', danger = false, loading = false }) => (
  <Modal open={open} onClose={onClose} title={title} maxWidth="max-w-md">
    <p className="text-sm text-[#64748B] leading-relaxed">{description}</p>
    <div className="flex items-center justify-end gap-2 mt-5">
      <Button variant="outline" onClick={onClose} disabled={loading}>
        Cancel
      </Button>
      <Button variant={danger ? 'danger' : 'primary'} onClick={onConfirm} loading={loading}>
        {confirmLabel}
      </Button>
    </div>
  </Modal>
)

export const InputField: React.FC<
  React.InputHTMLAttributes<HTMLInputElement> & { label?: string; error?: string }
> = ({ label, error, className, ...props }) => (
  <div className="space-y-1">
    {label && <label className="block text-xs font-medium text-[#172033]">{label}</label>}
    <input
      className={cn(
        'w-full h-9 rounded-lg border border-[#E2E8F0] bg-white px-3 text-sm text-[#172033] placeholder:text-[#94A3B8] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20 focus:border-[#2563EB]',
        className
      )}
      {...props}
    />
    {error && <p className="text-xs text-[#DC2626]">{error}</p>}
  </div>
)

export const SelectField: React.FC<
  React.SelectHTMLAttributes<HTMLSelectElement> & { label?: string }
> = ({ label, className, children, ...props }) => (
  <div className="space-y-1">
    {label && <label className="block text-xs font-medium text-[#172033]">{label}</label>}
    <select
      className={cn(
        'w-full h-9 rounded-lg border border-[#E2E8F0] bg-white px-3 text-sm text-[#172033] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20 focus:border-[#2563EB]',
        className
      )}
      {...props}
    >
      {children}
    </select>
  </div>
)

export const TextareaField: React.FC<
  React.TextareaHTMLAttributes<HTMLTextAreaElement> & { label?: string }
> = ({ label, className, ...props }) => (
  <div className="space-y-1">
    {label && <label className="block text-xs font-medium text-[#172033]">{label}</label>}
    <textarea
      className={cn(
        'w-full rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm text-[#172033] placeholder:text-[#94A3B8] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20 focus:border-[#2563EB]',
        className
      )}
      {...props}
    />
  </div>
)


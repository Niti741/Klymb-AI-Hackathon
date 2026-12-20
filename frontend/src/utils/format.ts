import { clsx, type ClassValue } from 'clsx'
import { twMerge } from 'tailwind-merge'

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}

export function formatINR(amount: number | undefined | null): string {
  const val = Number(amount ?? 0)
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 0,
  }).format(val)
}

export function formatMinutes(minute?: number | null): string {
  if (minute === null || minute === undefined) return '--:--'
  const h = Math.floor(minute / 60)
  const m = minute % 60
  return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}`
}

export function statusBadgeClasses(status: string): string {
  switch (status) {
    case 'Completed':
    case 'Healthy':
    case 'Available':
    case 'Active':
    case 'Processed':
    case 'Assigned':
      return 'bg-[#F0FDF4] text-[#15803D] border-[#BBF7D0]'
    case 'Scheduled':
    case 'Live':
    case 'In Progress':
    case 'Occupied':
      return 'bg-[#EFF6FF] text-[#1D4ED8] border-[#BFDBFE]'
    case 'Moved':
    case 'Recovering':
    case 'At Risk':
    case 'Partially Withdrawn':
    case 'Reserved':
    case 'Processing':
    case 'Unassigned':
    case 'Medium':
      return 'bg-[#FFFBEB] text-[#B45309] border-[#FDE68A]'
    case 'Cancelled':
    case 'Closed':
    case 'Critical':
    case 'Withdrawn':
    case 'Unavailable':
    case 'Failed':
      return 'bg-[#FEF2F2] text-[#B91C1C] border-[#FECACA]'
    default:
      return 'bg-[#F1F5F9] text-[#475569] border-[#E2E8F0]'
  }
}

export function priorityBadgeClasses(priority: string): string {
  switch (priority) {
    case 'Critical':
      return 'bg-[#FEF2F2] text-[#DC2626] border-[#FECACA]'
    case 'High':
      return 'bg-[#FFFBEB] text-[#D97706] border-[#FDE68A]'
    case 'Medium':
      return 'bg-[#EFF6FF] text-[#2563EB] border-[#BFDBFE]'
    default:
      return 'bg-[#F1F5F9] text-[#64748B] border-[#E2E8F0]'
  }
}


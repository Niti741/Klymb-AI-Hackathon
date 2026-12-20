import React, { useEffect, useState } from 'react'
import { Wallet, TrendingDown, PiggyBank, Receipt, Plus } from 'lucide-react'
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip } from 'recharts'
import { api } from '@/services/api'
import { useAuth } from '@/context/AuthContext'
import { Badge, Button, Card, InputField, KpiCard, LoadingState, Modal, SelectField } from '@/components/ui/common'
import { formatINR, statusBadgeClasses } from '@/utils/format'

export const BudgetPage: React.FC = () => {
  const { dataVersion, bumpDataVersion, canEdit, notify } = useAuth()
  const [data, setData] = useState<any | null>(null)
  const [loading, setLoading] = useState(true)
  const [modalOpen, setModalOpen] = useState(false)
  const [saving, setSaving] = useState(false)
  const [txn, setTxn] = useState({ category: 'Budget Adjustment', description: '', amount: -10000 })

  useEffect(() => {
    setLoading(true)
    api
      .getBudget()
      .then(setData)
      .catch((e) => notify(e.message, 'error'))
      .finally(() => setLoading(false))
  }, [dataVersion])

  const handleAddTxn = async (e: React.FormEvent) => {
    e.preventDefault()
    setSaving(true)
    try {
      await api.addBudgetTransaction(txn.category, txn.description, Number(txn.amount))
      notify('Budget ledger transaction recorded.', 'success')
      setModalOpen(false)
      setTxn({ category: 'Budget Adjustment', description: '', amount: -10000 })
      bumpDataVersion()
    } catch (err: any) {
      notify(err.message || 'Transaction failed.', 'error')
    } finally {
      setSaving(false)
    }
  }

  if (loading && !data) return <LoadingState label="Loading budget ledger & sponsors..." />
  if (!data) return null

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold text-[#172033] tracking-tight">Budget & Sponsor Management</h2>
          <p className="text-sm text-[#64748B]">
            Formula: Remaining Funds = Available Budget − Total Committed Spending. Every adjustment is audited.
          </p>
        </div>
        <Button variant="primary" size="sm" disabled={!canEdit} onClick={() => setModalOpen(true)}>
          <Plus className="h-3.5 w-3.5" /> Record Transaction
        </Button>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard title="Initial Budget" value={formatINR(data.initial_budget)} subtitle="Seeded sponsor pool" icon={<Wallet className="h-4 w-4" />} accent="blue" />
        <KpiCard title="Revised Budget" value={formatINR(data.revised_budget)} subtitle={`Withdrawals: ${formatINR(data.total_sponsor_withdrawals)}`} icon={<TrendingDown className="h-4 w-4" />} accent={data.revised_budget < data.initial_budget ? 'orange' : 'blue'} />
        <KpiCard title="Total Spending" value={formatINR(data.total_spending)} subtitle={`${data.utilization_pct}% of available budget`} icon={<Receipt className="h-4 w-4" />} accent="slate" />
        <KpiCard title="Remaining Funds" value={formatINR(data.remaining_funds)} subtitle="Hard cap enforced by OR-Tools" icon={<PiggyBank className="h-4 w-4" />} accent={data.remaining_funds < 0 ? 'red' : 'green'} />
      </div>

      {/* Cost breakdown & Spending by category */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <Card className="p-4 space-y-3">
          <h3 className="text-sm font-semibold text-[#172033]">Cost Component Breakdown</h3>
          <div className="space-y-2.5 text-xs">
            {[
              { label: 'Event Operating Costs', val: data.cost_breakdown.operating_costs },
              { label: 'Venue Rental Costs', val: data.cost_breakdown.venue_costs },
              { label: 'Equipment Costs', val: data.cost_breakdown.equipment_costs },
              { label: 'Speaker Fees', val: data.cost_breakdown.speaker_fees },
            ].map((item) => (
              <div key={item.label} className="flex justify-between items-center py-2 border-b border-[#F1F5F9] last:border-0">
                <span className="text-[#475569]">{item.label}</span>
                <span className="font-semibold text-[#172033] tabular-nums">{formatINR(item.val)}</span>
              </div>
            ))}
          </div>
        </Card>

        <Card className="p-4 lg:col-span-2">
          <h3 className="text-sm font-semibold text-[#172033] mb-3">Spending by Event Category</h3>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.spending_by_category} margin={{ top: 5, right: 16, left: 0, bottom: 16 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="category" tick={{ fontSize: 11, fill: '#64748B' }} />
                <YAxis tick={{ fontSize: 11, fill: '#64748B' }} tickFormatter={(v) => `₹${Math.round(v / 1000)}k`} />
                <Tooltip formatter={(val: any) => formatINR(Number(val))} />
                <Bar dataKey="amount" fill="#2563EB" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      {/* Sponsors */}
      <Card className="p-4">
        <h3 className="text-sm font-semibold text-[#172033] mb-3">Sponsor Contributions</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="text-[#64748B] border-b border-[#E2E8F0]">
              <tr>
                <th className="py-2 pr-3 font-semibold">Sponsor</th>
                <th className="py-2 pr-3 font-semibold">Tier</th>
                <th className="py-2 pr-3 font-semibold">Contact</th>
                <th className="py-2 pr-3 font-semibold text-right">Committed</th>
                <th className="py-2 pr-3 font-semibold text-right">Withdrawn</th>
                <th className="py-2 pr-3 font-semibold text-right">Net Active</th>
                <th className="py-2 font-semibold text-right">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#F1F5F9]">
              {data.sponsors.map((s: any) => (
                <tr key={s.id}>
                  <td className="py-2.5 pr-3">
                    <span className="font-mono text-[#64748B] mr-1.5">{s.sponsor_code}</span>
                    <span className="font-medium text-[#172033]">{s.name}</span>
                  </td>
                  <td className="py-2.5 pr-3 text-[#475569]">{s.tier}</td>
                  <td className="py-2.5 pr-3 text-[#64748B]">{s.contact_name}</td>
                  <td className="py-2.5 pr-3 text-right tabular-nums text-[#172033]">{formatINR(s.committed_amount)}</td>
                  <td className="py-2.5 pr-3 text-right tabular-nums text-[#DC2626]">{formatINR(s.withdrawn_amount)}</td>
                  <td className="py-2.5 pr-3 text-right tabular-nums font-semibold text-[#16A34A]">{formatINR(s.net_contribution)}</td>
                  <td className="py-2.5 text-right">
                    <Badge className={statusBadgeClasses(s.status)}>{s.status}</Badge>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      {/* Transaction Ledger */}
      <Card className="p-4">
        <h3 className="text-sm font-semibold text-[#172033] mb-3">Audited Budget Ledger</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="text-[#64748B] border-b border-[#E2E8F0]">
              <tr>
                <th className="py-2 pr-3 font-semibold">TXN ID</th>
                <th className="py-2 pr-3 font-semibold">Category</th>
                <th className="py-2 pr-3 font-semibold">Description</th>
                <th className="py-2 pr-3 font-semibold text-right">Amount</th>
                <th className="py-2 pr-3 font-semibold text-right">New Budget</th>
                <th className="py-2 font-semibold">Recorded By</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#F1F5F9]">
              {data.transactions.map((t: any) => (
                <tr key={t.id}>
                  <td className="py-2.5 pr-3 font-mono text-[#64748B] whitespace-nowrap">{t.transaction_code}</td>
                  <td className="py-2.5 pr-3 font-medium text-[#172033] whitespace-nowrap">{t.category}</td>
                  <td className="py-2.5 pr-3 text-[#475569]">{t.description}</td>
                  <td className={`py-2.5 pr-3 text-right tabular-nums font-semibold whitespace-nowrap ${t.amount >= 0 ? 'text-[#16A34A]' : 'text-[#DC2626]'}`}>
                    {t.amount >= 0 ? '+' : ''}
                    {formatINR(t.amount)}
                  </td>
                  <td className="py-2.5 pr-3 text-right tabular-nums text-[#172033] whitespace-nowrap">
                    {formatINR(t.new_budget)}
                  </td>
                  <td className="py-2.5 text-[#64748B] whitespace-nowrap">{t.recorded_by}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title="Record Budget Transaction">
        <form onSubmit={handleAddTxn} className="space-y-3">
          <SelectField label="Category" value={txn.category} onChange={(e) => setTxn({ ...txn, category: e.target.value })}>
            {['Budget Adjustment', 'Other Expense', 'Emergency Contingency', 'Sponsor Bonus', 'Refund'].map((c) => (
              <option key={c} value={c}>{c}</option>
            ))}
          </SelectField>
          <InputField label="Description" value={txn.description} onChange={(e) => setTxn({ ...txn, description: e.target.value })} placeholder="Reason for budget modification" required />
          <InputField label="Amount (negative for reduction, positive for inflow)" type="number" value={txn.amount} onChange={(e) => setTxn({ ...txn, amount: Number(e.target.value) })} required />
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setModalOpen(false)}>Cancel</Button>
            <Button type="submit" loading={saving}>Record Transaction</Button>
          </div>
        </form>
      </Modal>
    </div>
  )
}


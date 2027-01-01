"use client";

import React from "react";
import {
  Bar,
  BarChart,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AlertTriangle, ShieldCheck, Wallet } from "lucide-react";
import type { BudgetSummary, ExpenseItem } from "@/lib/types";
import { formatMinorCurrency } from "@/lib/currency";
import { DataProvenanceBadge, StatusBadge } from "@/components/ui/Badges";

const CHART_COLORS = ["#087F8C", "#102A43", "#10B981", "#F59E0B", "#64748B", "#6366F1"];

export function BudgetAnalytics({
  budget,
  expenses,
}: {
  budget: BudgetSummary;
  expenses: ExpenseItem[];
}) {
  const categoryData = budget.category_breakdown
    .filter((c) => c.total_active_minor > 0 && c.category !== "emergency_reserve")
    .map((c) => ({
      name: c.category.replace(/_/g, " "),
      value: Math.round(c.total_active_minor / 100),
      minor: c.total_active_minor,
    }));

  const dailyData = budget.daily_breakdown.map((d) => ({
    day: `Day ${d.day_index + 1}`,
    amount: Math.round(d.total_active_minor / 100),
    minor: d.total_active_minor,
  }));

  const missingTransport = !budget.category_breakdown.some(
    (c) => c.category === "transport" && c.total_active_minor > 0,
  );
  const missingStay = !budget.category_breakdown.some(
    (c) => c.category === "accommodation" && c.total_active_minor > 0,
  );
  const hasIncompleteEstimates = expenses.length === 0 || missingTransport || missingStay;

  return (
    <div className="space-y-6">
      {hasIncompleteEstimates && (
        <div className="flex items-start gap-3 rounded-2xl border border-amber-200 bg-[#FFFBEB] p-4 text-sm text-[#92400E]">
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
          <div>
            <p className="font-semibold">Incomplete expense estimates</p>
            <p className="mt-0.5 text-xs">
              {expenses.length === 0
                ? "No expense items have been recorded yet. Available balance reflects your full unspent budget rather than confirmed trip costs."
                : "Transportation or accommodation estimates are currently missing and are not yet included in estimated expenses."}
            </p>
          </div>
        </div>
      )}

      {budget.is_over_budget && (
        <div className="flex items-start gap-3 rounded-2xl border border-red-200 bg-[#FEF2F2] p-4 text-sm text-[#991B1B]">
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
          <div>
            <p className="font-semibold">Over group budget</p>
            <p className="mt-0.5 text-xs">
              Estimated expenses exceed your total budget by{" "}
              {formatMinorCurrency(budget.over_budget_by_minor, budget.currency)}.
            </p>
          </div>
        </div>
      )}

      {/* UTILIZATION BAR */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="font-display text-base font-bold text-[#102A43]">Budget utilization</h3>
            <p className="text-xs text-[#64748B]">
              Per-person estimate:{" "}
              <strong className="text-[#102A43]">
                {formatMinorCurrency(budget.per_person_projected_minor, budget.currency)}
              </strong>{" "}
              of {formatMinorCurrency(budget.per_person_budget_minor, budget.currency)} / person
            </p>
          </div>
          <StatusBadge
            label={`${budget.utilization_percentage}% used`}
            tone={budget.is_over_budget ? "danger" : budget.utilization_percentage > 90 ? "warning" : "success"}
          />
        </div>
        <div className="mt-3 h-3 w-full overflow-hidden rounded-full bg-slate-100">
          <div
            className={`h-full rounded-full transition-all ${
              budget.is_over_budget
                ? "bg-[#EF4444]"
                : budget.utilization_percentage > 90
                ? "bg-[#F59E0B]"
                : "bg-[#087F8C]"
            }`}
            style={{ width: `${Math.min(100, Math.max(0, budget.utilization_percentage))}%` }}
          />
        </div>
        <div className="mt-3 flex items-center gap-2 text-xs text-[#64748B]">
          <ShieldCheck className="h-4 w-4 shrink-0 text-[#10B981]" aria-hidden="true" />
          <span>
            Emergency reserve ({formatMinorCurrency(budget.protected_emergency_reserve_minor, budget.currency)}) is
            held separately and excluded from estimated expenses.
          </span>
        </div>
      </div>

      {/* CHARTS */}
      {categoryData.length > 0 && (
        <div className="grid gap-6 lg:grid-cols-2">
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
            <h3 className="font-display text-base font-bold text-[#102A43]">Spending by category</h3>
            <div className="mt-4 h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={categoryData}
                    dataKey="value"
                    nameKey="name"
                    cx="50%"
                    cy="50%"
                    innerRadius={55}
                    outerRadius={85}
                    paddingAngle={3}
                  >
                    {categoryData.map((entry, idx) => (
                      <Cell key={entry.name} fill={CHART_COLORS[idx % CHART_COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip
                    formatter={(val: unknown) =>
                      formatMinorCurrency(Number(val) * 100, budget.currency)
                    }
                  />
                </PieChart>
              </ResponsiveContainer>
            </div>
            <div className="mt-2 flex flex-wrap gap-3 text-xs">
              {categoryData.map((c, idx) => (
                <div key={c.name} className="flex items-center gap-1.5">
                  <span
                    className="h-2.5 w-2.5 rounded-full"
                    style={{ backgroundColor: CHART_COLORS[idx % CHART_COLORS.length] }}
                  />
                  <span className="capitalize text-[#64748B]">{c.name}:</span>
                  <span className="font-semibold text-[#102A43]">
                    {formatMinorCurrency(c.minor, budget.currency)}
                  </span>
                </div>
              ))}
            </div>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
            <h3 className="font-display text-base font-bold text-[#102A43]">Estimated spend by day</h3>
            {dailyData.length === 0 ? (
              <div className="flex h-64 items-center justify-center text-sm text-[#64748B]">
                No day-assigned expenses yet.
              </div>
            ) : (
              <div className="mt-4 h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={dailyData}>
                    <XAxis dataKey="day" tick={{ fontSize: 12, fill: "#64748B" }} />
                    <YAxis tick={{ fontSize: 12, fill: "#64748B" }} />
                    <Tooltip
                      formatter={(val: unknown) =>
                        formatMinorCurrency(Number(val) * 100, budget.currency)
                      }
                    />
                    <Bar dataKey="amount" fill="#087F8C" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>
        </div>
      )}

      {/* EXPENSE LEDGER */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
        <div className="flex items-center gap-2">
          <Wallet className="h-4 w-4 text-[#087F8C]" aria-hidden="true" />
          <h3 className="font-display text-base font-bold text-[#102A43]">Expense breakdown</h3>
        </div>
        {expenses.length === 0 ? (
          <p className="mt-3 text-sm text-[#64748B]">No expense items recorded for this trip yet.</p>
        ) : (
          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-xs text-[#64748B]">
                  <th className="pb-2.5 font-semibold">Item</th>
                  <th className="pb-2.5 font-semibold">Category</th>
                  <th className="pb-2.5 font-semibold">Status</th>
                  <th className="pb-2.5 text-right font-semibold">Amount</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {expenses.map((exp) => (
                  <tr key={exp.id}>
                    <td className="py-3 pr-4">
                      <p className="font-medium text-[#102A43]">{exp.description}</p>
                      <DataProvenanceBadge provenance={exp.provenance} />
                    </td>
                    <td className="py-3 pr-4 capitalize text-[#64748B]">
                      {exp.category.replace(/_/g, " ")}
                    </td>
                    <td className="py-3 pr-4">
                      <StatusBadge
                        label={exp.status}
                        tone={exp.status === "committed" || exp.status === "paid" ? "success" : "neutral"}
                      />
                    </td>
                    <td className="py-3 text-right font-semibold text-[#102A43]">
                      {formatMinorCurrency(exp.amount_minor, exp.currency)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

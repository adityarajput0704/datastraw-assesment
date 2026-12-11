import React, { useEffect, useState } from 'react';
import Badge from '../components/common/Badge.jsx';
import MonthPicker from '../components/common/MonthPicker.jsx';
import { useBrands } from '../api/masterHooks.js';
import { useCoverage, usePlans } from '../api/planHooks.js';
import { useRosterContext } from '../state/RosterContext.jsx';

export default function Coverage() {
  const { state, dispatch } = useRosterContext();
  const [brandId, setBrandId] = useState('');
  const { data: brands = [] } = useBrands();
  const { data: plans = [] } = usePlans(state.month);

  const selectedPlan =
    plans.find((p) => p.id === state.selectedPlanId) || plans[0] || null;

  useEffect(() => {
    if (selectedPlan && state.selectedPlanId !== selectedPlan.id) {
      dispatch({ type: 'SET_PLAN_ID', planId: selectedPlan.id });
    }
  }, [selectedPlan, state.selectedPlanId, dispatch]);

  const { data: covData, isLoading } = useCoverage(selectedPlan?.id, {
    brand: brandId || undefined,
  });

  // Group coverage by process
  const byProc = new Map();
  for (const row of covData?.coverage || []) {
    if (!byProc.has(row.process_id)) {
      byProc.set(row.process_id, {
        process_id: row.process_id,
        label: row.process,
        priority: row.priority,
        byDate: new Map(),
      });
    }
    byProc.get(row.process_id).byDate.set(row.date, row);
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#A5A79B]/50 bg-white p-4 shadow-sm">
        <div>
          <h1 className="text-xl font-bold text-[#590907]">Client Coverage Heatmap</h1>
          <p className="text-sm text-[#2A1A19]/75">
            See every client process day-by-day: dark red means understaffed, sand means single-person risk, light cream means covered.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <MonthPicker
            value={state.month}
            onChange={(m) => dispatch({ type: 'SET_MONTH', month: m })}
          />
          <select
            aria-label="Filter by brand"
            value={brandId}
            onChange={(e) => setBrandId(e.target.value)}
            className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-sm"
          >
            <option value="">All Brands</option>
            {brands.map((b) => (
              <option key={b.id} value={String(b.id)}>
                {b.name}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="flex items-center gap-4 text-xs text-[#2A1A19]/80">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-3 w-3 rounded bg-[#E8D2B5]/35 border border-[#A5A79B]" /> Covered
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-3 w-3 rounded bg-[#E8D2B5] border border-[#590907]/40" /> Single-Person Risk
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-3 w-3 rounded bg-[#590907] border border-[#590907]" /> Missing Staff (Gap)
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-3 w-3 rounded bg-[#A5A79B]/25 border border-[#A5A79B]" /> Closed
        </span>
      </div>

      {!selectedPlan ? (
        <div className="rounded-lg border border-slate-200 bg-white p-6 text-sm text-slate-500">
          Generate a plan on the Roster page first to inspect coverage.
        </div>
      ) : isLoading ? (
        <div className="rounded-lg border border-slate-200 bg-white p-6 text-sm text-slate-500">
          Loading coverage matrix...
        </div>
      ) : (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white shadow-sm">
          <table className="min-w-full border-collapse text-xs">
            <thead>
              <tr className="bg-slate-50 border-b border-slate-200">
                <th className="sticky left-0 z-10 min-w-[200px] border-r border-slate-200 bg-slate-50 px-3 py-2 text-left font-semibold text-slate-600">
                  Brand / Process
                </th>
                {(covData?.days || []).map((d) => (
                  <th
                    key={d}
                    className="min-w-[38px] border-r border-slate-200 px-1 py-1.5 text-center font-semibold text-slate-600"
                  >
                    {d.slice(8, 10)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {Array.from(byProc.values()).map((proc) => (
                <tr key={proc.process_id} className="border-b border-slate-100 hover:bg-slate-50">
                  <td className="sticky left-0 z-10 min-w-[200px] border-r border-slate-200 bg-white px-3 py-1.5 font-medium text-slate-800 whitespace-nowrap">
                    <div className="flex items-center justify-between gap-2">
                      <span>{proc.label}</span>
                      {proc.priority === 'HIGH' && <Badge color="red">HIGH</Badge>}
                    </div>
                  </td>
                  {(covData?.days || []).map((d) => {
                    const cell = proc.byDate.get(d);
                    if (!cell || cell.state === 'CLOSED') {
                      return (
                        <td
                          key={d}
                          className="border-r border-slate-100 bg-slate-100 text-center text-slate-400"
                        >
                          —
                        </td>
                      );
                    }
                    const cls =
                      cell.state === 'GAP'
                        ? 'bg-[#590907] text-[#E8D2B5] font-bold'
                        : cell.state === 'AT_RISK'
                          ? 'bg-[#E8D2B5]/75 text-[#590907]'
                          : 'bg-[#E8D2B5]/25 text-[#2A1A19]';
                    const offTip = (cell.off_employees || [])
                      .map((e) => `${e.name} (${e.status})`)
                      .join(', ');
                    return (
                      <td
                        key={d}
                        title={`${proc.label} on ${d}: ${cell.supply}/${cell.required}${offTip ? ` | Off: ${offTip}` : ''}`}
                        className={`border-r border-slate-100 px-1 py-1.5 text-center ${cls}`}
                      >
                        {cell.supply}/{cell.required}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

import React, { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import MonthPicker from '../components/common/MonthPicker.jsx';
import { useBrands } from '../api/masterHooks.js';
import { useCoverage, usePlans } from '../api/planHooks.js';
import { useRosterContext } from '../state/RosterContext.jsx';
import { formatMonthLabel, formatPlainDate } from '../utils/dateHelpers.js';

function plainOffStatus(status) {
  if (status === 'WEEKLY_OFF') return 'is on weekly off';
  if (status === 'LEAVE') return 'is on approved leave';
  if (status === 'COMP_OFF') return 'is on comp-off';
  if (status === 'HOLIDAY_OFF') return 'is off for a public holiday';
  return 'is off';
}

function buildCoverageTooltip(procLabel, isoDate, cell) {
  const dayLabel = formatPlainDate(isoDate);
  if (!cell || cell.state === 'CLOSED') {
    return `${procLabel}, ${dayLabel}: Closed.`;
  }
  const base = `${procLabel}, ${dayLabel}: ${cell.supply} ${
    cell.supply === 1 ? 'person' : 'people'
  } working, ${cell.required} needed.`;
  const offReasons = (cell.off_employees || [])
    .map((e) => `${e.name} ${plainOffStatus(e.status)}.`)
    .join(' ');
  return offReasons ? `${base} ${offReasons}` : base;
}

export default function Coverage() {
  const { state, dispatch } = useRosterContext();
  const [brandId, setBrandId] = useState('');
  const [onlyProblemClients, setOnlyProblemClients] = useState(true);
  const [expandedClients, setExpandedClients] = useState({});
  const [showHelp, setShowHelp] = useState(false);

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

  const monthLabel = formatMonthLabel(state.month);

  // Group processes under their client (brand)
  const clientGroups = useMemo(() => {
    const groupsMap = new Map();
    for (const row of covData?.coverage || []) {
      const bName = row.brand || row.process.split('/')[0] || 'Client';
      const key = row.brand_id ?? bName;
      if (!groupsMap.has(key)) {
        groupsMap.set(key, {
          key: String(key),
          brandName: bName,
          gapCount: 0,
          processes: new Map(),
        });
      }
      const grp = groupsMap.get(key);
      if (row.state === 'GAP') grp.gapCount += 1;

      if (!grp.processes.has(row.process_id)) {
        grp.processes.set(row.process_id, {
          process_id: row.process_id,
          label: row.process.replace('/', ' '),
          priority: row.priority,
          hasGap: false,
          byDate: new Map(),
        });
      }
      const pEntry = grp.processes.get(row.process_id);
      if (row.state === 'GAP') pEntry.hasGap = true;
      pEntry.byDate.set(row.date, row);
    }

    return Array.from(groupsMap.values())
      .map((g) => ({
        ...g,
        processes: Array.from(g.processes.values()),
      }))
      .sort((a, b) => {
        if (a.gapCount !== b.gapCount) return b.gapCount - a.gapCount;
        return a.brandName.localeCompare(b.brandName);
      });
  }, [covData]);

  const totalGapDays = clientGroups.reduce((acc, g) => acc + g.gapCount, 0);
  const clientsWithProblems = clientGroups.filter((g) => g.gapCount > 0);
  const visibleGroups =
    onlyProblemClients && !brandId ? clientsWithProblems : clientGroups;

  const isClientExpanded = (grp) => {
    if (expandedClients[grp.key] !== undefined) {
      return expandedClients[grp.key];
    }
    return grp.gapCount > 0;
  };

  const toggleClient = (grp) => {
    const cur = isClientExpanded(grp);
    setExpandedClients((prev) => ({ ...prev, [grp.key]: !cur }));
  };

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-[#A5A79B]/50 bg-white p-4 shadow-sm space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-xl font-bold text-[#590907]">
                Client coverage by day — {monthLabel}
              </h1>
              <button
                type="button"
                aria-label="Help for Client Coverage page"
                onClick={() => setShowHelp((v) => !v)}
                className="flex h-6 w-6 items-center justify-center rounded-full border border-[#A5A79B] text-xs font-bold text-[#590907] hover:bg-[#E8D2B5]/50"
              >
                ?
              </button>
            </div>
            <p className="mt-1 text-sm text-[#2A1A19]/80">
              Each row is a client&apos;s work type. Each box is a day. Green = enough people. Red = nobody working. Amber = only one person (risky).
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <MonthPicker
              value={state.month}
              onChange={(m) => dispatch({ type: 'SET_MONTH', month: m })}
            />
            <select
              aria-label="Filter by client"
              value={brandId}
              onChange={(e) => setBrandId(e.target.value)}
              className="rounded-md border border-[#A5A79B] bg-white px-2.5 py-1.5 text-sm text-[#2A1A19]"
            >
              <option value="">All clients</option>
              {brands.map((b) => (
                <option key={b.id} value={String(b.id)}>
                  {b.name}
                </option>
              ))}
            </select>
          </div>
        </div>

        {showHelp && (
          <div className="rounded-lg border border-[#A5A79B]/50 bg-[#F8F5F0] p-3 text-xs text-[#2A1A19]">
            Green boxes mean enough people are working. Red boxes show missing staff (for example Missing 1). Hover any box to see who is off and why, or click a client name to collapse or expand its rows.
          </div>
        )}

        <div className="grid grid-cols-1 gap-2 border-t border-[#A5A79B]/30 pt-2.5 text-xs text-[#2A1A19]/80 md:grid-cols-3">
          <div>
            <span className="font-semibold text-[#590907]">What you are looking at: </span>
            Daily staffing status for every client in {monthLabel}.
          </div>
          <div>
            <span className="font-semibold text-[#590907]">Is anything wrong? </span>
            {totalGapDays > 0
              ? `${clientsWithProblems.length} client${clientsWithProblems.length === 1 ? '' : 's'} have uncovered days (${totalGapDays} red box${totalGapDays === 1 ? '' : 'es'}).`
              : selectedPlan
                ? 'Every client is covered on every working day.'
                : 'No schedule built yet for this month.'}
          </div>
          <div>
            <span className="font-semibold text-[#590907]">What to do next: </span>
            {totalGapDays > 0 ? (
              <span>
                Go to{' '}
                <Link to="/issues" className="font-semibold text-[#590907] underline">
                  Problems
                </Link>{' '}
                to apply fixes for the red days.
              </span>
            ) : (
              'Everything is covered — no action needed here.'
            )}
          </div>
        </div>
      </div>

      {/* Legend + Show only clients with problems toggle */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#A5A79B]/40 bg-white px-4 py-2.5 text-xs shadow-sm">
        <div className="flex flex-wrap items-center gap-4 text-[#2A1A19]/85">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-3.5 w-3.5 rounded bg-emerald-100 border border-emerald-400" /> Enough people
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-3.5 w-3.5 rounded bg-red-600 border border-red-700" /> Nobody working
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-3.5 w-3.5 rounded bg-amber-200 border border-amber-400" /> Only one person (risky)
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-flex h-3.5 w-3.5 items-center justify-center rounded bg-slate-100 border border-slate-300 text-[10px] text-slate-500">
              -
            </span>
            Closed
          </span>
        </div>

        <label className="flex items-center gap-2 font-medium text-[#2A1A19] cursor-pointer">
          <input
            type="checkbox"
            checked={onlyProblemClients}
            onChange={(e) => setOnlyProblemClients(e.target.checked)}
          />
          <span>Show only clients with problems</span>
        </label>
      </div>

      {!selectedPlan ? (
        <div className="rounded-xl border border-dashed border-[#A5A79B] bg-white p-8 text-center text-sm text-[#2A1A19]/75">
          No schedule exists for {monthLabel} yet. Go to Home to build a draft first.
        </div>
      ) : isLoading ? (
        <div className="rounded-xl border border-[#A5A79B]/50 bg-white p-8 text-center text-sm text-[#2A1A19]/75">
          Loading client coverage for {monthLabel}...
        </div>
      ) : visibleGroups.length === 0 ? (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-8 text-center text-sm font-medium text-emerald-900">
          Every client has coverage on every needed day! Turn off &ldquo;Show only clients with problems&rdquo; above to see all {clientGroups.length} clients.
        </div>
      ) : (
        <div className="max-h-[70vh] overflow-auto rounded-xl border border-[#A5A79B]/60 bg-white shadow-sm">
          <table className="min-w-full border-collapse text-xs">
            <thead>
              <tr className="bg-[#E8D2B5]/70 border-b border-[#A5A79B]/60">
                <th className="sticky top-0 left-0 z-30 min-w-[220px] border-r border-[#A5A79B]/60 bg-[#E8D2B5] px-3 py-2.5 text-left font-semibold text-[#590907]">
                  Client / Work type
                </th>
                {(covData?.days || []).map((d) => (
                  <th
                    key={d}
                    title={formatPlainDate(d)}
                    className="sticky top-0 z-20 min-w-[54px] border-r border-[#A5A79B]/40 bg-[#E8D2B5] px-1 py-2 text-center font-semibold text-[#590907]"
                  >
                    <div>{formatPlainDate(d).split(' ')[0]}</div>
                    <div>{d.slice(8, 10)}</div>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {visibleGroups.map((grp) => {
                const expanded = isClientExpanded(grp);
                return (
                  <React.Fragment key={grp.key}>
                    <tr className="bg-[#F8F5F0] border-b border-[#A5A79B]/50">
                      <td
                        colSpan={(covData?.days?.length || 0) + 1}
                        className="sticky left-0 z-10 px-3 py-2"
                      >
                        <button
                          type="button"
                          onClick={() => toggleClient(grp)}
                          className="flex items-center gap-2 text-left font-bold text-[#590907] hover:underline"
                        >
                          <span>{expanded ? '▾' : '▸'}</span>
                          <span>{grp.brandName}</span>
                          {grp.gapCount > 0 ? (
                            <span className="rounded-full bg-red-100 px-2 py-0.5 text-[11px] font-semibold text-red-900">
                              {`${grp.gapCount} missing day${grp.gapCount === 1 ? '' : 's'}`}
                            </span>
                          ) : (
                            <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-[11px] font-semibold text-emerald-900">
                              All covered
                            </span>
                          )}
                        </button>
                      </td>
                    </tr>
                    {expanded &&
                      grp.processes.map((proc) => (
                        <tr
                          key={proc.process_id}
                          className="border-b border-[#A5A79B]/30 hover:bg-[#F8F5F0]/60"
                        >
                          <td className="sticky left-0 z-10 min-w-[220px] border-r border-[#A5A79B]/50 bg-white px-4 py-2 font-medium text-[#2A1A19] whitespace-nowrap">
                            {proc.label}
                          </td>
                          {(covData?.days || []).map((d) => {
                            const cell = proc.byDate.get(d);
                            const tip = buildCoverageTooltip(proc.label, d, cell);
                            if (!cell || cell.state === 'CLOSED') {
                              return (
                                <td
                                  key={d}
                                  title={tip}
                                  className="border-r border-[#A5A79B]/25 bg-slate-100 px-1 py-2 text-center text-slate-400"
                                >
                                  -
                                </td>
                              );
                            }
                            if (cell.state === 'GAP') {
                              const missing = Math.max(1, cell.required - cell.supply);
                              return (
                                <td
                                  key={d}
                                  title={tip}
                                  className="border-r border-red-700/40 bg-red-600 px-1 py-2 text-center text-[10px] font-bold text-white whitespace-nowrap"
                                >
                                  {`Missing ${missing}`}
                                </td>
                              );
                            }
                            if (cell.state === 'AT_RISK') {
                              return (
                                <td
                                  key={d}
                                  title={tip}
                                  className="border-r border-amber-300 bg-amber-200 px-1 py-2 text-center"
                                  aria-label={`${proc.label} on ${formatPlainDate(d)}: Only one person`}
                                />
                              );
                            }
                            return (
                              <td
                                key={d}
                                title={tip}
                                className="border-r border-emerald-200 bg-emerald-100 px-1 py-2 text-center"
                                aria-label={`${proc.label} on ${formatPlainDate(d)}: Enough people`}
                              />
                            );
                          })}
                        </tr>
                      ))}
                  </React.Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

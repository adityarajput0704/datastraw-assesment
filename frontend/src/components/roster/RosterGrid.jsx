import React from 'react';
import PropTypes from 'prop-types';
import RosterCell from './RosterCell.jsx';
import { WEEKDAY_NAMES, formatPlainDate } from '../../utils/dateHelpers.js';

function roleDisplay(role) {
  if (role === 'LEAD') {
    return {
      text: 'Lead',
      cls: 'bg-[#E8D2B5] text-[#590907] border-[#590907]/30',
      tip: 'Team lead who guides the pod and helps cover gaps.',
    };
  }
  if (role === 'FLOATER') {
    return {
      text: 'Floater',
      cls: 'bg-[#590907]/10 text-[#590907] border-[#590907]/30',
      tip: 'Floaters are backup staff who help other teams.',
    };
  }
  return null;
}

export default function RosterGrid({
  roster,
  highlightedCells = [],
  employeeClientsMap = {},
  onlyProblemDays = false,
  onCellSelect,
  onProblemDotClick,
}) {
  if (!roster || !roster.days) return null;

  const highlightSet = new Set(
    highlightedCells.map((h) => `${h.employeeId}:${h.date}`),
  );

  // Filter days if "Show only problem days" is active
  const visibleDays = onlyProblemDays
    ? roster.days.filter((day) =>
        roster.rows.some((r) => {
          const c = r.cells.find((cell) => cell.date === day.date);
          return c && c.issues && c.issues.length > 0;
        }),
      )
    : roster.days;

  const visibleDateSet = new Set(visibleDays.map((d) => d.date));

  let lastPod = null;

  return (
    <div className="overflow-x-auto rounded-xl border border-[#A5A79B]/60 bg-white shadow-sm">
      <table className="min-w-full border-collapse text-xs">
        <thead>
          <tr className="bg-[#E8D2B5]/40 border-b border-[#A5A79B]/50">
            <th className="sticky left-0 z-20 min-w-[200px] border-r border-[#A5A79B]/50 bg-[#E8D2B5]/70 px-3 py-2 text-left text-xs font-semibold text-[#590907]">
              Person
            </th>
            {visibleDays.map((day) => {
              const dayNum = day.date.slice(8, 10);
              const wd = WEEKDAY_NAMES[day.weekday];
              const colBg = day.holiday
                ? 'bg-[#E8D2B5]'
                : day.is_weekend
                  ? 'bg-[#A5A79B]/20'
                  : 'bg-[#E8D2B5]/30';
              return (
                <th
                  key={day.date}
                  title={day.holiday ? `${formatPlainDate(day.date)} — ${day.holiday}` : formatPlainDate(day.date)}
                  className={`min-w-[46px] border-r border-[#A5A79B]/40 px-1 py-1.5 text-center font-medium text-[#2A1A19] ${colBg}`}
                >
                  <div className="text-[10px] text-[#2A1A19]/65">{wd}</div>
                  <div className="text-xs font-semibold">{dayNum}</div>
                  {day.holiday && (
                    <div className="truncate max-w-[44px] text-[9px] font-bold text-[#590907]">
                      {day.holiday}
                    </div>
                  )}
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {visibleDays.length === 0 ? (
            <tr>
              <td className="px-4 py-8 text-center text-sm text-[#2A1A19]/75">
                No problem days found in this view! Turn off &ldquo;Show only problem days&rdquo; to see the full month.
              </td>
            </tr>
          ) : roster.rows.length === 0 ? (
            <tr>
              <td
                colSpan={visibleDays.length + 1}
                className="px-4 py-8 text-center text-sm text-[#2A1A19]/70"
              >
                No people match the current filter.
              </td>
            </tr>
          ) : (
            roster.rows.map((row) => {
              const showPodHeader =
                roster.view === 'company' && row.employee.pod !== lastPod;
              lastPod = row.employee.pod;
              const roleMeta = roleDisplay(row.employee.role);
              const clientNames = employeeClientsMap[row.employee.id];
              const visibleCells = onlyProblemDays
                ? row.cells.filter((c) => visibleDateSet.has(c.date))
                : row.cells;

              return (
                <React.Fragment key={row.employee.id}>
                  {showPodHeader && (
                    <tr className="bg-[#E8D2B5]/35">
                      <td
                        colSpan={visibleDays.length + 1}
                        className="sticky left-0 px-3 py-1 text-[11px] font-bold tracking-wide text-[#590907]"
                      >
                        Team {row.employee.pod}
                      </td>
                    </tr>
                  )}
                  <tr className="hover:bg-[#F8F5F0]/80">
                    <td className="sticky left-0 z-10 min-w-[200px] max-w-[240px] border-b border-r border-[#A5A79B]/40 bg-white px-3 py-1.5">
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <div className="font-semibold text-[#2A1A19] truncate">
                            {row.employee.name}
                          </div>
                          <div className="text-[10px] text-[#2A1A19]/65 truncate" title={clientNames || ''}>
                            {clientNames || row.employee.pod}
                          </div>
                        </div>
                        {roleMeta && (
                          <span
                            title={roleMeta.tip}
                            className={`shrink-0 rounded-full border px-2 py-0.5 text-[10px] font-semibold ${roleMeta.cls}`}
                          >
                            {roleMeta.text}
                          </span>
                        )}
                      </div>
                    </td>
                    {visibleCells.map((cell) => (
                      <RosterCell
                        key={cell.date}
                        cell={cell}
                        employeeId={row.employee.id}
                        employeeName={row.employee.name}
                        isHighlighted={highlightSet.has(`${row.employee.id}:${cell.date}`)}
                        onSelect={onCellSelect}
                        onProblemDotClick={onProblemDotClick}
                      />
                    ))}
                  </tr>
                </React.Fragment>
              );
            })
          )}
        </tbody>
      </table>
    </div>
  );
}

RosterGrid.propTypes = {
  roster: PropTypes.object,
  highlightedCells: PropTypes.array,
  employeeClientsMap: PropTypes.object,
  onlyProblemDays: PropTypes.bool,
  onCellSelect: PropTypes.func,
  onProblemDotClick: PropTypes.func,
};

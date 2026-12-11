import React from 'react';
import PropTypes from 'prop-types';
import Badge from '../common/Badge.jsx';
import RosterCell from './RosterCell.jsx';
import { WEEKDAY_NAMES } from '../../utils/dateHelpers.js';

export default function RosterGrid({
  roster,
  highlightedCells = [],
  onCellSelect,
}) {
  if (!roster || !roster.days) return null;

  const highlightSet = new Set(
    highlightedCells.map((h) => `${h.employeeId}:${h.date}`),
  );

  // Group rows by pod when viewing company
  let lastPod = null;

  return (
    <div className="overflow-x-auto rounded-xl border border-[#A5A79B]/60 bg-white shadow-sm">
      <table className="min-w-full border-collapse text-xs">
        <thead>
          <tr className="bg-[#E8D2B5]/40 border-b border-[#A5A79B]/50">
            <th className="sticky left-0 z-20 min-w-[180px] border-r border-[#A5A79B]/50 bg-[#E8D2B5]/60 px-3 py-2 text-left text-xs font-semibold uppercase tracking-wide text-[#590907]">
              Employee
            </th>
            {roster.days.map((day) => {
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
                  title={day.holiday || day.date}
                  className={`min-w-[44px] border-r border-[#A5A79B]/40 px-1 py-1.5 text-center font-medium text-[#2A1A19] ${colBg}`}
                >
                  <div className="text-[10px] text-[#2A1A19]/60">{wd}</div>
                  <div className="text-xs font-semibold">{dayNum}</div>
                  {day.holiday && (
                    <div className="truncate max-w-[42px] text-[9px] font-bold text-[#590907]">
                      {day.holiday}
                    </div>
                  )}
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {roster.rows.length === 0 ? (
            <tr>
              <td
                colSpan={roster.days.length + 1}
                className="px-4 py-8 text-center text-sm text-slate-400"
              >
                No employees match the current view filter.
              </td>
            </tr>
          ) : (
            roster.rows.map((row) => {
              const showPodHeader =
                roster.view === 'company' && row.employee.pod !== lastPod;
              lastPod = row.employee.pod;
              return (
                <React.Fragment key={row.employee.id}>
                  {showPodHeader && (
                    <tr className="bg-[#E8D2B5]/35">
                      <td
                        colSpan={roster.days.length + 1}
                        className="sticky left-0 px-3 py-1 text-[11px] font-bold uppercase tracking-wider text-[#590907]"
                      >
                        Pod {row.employee.pod}
                      </td>
                    </tr>
                  )}
                  <tr className="hover:bg-slate-50/50">
                    <td className="sticky left-0 z-10 min-w-[180px] border-b border-r border-slate-200 bg-white px-3 py-1.5 whitespace-nowrap">
                      <div className="flex items-center justify-between gap-2">
                        <div>
                          <div className="font-semibold text-slate-800">
                            {row.employee.name}
                          </div>
                          <div className="text-[10px] text-slate-400">
                            {row.employee.code} · {row.employee.pod}
                          </div>
                        </div>
                        {row.employee.role !== 'AGENT' && (
                          <Badge color={row.employee.role === 'LEAD' ? 'blue' : 'purple'}>
                            {row.employee.role}
                          </Badge>
                        )}
                      </div>
                    </td>
                    {row.cells.map((cell) => (
                      <RosterCell
                        key={cell.date}
                        cell={cell}
                        employeeId={row.employee.id}
                        isHighlighted={highlightSet.has(`${row.employee.id}:${cell.date}`)}
                        onSelect={onCellSelect}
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
  onCellSelect: PropTypes.func,
};

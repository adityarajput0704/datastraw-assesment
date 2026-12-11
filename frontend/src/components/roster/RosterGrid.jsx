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
    <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white shadow-sm">
      <table className="min-w-full border-collapse text-xs">
        <thead>
          <tr className="bg-slate-50 border-b border-slate-200">
            <th className="sticky left-0 z-20 min-w-[180px] border-r border-slate-200 bg-slate-50 px-3 py-2 text-left text-xs font-semibold uppercase tracking-wide text-slate-600">
              Employee
            </th>
            {roster.days.map((day) => {
              const dayNum = day.date.slice(8, 10);
              const wd = WEEKDAY_NAMES[day.weekday];
              const colBg = day.holiday
                ? 'bg-amber-100/70'
                : day.is_weekend
                  ? 'bg-slate-100'
                  : 'bg-slate-50';
              return (
                <th
                  key={day.date}
                  title={day.holiday || day.date}
                  className={`min-w-[44px] border-r border-slate-200 px-1 py-1.5 text-center font-medium text-slate-700 ${colBg}`}
                >
                  <div className="text-[10px] text-slate-400">{wd}</div>
                  <div className="text-xs font-semibold">{dayNum}</div>
                  {day.holiday && (
                    <div className="truncate max-w-[42px] text-[9px] font-semibold text-amber-800">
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
                    <tr className="bg-slate-100/90">
                      <td
                        colSpan={roster.days.length + 1}
                        className="sticky left-0 px-3 py-1 text-[11px] font-bold uppercase tracking-wider text-slate-600"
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

import React from 'react';
import PropTypes from 'prop-types';

export default function CoverageStrip({ days, coverage, maxRows = 12 }) {
  if (!coverage || coverage.length === 0) return null;

  // Group coverage entries by process
  const byProc = new Map();
  for (const item of coverage) {
    if (!byProc.has(item.process_id)) {
      byProc.set(item.process_id, { label: item.process, byDate: new Map() });
    }
    byProc.get(item.process_id).byDate.set(item.date, item);
  }

  const processList = Array.from(byProc.entries()).slice(0, maxRows);
  const hiddenCount = Math.max(0, byProc.size - processList.length);

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between">
        <h3 className="text-xs font-semibold text-[#590907]">
          Daily client coverage (working / needed)
        </h3>
        {hiddenCount > 0 && (
          <span className="text-xs text-[#2A1A19]/65">
            Showing {processList.length} of {byProc.size} work types (filter by client or process above to narrow)
          </span>
        )}
      </div>
      <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
        <table className="min-w-full border-collapse text-xs">
          <tbody>
            {processList.map(([procId, procData]) => (
              <tr key={procId} className="border-b border-slate-100 last:border-b-0">
                <td className="sticky left-0 z-10 min-w-[180px] border-r border-slate-200 bg-slate-50 px-3 py-1.5 font-medium text-slate-700 whitespace-nowrap">
                  {procData.label}
                </td>
                {days.map((day) => {
                  const cell = procData.byDate.get(day.date);
                  if (!cell || cell.state === 'CLOSED') {
                    return (
                      <td
                        key={day.date}
                        className="min-w-[44px] border-r border-slate-100 bg-slate-100 px-1 py-1 text-center text-[11px] text-slate-400"
                      >
                        —
                      </td>
                    );
                  }
                  const isGap = cell.state === 'GAP';
                  const isRisk = cell.state === 'AT_RISK';
                  const offNames = (cell.off_employees || [])
                    .map((e) => `${e.name} (${e.status})`)
                    .join(', ');
                  const title = isGap
                    ? `${cell.process}: ${cell.supply} working, ${cell.required} needed.${offNames ? ` Off: ${offNames}` : ''}`
                    : `${cell.process}: ${cell.supply} working, ${cell.required} needed`;
                  return (
                    <td
                      key={day.date}
                      title={title}
                      data-cov-state={cell.state}
                      className={`min-w-[44px] border-r border-[#A5A79B]/30 px-1 py-1 text-center font-semibold ${
                        isGap
                          ? 'bg-[#590907] text-[#E8D2B5]'
                          : isRisk
                            ? 'bg-[#E8D2B5]/70 text-[#590907]'
                            : 'bg-[#E8D2B5]/25 text-[#2A1A19]'
                      }`}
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
    </div>
  );
}

CoverageStrip.propTypes = {
  days: PropTypes.array.isRequired,
  coverage: PropTypes.array.isRequired,
  maxRows: PropTypes.number,
};

import React from 'react';
import PropTypes from 'prop-types';
import Badge from '../common/Badge.jsx';

export default function ImpactPreview({ impact }) {
  if (!impact) return null;

  const opened = impact.issues_opened || [];
  const closed = impact.issues_closed || [];

  return (
    <div className="space-y-3 text-xs">
      <div className="flex flex-wrap items-center gap-2">
        <Badge color={opened.length > 0 ? 'red' : 'green'}>
          {opened.length} issue(s) would open
        </Badge>
        <Badge color="blue">{closed.length} issue(s) would close</Badge>
        {impact.affected_brands?.length > 0 && (
          <span className="text-slate-600">
            Brands affected: <strong>{impact.affected_brands.join(', ')}</strong>
          </span>
        )}
      </div>

      {opened.length > 0 && (
        <div className="rounded border border-rose-200 bg-rose-50 p-3 space-y-1">
          <div className="font-semibold text-rose-900">New Gaps / Issues:</div>
          {opened.map((i, idx) => (
            <div key={idx} className="text-rose-800">
              [{i.severity}] {i.message}
            </div>
          ))}
        </div>
      )}

      {impact.daily_supply_vs_required?.length > 0 && (
        <div className="overflow-x-auto rounded border border-slate-200">
          <table className="min-w-full text-xs">
            <thead className="bg-slate-50">
              <tr>
                <th className="px-2.5 py-1.5 text-left font-semibold text-slate-600">Process</th>
                <th className="px-2.5 py-1.5 text-left font-semibold text-slate-600">Date</th>
                <th className="px-2.5 py-1.5 text-center font-semibold text-slate-600">
                  Supply / Required
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {impact.daily_supply_vs_required.map((row, idx) => {
                const short = row.supply < row.required;
                return (
                  <tr key={idx} className={short ? 'bg-red-50 text-red-900' : ''}>
                    <td className="px-2.5 py-1">{row.process}</td>
                    <td className="px-2.5 py-1">{row.date}</td>
                    <td className="px-2.5 py-1 text-center font-semibold">
                      {row.supply} / {row.required}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

ImpactPreview.propTypes = {
  impact: PropTypes.object,
};

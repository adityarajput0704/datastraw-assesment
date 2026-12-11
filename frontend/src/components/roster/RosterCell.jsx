import React from 'react';
import PropTypes from 'prop-types';
import { STATUS_STYLES } from '../../utils/statusColours.js';

function RosterCell({ cell, employeeId, isHighlighted, onSelect }) {
  if (!cell.status) {
    return (
      <td className="border-b border-r border-slate-200 bg-slate-50/70 px-1 py-1 text-center text-[11px] text-slate-300">
        ·
      </td>
    );
  }

  const style = STATUS_STYLES[cell.status] || {
    short: '?',
    label: cell.status,
    bg: 'bg-slate-100 text-slate-700 border-slate-200',
  };

  const hasBlocker = (cell.issues || []).some((i) => i.severity === 'BLOCKER');
  const hasWarning = !hasBlocker && (cell.issues || []).some((i) => i.severity === 'WARNING');
  const issueTip = (cell.issues || []).map((i) => `[${i.severity}] ${i.message}`).join('\n');
  const coverTip = cell.covers?.length ? `Covers: ${cell.covers.join(', ')}` : '';
  const tooltip = [style.label, coverTip, issueTip, cell.note ? `Note: ${cell.note}` : '']
    .filter(Boolean)
    .join('\n');

  return (
    <td
      className={`relative border-b border-r border-slate-200 p-0.5 text-center align-middle ${
        isHighlighted ? 'ring-2 ring-indigo-600 ring-inset bg-indigo-50' : ''
      }`}
    >
      <button
        type="button"
        title={tooltip}
        onClick={() => onSelect && onSelect(employeeId, cell)}
        data-status={cell.status}
        className={`relative flex h-8 w-full min-w-[42px] flex-col items-center justify-center rounded border text-[11px] font-semibold transition hover:brightness-95 ${style.bg}`}
      >
        <span>
          {style.short}
          {cell.call_in ? '*' : ''}
        </span>
        {cell.locked && (
          <span
            className="absolute bottom-0.5 left-0.5 text-[9px] leading-none"
            aria-label="Locked"
          >
            🔒
          </span>
        )}
        {cell.source === 'MANUAL' && (
          <span
            className="absolute bottom-0.5 right-0.5 h-1.5 w-1.5 rounded-full bg-indigo-600"
            title="Manual edit"
          />
        )}
        {hasBlocker && (
          <span
            className="absolute right-0.5 top-0.5 h-2 w-2 rounded-full bg-[#590907]"
            data-testid="issue-marker-blocker"
          />
        )}
        {hasWarning && (
          <span
            className="absolute right-0.5 top-0.5 h-2 w-2 rounded-full bg-[#E8D2B5] border border-[#590907]"
            data-testid="issue-marker-warning"
          />
        )}
      </button>
    </td>
  );
}

RosterCell.propTypes = {
  cell: PropTypes.object.isRequired,
  employeeId: PropTypes.number.isRequired,
  isHighlighted: PropTypes.bool,
  onSelect: PropTypes.func,
};

export default React.memo(RosterCell);

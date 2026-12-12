import React from 'react';
import PropTypes from 'prop-types';
import { formatPlainDate } from '../../utils/dateHelpers.js';
import { STATUS_STYLES } from '../../utils/statusColours.js';

function buildSentenceTooltip(employeeName, cell) {
  const dayText = formatPlainDate(cell.date);
  if (!cell.status) {
    return `${employeeName} is not employed on ${dayText}.`;
  }

  const coversText = cell.covers?.length
    ? ` Covers ${cell.covers.map((c) => c.replace('/', ' ')).join(', ')}.`
    : '';

  let base = '';
  if (cell.status === 'WORK') {
    base = cell.call_in
      ? `${employeeName} was called in to work on ${dayText} (earns 1 comp-off day).`
      : `${employeeName} works on ${dayText}.`;
  } else if (cell.status === 'WEEKLY_OFF') {
    base = `${employeeName} is on weekly off on ${dayText}.`;
  } else if (cell.status === 'LEAVE') {
    base = `${employeeName} is on approved leave on ${dayText}.`;
  } else if (cell.status === 'COMP_OFF') {
    base = `${employeeName} is on a comp-off day on ${dayText}.`;
  } else if (cell.status === 'HOLIDAY_OFF') {
    base = `${employeeName} is off for a public holiday on ${dayText}.`;
  } else if (cell.status === 'NON_OPERATING_OFF') {
    base = `${employeeName}'s client work is closed on ${dayText}.`;
  } else {
    base = `${employeeName} on ${dayText}.`;
  }

  const extraNote = cell.note ? ` ${cell.note}.` : '';
  const problemLines = (cell.issues || []).map((i) => i.message).join(' ');
  const lockText = cell.locked ? ' Locked by you.' : '';

  return [base + coversText, problemLines, extraNote, lockText]
    .map((s) => s.trim())
    .filter(Boolean)
    .join(' ');
}

function RosterCell({
  cell,
  employeeId,
  employeeName = 'Person',
  isHighlighted,
  onSelect,
  onProblemDotClick,
}) {
  const tooltip = buildSentenceTooltip(employeeName, cell);

  if (!cell.status) {
    return (
      <td
        title={tooltip}
        className="border-b border-r border-[#A5A79B]/40 bg-[#F8F5F0] px-1 py-1 text-center text-[11px] text-[#2A1A19]/35"
      >
        ·
      </td>
    );
  }

  const style = STATUS_STYLES[cell.status] || {
    short: '?',
    label: cell.status,
    bg: 'bg-slate-100 text-slate-700 border-slate-200',
  };

  const isCoveringBackup =
    cell.status === 'WORK' && cell.note && cell.note.includes('Covering ');
  const blockerIssues = (cell.issues || []).filter((i) => i.severity === 'BLOCKER');
  const warningIssues = (cell.issues || []).filter((i) => i.severity === 'WARNING');
  const hasBlocker = blockerIssues.length > 0;
  const hasWarning = !hasBlocker && warningIssues.length > 0;

  const cellColors = isCoveringBackup
    ? 'bg-emerald-50 text-emerald-950 border-emerald-500'
    : style.bg;

  return (
    <td
      className={`relative border-b border-r border-[#A5A79B]/40 p-0.5 text-center align-middle ${
        isHighlighted ? 'ring-2 ring-[#590907] ring-inset bg-[#E8D2B5]' : ''
      }`}
    >
      <button
        type="button"
        title={tooltip}
        onClick={() => onSelect && onSelect(employeeId, cell)}
        data-status={cell.status}
        className={`relative flex h-8 w-full min-w-[44px] flex-col items-center justify-center rounded border text-[11px] font-semibold transition hover:brightness-95 ${cellColors}`}
      >
        <span>
          {isCoveringBackup ? 'W+' : style.short}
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
      </button>

      {hasBlocker && (
        <button
          type="button"
          aria-label={`Inspect problem on ${formatPlainDate(cell.date)}`}
          title="Problem on this day — click to see what is wrong and fix it"
          data-testid="issue-marker-blocker"
          onClick={(e) => {
            e.stopPropagation();
            if (onProblemDotClick) {
              onProblemDotClick(employeeId, cell, blockerIssues);
            } else if (onSelect) {
              onSelect(employeeId, cell);
            }
          }}
          className="absolute right-1 top-1 h-2.5 w-2.5 rounded-full bg-red-600 ring-1 ring-white hover:scale-125 transition"
        />
      )}

      {hasWarning && (
        <span
          title="Warning on this day"
          className="pointer-events-none absolute right-1 top-1 h-2.5 w-2.5 rounded-full bg-amber-400 border border-amber-700"
          data-testid="issue-marker-warning"
        />
      )}
    </td>
  );
}

RosterCell.propTypes = {
  cell: PropTypes.object.isRequired,
  employeeId: PropTypes.number.isRequired,
  employeeName: PropTypes.string,
  isHighlighted: PropTypes.bool,
  onSelect: PropTypes.func,
  onProblemDotClick: PropTypes.func,
};

export default React.memo(RosterCell);

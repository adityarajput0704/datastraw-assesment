import React, { useState } from 'react';
import PropTypes from 'prop-types';
import Badge from '../common/Badge.jsx';
import { SEVERITY_STYLES } from '../../utils/statusColours.js';

export default function IssueCard({
  group,
  onHighlight,
  onAcknowledge,
  renderSuggestions,
}) {
  const [expanded, setExpanded] = useState(false);
  const [ackTarget, setAckTarget] = useState(null);
  const [ackReason, setAckReason] = useState('');

  const rep = group.items[0];
  const openItems = group.items.filter((i) => i.state === 'OPEN');

  const handleConfirmAck = async (e) => {
    e.preventDefault();
    if (!ackTarget) return;
    await onAcknowledge(ackTarget, ackReason);
    setAckTarget(null);
    setAckReason('');
  };

  return (
    <div className="rounded-lg border border-slate-200 bg-white shadow-sm overflow-hidden">
      <div className="flex flex-wrap items-start justify-between gap-3 p-4">
        <div className="space-y-1 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span
              className={`rounded border px-2 py-0.5 text-xs font-bold ${
                SEVERITY_STYLES[rep.severity] || ''
              }`}
            >
              {rep.severity}
            </span>
            <Badge color="gray">{rep.code}</Badge>
            <Badge color="blue">{rep.level}</Badge>
            {group.items.length > 1 && (
              <Badge color="purple">{group.items.length} occurrences</Badge>
            )}
            {openItems.length === 0 && <Badge color="green">Resolved / Accepted</Badge>}
          </div>
          <p className="text-sm font-medium text-slate-900">{group.title}</p>
          <p className="text-xs text-slate-500">{rep.message}</p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => onHighlight(group.items)}
            className="rounded-md border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Highlight in Roster
          </button>
          <button
            type="button"
            onClick={() => setExpanded((v) => !v)}
            className="rounded-md bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-800 hover:bg-slate-200"
          >
            {expanded ? 'Hide details' : `Details (${group.items.length})`}
          </button>
        </div>
      </div>

      {expanded && (
        <div className="border-t border-slate-200 bg-slate-50 p-4 space-y-3">
          {group.items.map((iss) => (
            <div
              key={iss.id}
              className="rounded-md border border-slate-200 bg-white p-3 space-y-2 text-xs"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="font-semibold text-slate-800">
                  {iss.date || 'Plan-wide'} — {iss.message}
                </div>
                <div className="flex items-center gap-2">
                  <Badge
                    color={
                      iss.state === 'OPEN'
                        ? 'red'
                        : iss.state === 'ACKNOWLEDGED'
                          ? 'amber'
                          : 'green'
                    }
                  >
                    {iss.state}
                  </Badge>
                  {iss.state === 'OPEN' && iss.severity === 'BLOCKER' && (
                    <button
                      type="button"
                      onClick={() => {
                        setAckTarget(iss);
                        setAckReason('');
                      }}
                      className="rounded bg-amber-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-amber-700"
                    >
                      Accept with Reason
                    </button>
                  )}
                  {iss.state === 'OPEN' && iss.severity === 'WARNING' && (
                    <button
                      type="button"
                      onClick={() => onAcknowledge(iss, 'Reviewed')}
                      className="rounded border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      Mark Seen
                    </button>
                  )}
                </div>
              </div>
              {iss.ack_reason && (
                <div className="text-slate-600">
                  Accepted by <strong>{iss.ack_by}</strong>: &ldquo;{iss.ack_reason}&rdquo;
                </div>
              )}
              {renderSuggestions && iss.state === 'OPEN' && renderSuggestions(iss)}
            </div>
          ))}
        </div>
      )}

      {ackTarget && (
        <form
          onSubmit={handleConfirmAck}
          className="border-t border-amber-200 bg-amber-50 p-4 space-y-2"
        >
          <div className="text-xs font-semibold text-amber-900">
            Accept BLOCKER on {ackTarget.date || 'plan'} (written reason required):
          </div>
          <div className="flex gap-2">
            <input
              type="text"
              required
              value={ackReason}
              onChange={(e) => setAckReason(e.target.value)}
              placeholder="Explain why this gap is accepted for publishing..."
              className="flex-1 rounded border border-amber-300 bg-white px-3 py-1.5 text-sm"
            />
            <button
              type="submit"
              className="rounded bg-amber-700 px-3 py-1.5 text-xs font-medium text-white"
            >
              Confirm Accept
            </button>
            <button
              type="button"
              onClick={() => setAckTarget(null)}
              className="rounded border border-slate-300 bg-white px-3 py-1.5 text-xs"
            >
              Cancel
            </button>
          </div>
        </form>
      )}
    </div>
  );
}

IssueCard.propTypes = {
  group: PropTypes.object.isRequired,
  onHighlight: PropTypes.func.isRequired,
  onAcknowledge: PropTypes.func.isRequired,
  renderSuggestions: PropTypes.func,
};

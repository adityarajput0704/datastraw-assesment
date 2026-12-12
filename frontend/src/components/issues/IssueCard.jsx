import React, { useState } from 'react';
import PropTypes from 'prop-types';
import { Link } from 'react-router-dom';

function fixImpactText(fix) {
  if (!fix) return '';
  if (fix.new_blockers > 0) {
    return `Warning: creates ${fix.new_blockers} new gap${fix.new_blockers === 1 ? '' : 's'}`;
  }
  if (fix.new_warnings > 0) {
    return `Creates ${fix.new_warnings} warning${fix.new_warnings === 1 ? '' : 's'}`;
  }
  return 'Safe — creates no new problems';
}

export default function IssueCard({
  group,
  onHighlight,
  onApplyFix,
  onAcknowledgeGroup,
  applyingFixId = null,
  readOnly = false,
  canAcceptRisk = true,
  canManageSetup = true,
  isFocused = false,
}) {
  const [showOther, setShowOther] = useState(false);
  const [showAckForm, setShowAckForm] = useState(false);
  const [ackReason, setAckReason] = useState('');
  const [submittingAck, setSubmittingAck] = useState(false);

  const isOpen = group.state === 'OPEN';
  const rec = group.recommended_fix;
  const setupTarget = `/setup?tab=${encodeURIComponent(group.setup_target_tab || 'Assignments')}`;

  const stateBadge =
    group.state === 'RESOLVED'
      ? { text: 'Fixed', cls: 'bg-emerald-100 text-emerald-900 border-emerald-300' }
      : group.state === 'ACKNOWLEDGED'
        ? { text: 'Left as is', cls: 'bg-amber-100 text-amber-900 border-amber-300' }
        : group.severity === 'BLOCKER'
          ? { text: 'Blocks publishing', cls: 'bg-[#590907] text-[#E8D2B5] border-[#590907]' }
          : { text: 'Warning', cls: 'bg-[#E8D2B5] text-[#590907] border-[#590907]/30' };

  const handleConfirmAck = async (e) => {
    e.preventDefault();
    if (!ackReason.trim()) return;
    setSubmittingAck(true);
    try {
      await onAcknowledgeGroup(group, ackReason.trim());
      setShowAckForm(false);
      setAckReason('');
    } finally {
      setSubmittingAck(false);
    }
  };

  return (
    <div
      id={`problem-${group.group_id}`}
      className={`rounded-xl border bg-white p-5 shadow-sm transition ${
        isFocused
          ? 'border-[#590907] ring-2 ring-[#590907]/30'
          : 'border-[#A5A79B]/60'
      }`}
    >
      <div className="space-y-3">
        {/* Line 1: What is wrong */}
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="space-y-1 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold ${stateBadge.cls}`}>
                {stateBadge.text}
              </span>
              <h3 className="text-base font-bold text-[#2A1A19]">{group.title}</h3>
            </div>
            {/* Line 2: Why */}
            <p className="text-sm text-[#2A1A19]/80">{group.explanation}</p>
          </div>
        </div>

        {/* Accepted reason note when Left as is */}
        {group.state === 'ACKNOWLEDGED' && group.ack_reason && (
          <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-950">
            <span className="font-semibold">Reason left as is: </span>
            {group.ack_reason}
          </div>
        )}

        {/* Line 3: Recommended fix or Setup action */}
        {isOpen && group.kind === 'SETUP' && (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[#A5A79B]/50 bg-[#F8F5F0] px-4 py-3">
            <div className="text-xs text-[#2A1A19]/85">
              <span className="font-semibold text-[#590907]">How to fix: </span>
              Assign someone to cover this work in Team &amp; Rules.
            </div>
            {canManageSetup ? (
              <Link
                to={setupTarget}
                className="rounded-lg bg-emerald-700 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-800"
              >
                {group.setup_action_label || 'Fix in Team & Rules'}
              </Link>
            ) : (
              <button
                type="button"
                disabled
                title="Only the Operations Manager can change team setup."
                className="rounded-lg bg-[#A5A79B]/40 px-4 py-2 text-xs font-semibold text-[#2A1A19]/60 cursor-not-allowed"
              >
                {group.setup_action_label || 'Fix in Team & Rules'}
              </button>
            )}
          </div>
        )}

        {isOpen && group.kind === 'SCHEDULE' && rec && (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-emerald-200 bg-emerald-50/70 px-4 py-3">
            <div className="space-y-0.5 text-xs">
              <div className="font-semibold text-emerald-950">
                {`Recommended fix: ${rec.label}`}
              </div>
              <div className="text-emerald-900/80">
                {rec.preview || fixImpactText(rec)}
              </div>
            </div>
            {!readOnly && (
              <button
                type="button"
                disabled={applyingFixId === `${rec.issue_id}:${rec.id}`}
                onClick={() => onApplyFix(rec, group)}
                className="shrink-0 rounded-lg bg-emerald-700 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-800 disabled:opacity-50"
              >
                {applyingFixId === `${rec.issue_id}:${rec.id}` ? 'Applying...' : 'Apply this fix'}
              </button>
            )}
          </div>
        )}

        {/* Secondary row: See other options | Show on schedule | Leave as is */}
        <div className="flex flex-wrap items-center gap-2 pt-1">
          {isOpen && group.other_fixes?.length > 0 && (
            <button
              type="button"
              onClick={() => setShowOther((v) => !v)}
              className="rounded-md border border-[#A5A79B] bg-white px-3 py-1.5 text-xs font-semibold text-[#2A1A19] hover:bg-[#E8D2B5]/40"
            >
              {showOther ? 'Hide other options' : 'See other options'}
            </button>
          )}

          {group.highlight_cells?.length > 0 && (
            <button
              type="button"
              onClick={() => onHighlight(group)}
              className="rounded-md border border-[#A5A79B] bg-white px-3 py-1.5 text-xs font-semibold text-[#2A1A19] hover:bg-[#E8D2B5]/40"
            >
              Show on schedule
            </button>
          )}

          {isOpen && !readOnly && group.severity === 'BLOCKER' && (
            <button
              type="button"
              disabled={!canAcceptRisk}
              title={
                canAcceptRisk
                  ? 'Leave this gap unfixed with a written reason'
                  : 'Only the Operations Manager can accept an unfixed risk.'
              }
              onClick={() => setShowAckForm((v) => !v)}
              className="rounded-md border border-[#590907]/40 bg-[#E8D2B5]/60 px-3 py-1.5 text-xs font-semibold text-[#590907] hover:bg-[#E8D2B5] disabled:opacity-50 disabled:cursor-not-allowed"
            >
              Leave as is
            </button>
          )}
        </div>

        {/* Expanded Other Options */}
        {showOther && group.other_fixes?.length > 0 && (
          <div className="space-y-2 rounded-lg border border-[#A5A79B]/50 bg-[#F8F5F0] p-3">
            <div className="text-xs font-semibold text-[#590907]">Other ways to fix this</div>
            {group.other_fixes.map((opt) => (
              <div
                key={opt.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-[#A5A79B]/40 bg-white px-3 py-2 text-xs"
              >
                <div className="space-y-0.5">
                  <div className="font-semibold text-[#2A1A19]">{opt.label}</div>
                  <div className="text-[#2A1A19]/75">
                    {opt.preview ? `${opt.preview} · ` : ''}
                    <span
                      className={
                        opt.new_blockers > 0 ? 'font-semibold text-[#590907]' : 'text-emerald-800'
                      }
                    >
                      {fixImpactText(opt)}
                    </span>
                  </div>
                </div>
                {!readOnly && (
                  <button
                    type="button"
                    disabled={applyingFixId === `${opt.issue_id}:${opt.id}`}
                    onClick={() => onApplyFix(opt, group)}
                    className="rounded-md bg-[#590907] px-3 py-1.5 text-xs font-semibold text-[#E8D2B5] hover:bg-[#590907]/90 disabled:opacity-50"
                  >
                    {applyingFixId === `${opt.issue_id}:${opt.id}` ? 'Applying...' : 'Apply'}
                  </button>
                )}
              </div>
            ))}
          </div>
        )}

        {/* Inline Leave as is form */}
        {showAckForm && (
          <form
            onSubmit={handleConfirmAck}
            className="flex flex-wrap items-center gap-2 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs"
          >
            <label htmlFor={`ack-reason-${group.group_id}`} className="font-semibold text-amber-950">
              Why is it OK to leave this? (required)
            </label>
            <input
              id={`ack-reason-${group.group_id}`}
              type="text"
              required
              value={ackReason}
              onChange={(e) => setAckReason(e.target.value)}
              placeholder="Write a short reason..."
              className="flex-1 min-w-[200px] rounded border border-amber-300 bg-white px-2.5 py-1.5 text-xs text-[#2A1A19]"
            />
            <button
              type="submit"
              disabled={!ackReason.trim() || submittingAck}
              className="rounded-md bg-[#590907] px-3 py-1.5 text-xs font-semibold text-[#E8D2B5] disabled:opacity-50"
            >
              {submittingAck ? 'Saving...' : 'Save reason'}
            </button>
            <button
              type="button"
              onClick={() => {
                setShowAckForm(false);
                setAckReason('');
              }}
              className="rounded-md border border-[#A5A79B] bg-white px-2.5 py-1.5 text-xs text-[#2A1A19]"
            >
              Cancel
            </button>
          </form>
        )}
      </div>
    </div>
  );
}

IssueCard.propTypes = {
  group: PropTypes.object.isRequired,
  onHighlight: PropTypes.func.isRequired,
  onApplyFix: PropTypes.func.isRequired,
  onAcknowledgeGroup: PropTypes.func.isRequired,
  applyingFixId: PropTypes.string,
  readOnly: PropTypes.bool,
  canAcceptRisk: PropTypes.bool,
  canManageSetup: PropTypes.bool,
  isFocused: PropTypes.bool,
};

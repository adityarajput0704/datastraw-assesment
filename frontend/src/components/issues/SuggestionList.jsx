import React, { useState } from 'react';
import PropTypes from 'prop-types';
import Badge from '../common/Badge.jsx';
import { useApplySuggestion, useSuggestions } from '../../api/planHooks.js';
import { useRosterContext } from '../../state/RosterContext.jsx';

export default function SuggestionList({ planId, issue }) {
  const { pushToast } = useRosterContext();
  const [loaded, setLoaded] = useState(false);
  const [reason, setReason] = useState('');
  const { data: suggestions = [], isFetching } = useSuggestions(issue.id, loaded);
  const applyMut = useApplySuggestion(planId);

  const isGap =
    issue.code === 'COVERAGE_GAP' ||
    issue.code === 'UNAVOIDABLE_GAP' ||
    issue.code === 'PROCESS_UNSTAFFED' ||
    issue.code === 'PROCESS_UNDERSTAFFED';

  if (!isGap) return null;

  if (!loaded) {
    return (
      <button
        type="button"
        onClick={() => setLoaded(true)}
        className="rounded border border-[#590907]/40 bg-[#E8D2B5]/60 px-2.5 py-1 text-xs font-semibold text-[#590907] hover:bg-[#E8D2B5]"
      >
        See fix options
      </button>
    );
  }

  return (
    <div className="space-y-2 border-t border-[#A5A79B]/30 pt-2">
      <div className="text-[11px] font-semibold uppercase tracking-wide text-[#590907]">
        Fix options (best first)
      </div>
      {isFetching ? (
        <div className="text-xs text-[#2A1A19]/70">Checking available people...</div>
      ) : (
        suggestions.map((sug, idx) => (
          <div
            key={sug.id}
            className="flex flex-wrap items-center justify-between gap-2 rounded border border-[#A5A79B]/50 bg-[#F8F5F0] p-2 text-xs"
          >
            <div className="space-y-0.5">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-bold text-[#590907]">#{idx + 1}</span>
                <span className="font-semibold text-[#2A1A19]">{sug.label}</span>
                <Badge color={sug.new_blockers === 0 ? 'green' : 'red'}>
                  {sug.new_blockers === 0 ? 'No new gaps' : `${sug.new_blockers} new gap(s)`}
                </Badge>
                {sug.issues_closed > 0 && (
                  <Badge color="blue">Fixes {sug.issues_closed}</Badge>
                )}
              </div>
              <div className="text-[#2A1A19]/75">{sug.description}</div>
              {sug.warning_labels?.length > 0 && (
                <div className="text-amber-700">{sug.warning_labels.join(' · ')}</div>
              )}
            </div>

            {sug.type === 'ACCEPT_RISK' ? (
              <div className="flex items-center gap-1.5">
                <input
                  type="text"
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  placeholder="Why is it OK to leave this?"
                  className="rounded border border-[#A5A79B] bg-white px-2 py-1 text-xs"
                />
                <button
                  type="button"
                  disabled={!reason.trim() || applyMut.isPending}
                  onClick={async () => {
                    try {
                      await applyMut.mutateAsync({
                        issue_id: issue.id,
                        suggestion_id: sug.id,
                        reason,
                      });
                      pushToast('Problem left as is with reason saved', 'info');
                    } catch (err) {
                      pushToast(err.message, 'error');
                    }
                  }}
                  className="rounded bg-[#590907] px-2.5 py-1 text-xs font-medium text-[#E8D2B5] disabled:opacity-50"
                >
                  Save reason
                </button>
              </div>
            ) : (
              <button
                type="button"
                disabled={applyMut.isPending}
                onClick={async () => {
                  try {
                    const res = await applyMut.mutateAsync({
                      issue_id: issue.id,
                      suggestion_id: sug.id,
                    });
                    pushToast(
                      `Applied fix (${res.issues_closed?.length || 0} day(s) fixed)`,
                      'success',
                    );
                  } catch (err) {
                    pushToast(err.message, 'error');
                  }
                }}
                className="rounded bg-emerald-700 px-3 py-1 text-xs font-semibold text-white hover:bg-emerald-800 disabled:opacity-50"
              >
                Apply
              </button>
            )}
          </div>
        ))
      )}
    </div>
  );
}

SuggestionList.propTypes = {
  planId: PropTypes.number.isRequired,
  issue: PropTypes.object.isRequired,
};

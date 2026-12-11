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
        className="rounded border border-indigo-300 bg-indigo-50 px-2.5 py-1 text-xs font-medium text-indigo-700 hover:bg-indigo-100"
      >
        Show Ranked Suggestions
      </button>
    );
  }

  return (
    <div className="space-y-2 border-t border-slate-100 pt-2">
      <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
        Ranked Fixes
      </div>
      {isFetching ? (
        <div className="text-xs text-slate-400">Simulating candidates...</div>
      ) : (
        suggestions.map((sug, idx) => (
          <div
            key={sug.id}
            className="flex flex-wrap items-center justify-between gap-2 rounded border border-slate-200 bg-slate-50 p-2 text-xs"
          >
            <div className="space-y-0.5">
              <div className="flex items-center gap-2">
                <span className="font-bold text-slate-700">#{idx + 1}</span>
                <span className="font-semibold text-slate-900">{sug.label}</span>
                <Badge color={sug.new_blockers === 0 ? 'green' : 'red'}>
                  {sug.new_blockers} new blockers
                </Badge>
                {sug.issues_closed > 0 && (
                  <Badge color="blue">Closes {sug.issues_closed}</Badge>
                )}
              </div>
              <div className="text-slate-600">{sug.description}</div>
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
                  placeholder="Accept reason..."
                  className="rounded border border-slate-300 bg-white px-2 py-1 text-xs"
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
                      pushToast('Gap accepted with reason', 'info');
                    } catch (err) {
                      pushToast(err.message, 'error');
                    }
                  }}
                  className="rounded bg-amber-600 px-2.5 py-1 text-xs font-medium text-white disabled:opacity-50"
                >
                  Accept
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
                      `Applied ${sug.type}: closed ${res.issues_closed?.length || 0} issue(s)`,
                      'success',
                    );
                  } catch (err) {
                    pushToast(err.message, 'error');
                  }
                }}
                className="rounded bg-slate-900 px-3 py-1 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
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

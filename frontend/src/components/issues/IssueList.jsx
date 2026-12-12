import React from 'react';
import PropTypes from 'prop-types';
import IssueCard from './IssueCard.jsx';

export default function IssueList({
  groups,
  onHighlight,
  onApplyFix,
  onAcknowledgeGroup,
  applyingFixId = null,
  readOnly = false,
  canAcceptRisk = true,
  canManageSetup = true,
  focusGroupId = null,
  emptyMessage = 'No problems found here. Everything looks good!',
}) {
  if (!groups || groups.length === 0) {
    return (
      <div className="rounded-xl border border-[#A5A79B]/50 bg-white p-8 text-center text-sm text-[#2A1A19]/75">
        {emptyMessage}
      </div>
    );
  }
  return (
    <div className="space-y-3">
      {groups.map((group) => (
        <IssueCard
          key={group.group_id}
          group={group}
          onHighlight={onHighlight}
          onApplyFix={onApplyFix}
          onAcknowledgeGroup={onAcknowledgeGroup}
          applyingFixId={applyingFixId}
          readOnly={readOnly}
          canAcceptRisk={canAcceptRisk}
          canManageSetup={canManageSetup}
          isFocused={Boolean(focusGroupId && focusGroupId === group.group_id)}
        />
      ))}
    </div>
  );
}

IssueList.propTypes = {
  groups: PropTypes.array.isRequired,
  onHighlight: PropTypes.func.isRequired,
  onApplyFix: PropTypes.func.isRequired,
  onAcknowledgeGroup: PropTypes.func.isRequired,
  applyingFixId: PropTypes.string,
  readOnly: PropTypes.bool,
  canAcceptRisk: PropTypes.bool,
  canManageSetup: PropTypes.bool,
  focusGroupId: PropTypes.string,
  emptyMessage: PropTypes.string,
};

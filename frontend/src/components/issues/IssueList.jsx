import React from 'react';
import PropTypes from 'prop-types';
import IssueCard from './IssueCard.jsx';
import { plainIssueTitle } from '../../utils/issueLabels.js';

export function groupIssuesByCause(issues) {
  const groups = new Map();
  for (const iss of issues) {
    const cause = iss.details?.cause || iss.code;
    const key = `${iss.code}|${cause}|${iss.process_id || ''}|${iss.employee_id || ''}`;
    if (!groups.has(key)) {
      const subject = iss.process_name || iss.employee_name || iss.brand_name || 'Schedule';
      groups.set(key, {
        key,
        title: `${subject} — ${plainIssueTitle(iss.code)}`,
        items: [],
      });
    }
    groups.get(key).items.push(iss);
  }
  return Array.from(groups.values()).map((g) => ({
    ...g,
    title:
      g.items.length > 1
        ? `${g.items[0].process_name || g.items[0].employee_name || 'Schedule'} has ${g.items.length} days with ${plainIssueTitle(g.items[0].code).toLowerCase()}`
        : g.title,
  }));
}

export default function IssueList({
  issues,
  onHighlight,
  onAcknowledge,
  renderSuggestions,
}) {
  const groups = groupIssuesByCause(issues);
  if (groups.length === 0) {
    return (
      <div className="rounded-xl border border-[#A5A79B]/50 bg-white p-8 text-center text-sm text-[#2A1A19]/70">
        No issues match the selected filters.
      </div>
    );
  }
  return (
    <div className="space-y-3">
      {groups.map((group) => (
        <IssueCard
          key={group.key}
          group={group}
          onHighlight={onHighlight}
          onAcknowledge={onAcknowledge}
          renderSuggestions={renderSuggestions}
        />
      ))}
    </div>
  );
}

IssueList.propTypes = {
  issues: PropTypes.array.isRequired,
  onHighlight: PropTypes.func.isRequired,
  onAcknowledge: PropTypes.func.isRequired,
  renderSuggestions: PropTypes.func,
};

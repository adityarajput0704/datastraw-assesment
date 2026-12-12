const PLAIN_TITLES = {
  COVERAGE_GAP: 'Nobody working for client',
  UNAVOIDABLE_GAP: 'Nobody available (leave or day off)',
  PROCESS_UNSTAFFED: 'Nobody is assigned to this work',
  PROCESS_UNDERSTAFFED: 'Need more staff assigned',
  WORK_ON_LEAVE: 'Scheduled to work during leave',
  BACKUP_OVERALLOCATED: 'Backup helping too many clients at once',
  OVERLAPPING_SHIFT: 'Overlapping client shift times',
  WEEKLY_OFF_MISSING: 'Missing weekly day off',
  MAX_CONSECUTIVE_EXCEEDED: 'Too many working days in a row',
  COMP_OFF_OWED: 'Comp-off day owed for call-in',
  COMP_OFF_BALANCE_NEGATIVE: 'Comp-off taken without balance',
  CARRY_IN_MISSING: 'No previous month history found',
  SPOF_RISK: 'Only one person assigned (risky)',
  PENDING_LEAVE_RISK: 'Pending leave would leave a gap',
  WORK_ON_CLOSED_DAY: 'Scheduled on a closed day',
  PREFERENCE_NOT_MET: 'Preferred day off moved to cover client',
  FAIRNESS_IMBALANCE: 'Uneven weekend shifts in team',
  STALE_PLAN: 'Team or leave data changed — check again',
};

export function plainIssueTitle(code) {
  return PLAIN_TITLES[code] || code.replaceAll('_', ' ');
}

export function plainSeverityLabel(severity) {
  if (severity === 'BLOCKER') return 'Blocks publishing';
  if (severity === 'WARNING') return 'Warning';
  return 'Note';
}

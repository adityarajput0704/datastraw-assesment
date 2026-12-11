const PLAIN_TITLES = {
  COVERAGE_GAP: 'Missing Staff for Client',
  UNAVOIDABLE_GAP: 'Nobody Available (Leave / Unavoidable)',
  PROCESS_UNSTAFFED: 'No Staff Assigned to Process',
  PROCESS_UNDERSTAFFED: 'Not Enough Staff Assigned',
  WORK_ON_LEAVE: 'Scheduled to Work During Leave',
  BACKUP_OVERALLOCATED: 'Backup Assigned to Too Many Processes',
  OVERLAPPING_SHIFT: 'Overlapping Brand Shift Times',
  WEEKLY_OFF_MISSING: 'Missing Weekly Rest Day',
  MAX_CONSECUTIVE_EXCEEDED: 'Too Many Work Days in a Row',
  COMP_OFF_OWED: 'Comp-Off Owed for Call-In',
  COMP_OFF_BALANCE_NEGATIVE: 'Comp-Off Taken Without Balance',
  CARRY_IN_MISSING: 'No Previous Month Roster History',
  SPOF_RISK: 'Single-Person Dependency',
  PENDING_LEAVE_RISK: 'Pending Leave Would Create a Gap',
  WORK_ON_CLOSED_DAY: 'Working on a Closed Day',
  PREFERENCE_NOT_MET: 'Preferred Off Day Changed for Coverage',
  FAIRNESS_IMBALANCE: 'Uneven Weekend Shifts in Team',
  STALE_PLAN: 'Data Changed — Re-check Needed',
};

export function plainIssueTitle(code) {
  return PLAIN_TITLES[code] || code.replaceAll('_', ' ');
}

export function plainSeverityLabel(severity) {
  if (severity === 'BLOCKER') return 'Must Fix';
  if (severity === 'WARNING') return 'Warning';
  return 'Info';
}

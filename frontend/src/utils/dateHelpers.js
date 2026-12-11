import { format, parseISO } from 'date-fns';

export const WEEKDAY_NAMES = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

/**
 * Format an ISO date string as "14 Mar".
 * @param {string | null | undefined} isoDate
 * @returns {string}
 */
export function formatShortDate(isoDate) {
  if (!isoDate) return '';
  try {
    return format(parseISO(isoDate), 'd MMM');
  } catch {
    return isoDate;
  }
}

/**
 * Return weekday label (0=Mon .. 6=Sun).
 * @param {number} wd
 * @returns {string}
 */
export function weekdayLabel(wd) {
  return WEEKDAY_NAMES[wd] || '';
}

/**
 * Format YYYY-MM as "March 2026".
 * @param {string} month
 * @returns {string}
 */
export function formatMonthLabel(month) {
  if (!month) return '';
  try {
    return format(parseISO(`${month}-01`), 'MMMM yyyy');
  } catch {
    return month;
  }
}

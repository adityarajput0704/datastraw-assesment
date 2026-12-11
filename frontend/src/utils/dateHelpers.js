import { format, parseISO } from 'date-fns';

export const WEEKDAY_NAMES = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

/**
 * Return local current YYYY-MM string (e.g. "2026-12").
 * @returns {string}
 */
export function getCurrentMonth() {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, '0');
  return `${y}-${m}`;
}

/**
 * Return true if month (YYYY-MM) is before current month.
 * @param {string} month
 * @returns {boolean}
 */
export function isPastMonth(month) {
  return Boolean(month) && month < getCurrentMonth();
}

/**
 * Shift a YYYY-MM string by delta months (-1 or +1).
 * @param {string} month
 * @param {number} delta
 * @returns {string}
 */
export function shiftMonth(month, delta) {
  const [yStr, mStr] = (month || getCurrentMonth()).split('-');
  const d = new Date(Number(yStr), Number(mStr) - 1 + delta, 1);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`;
}

/**
 * Format an ISO date string as "14 Dec".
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
 * Format YYYY-MM as "December 2026".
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

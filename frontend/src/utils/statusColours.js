export const STATUS_STYLES = {
  WORK: {
    label: 'Working',
    short: 'W',
    bg: 'bg-[#E8D2B5]/45 text-[#2A1A19] border-[#A5A79B]',
    badge: 'bg-[#E8D2B5] text-[#590907]',
  },
  WEEKLY_OFF: {
    label: 'Weekly off',
    short: 'WO',
    bg: 'bg-[#A5A79B]/25 text-[#2A1A19] border-[#A5A79B]',
    badge: 'bg-[#A5A79B]/35 text-[#2A1A19]',
  },
  NON_OPERATING_OFF: {
    label: 'Client closed',
    short: 'CO',
    bg: 'bg-[#A5A79B]/15 text-[#6E7065] border-[#A5A79B]/50',
    badge: 'bg-[#A5A79B]/20 text-[#595B52]',
  },
  HOLIDAY_OFF: {
    label: 'Public holiday',
    short: 'H',
    bg: 'bg-[#E8D2B5] text-[#590907] border-[#590907]/30',
    badge: 'bg-[#E8D2B5] text-[#590907]',
  },
  LEAVE: {
    label: 'Approved leave',
    short: 'L',
    bg: 'bg-[#590907]/15 text-[#590907] border-[#590907]/40',
    badge: 'bg-[#590907]/15 text-[#590907]',
  },
  COMP_OFF: {
    label: 'Comp-off day',
    short: 'CF',
    bg: 'bg-[#590907]/10 text-[#590907] border-[#A5A79B]',
    badge: 'bg-[#E8D2B5] text-[#590907]',
  },
};

export const SEVERITY_STYLES = {
  BLOCKER: 'bg-[#590907] text-[#E8D2B5] border-[#590907]',
  WARNING: 'bg-[#E8D2B5] text-[#590907] border-[#590907]/40',
  INFO: 'bg-[#A5A79B]/30 text-[#2A1A19] border-[#A5A79B]',
};

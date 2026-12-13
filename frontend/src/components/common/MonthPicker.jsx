import React from 'react';
import PropTypes from 'prop-types';
import { getCurrentMonth, isPastMonth, shiftMonth } from '../../utils/dateHelpers.js';

export default function MonthPicker({ value, onChange, label = 'Month' }) {
  const past = isPastMonth(value);
  const cur = getCurrentMonth();
  const tag = past ? 'Past · Read-only' : value === cur ? 'Current Month' : 'Future · Editable';

  return (
    <div className="inline-flex max-w-full flex-wrap items-center gap-1.5 rounded-lg border border-[#A5A79B] bg-white px-2 py-1 shadow-sm">
      <span className="text-xs font-semibold text-[#590907] px-1">{label}</span>
      <button
        type="button"
        onClick={() => onChange(shiftMonth(value, -1))}
        aria-label="Previous month"
        className="rounded px-1.5 py-0.5 text-xs font-bold text-[#590907] hover:bg-[#E8D2B5]/60"
      >
        ◀
      </button>
      <input
        type="month"
        value={value}
        onChange={(e) => e.target.value && onChange(e.target.value)}
        className="bg-transparent text-sm font-medium text-[#2A1A19] focus:outline-none"
      />
      <button
        type="button"
        onClick={() => onChange(shiftMonth(value, 1))}
        aria-label="Next month"
        className="rounded px-1.5 py-0.5 text-xs font-bold text-[#590907] hover:bg-[#E8D2B5]/60"
      >
        ▶
      </button>
      <span
        className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
          past
            ? 'bg-[#A5A79B]/30 text-[#2A1A19]'
            : 'bg-[#E8D2B5] text-[#590907]'
        }`}
      >
        {tag}
      </span>
    </div>
  );
}

MonthPicker.propTypes = {
  value: PropTypes.string.isRequired,
  onChange: PropTypes.func.isRequired,
  label: PropTypes.string,
};

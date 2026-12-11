import React from 'react';
import PropTypes from 'prop-types';

export default function MonthPicker({ value, onChange, label = 'Month' }) {
  return (
    <label className="inline-flex items-center gap-2 text-sm font-medium text-slate-700">
      <span>{label}</span>
      <input
        type="month"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-sm text-slate-900 shadow-sm focus:border-indigo-500 focus:outline-none"
      />
    </label>
  );
}

MonthPicker.propTypes = {
  value: PropTypes.string.isRequired,
  onChange: PropTypes.func.isRequired,
  label: PropTypes.string,
};

import React from 'react';
import { STATUS_STYLES } from '../../utils/statusColours.js';

export default function Legend() {
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 rounded-lg border border-[#A5A79B]/40 bg-white px-3 py-2 text-xs text-[#2A1A19]/85">
      {Object.entries(STATUS_STYLES).map(([key, st]) => (
        <span key={key} className="inline-flex items-center gap-1">
          <span className={`inline-block rounded border px-1.5 py-0.5 text-[11px] font-semibold ${st.bg}`}>
            {st.short}
          </span>
          <span>{st.label}</span>
        </span>
      ))}
      <span className="inline-flex items-center gap-1">
        <span className="inline-block rounded border border-dashed border-[#A5A79B] bg-[#F8F5F0] px-1.5 py-0.5 text-[11px] text-[#2A1A19]/50">
          ·
        </span>
        <span>Not employed</span>
      </span>
      <span className="inline-flex items-center gap-1">
        <span className="inline-block rounded border border-emerald-500 bg-emerald-50 px-1.5 py-0.5 text-[11px] font-semibold text-emerald-900">
          W+
        </span>
        <span>Covering another client</span>
      </span>
      <span className="inline-flex items-center gap-1">
        <span>🔒</span>
        <span>Locked by you</span>
      </span>
      <span className="inline-flex items-center gap-1">
        <span className="inline-block h-2.5 w-2.5 rounded-full bg-red-600" />
        <span>Problem on this day</span>
      </span>
      <span className="inline-flex items-center gap-1">
        <span className="inline-block h-2.5 w-2.5 rounded-full bg-amber-400 border border-amber-700" />
        <span>Warning</span>
      </span>
    </div>
  );
}

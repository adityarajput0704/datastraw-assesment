import React from 'react';
import { STATUS_STYLES } from '../../utils/statusColours.js';

export default function Legend() {
  return (
    <div className="flex flex-wrap items-center gap-3 text-xs text-[#2A1A19]/80">
      {Object.entries(STATUS_STYLES).map(([key, st]) => (
        <span key={key} className="inline-flex items-center gap-1.5">
          <span className={`inline-block rounded border px-1.5 py-0.5 font-semibold ${st.bg}`}>
            {st.short}
          </span>
          <span>{st.label}</span>
        </span>
      ))}
      <span className="inline-flex items-center gap-1">
        <span className="inline-block h-2 w-2 rounded-full bg-[#590907]" />
        <span>Must Fix</span>
      </span>
      <span className="inline-flex items-center gap-1">
        <span className="inline-block h-2 w-2 rounded-full bg-[#E8D2B5] border border-[#590907]" />
        <span>Warning</span>
      </span>
      <span className="inline-flex items-center gap-1">
        <span>🔒 Locked</span>
      </span>
    </div>
  );
}

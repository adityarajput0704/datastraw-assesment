import React from 'react';
import PropTypes from 'prop-types';

const VIEWS = [
  { id: 'company', label: 'Everyone (by Team)' },
  { id: 'pod', label: 'One Team' },
  { id: 'brand', label: 'One Brand' },
  { id: 'process', label: 'One Process' },
  { id: 'employee', label: 'One Person' },
];

export default function ViewTabs({
  view,
  onViewChange,
  filters,
  onFilterChange,
  pods,
  brands,
  processes,
  employees,
}) {
  return (
    <div className="flex flex-wrap items-center gap-3">
      <div className="inline-flex flex-wrap rounded-lg border border-[#A5A79B] bg-white p-1 shadow-sm">
        {VIEWS.map((v) => (
          <button
            key={v.id}
            type="button"
            onClick={() => onViewChange(v.id)}
            className={`rounded-md px-3 py-1 text-xs font-semibold transition ${
              view === v.id
                ? 'bg-[#590907] text-[#E8D2B5]'
                : 'text-[#2A1A19]/80 hover:bg-[#E8D2B5]/50 hover:text-[#590907]'
            }`}
          >
            {v.label}
          </button>
        ))}
      </div>

      {view === 'pod' && (
        <select
          aria-label="Select pod"
          value={filters.podId}
          onChange={(e) => onFilterChange({ podId: e.target.value })}
          className="rounded-md border border-[#A5A79B] bg-white px-2.5 py-1.5 text-sm text-[#2A1A19]"
        >
          <option value="">All Teams</option>
          {pods.map((p) => (
            <option key={p.id} value={String(p.id)}>
              Team {p.name}
            </option>
          ))}
        </select>
      )}

      {view === 'brand' && (
        <select
          aria-label="Select brand"
          value={filters.brandId}
          onChange={(e) => onFilterChange({ brandId: e.target.value })}
          className="rounded-md border border-[#A5A79B] bg-white px-2.5 py-1.5 text-sm text-[#2A1A19]"
        >
          <option value="">Choose Brand</option>
          {brands.map((b) => (
            <option key={b.id} value={String(b.id)}>
              {b.name}
            </option>
          ))}
        </select>
      )}

      {view === 'process' && (
        <select
          aria-label="Select process"
          value={filters.processId}
          onChange={(e) => onFilterChange({ processId: e.target.value })}
          className="rounded-md border border-[#A5A79B] bg-white px-2.5 py-1.5 text-sm text-[#2A1A19]"
        >
          <option value="">Choose Process</option>
          {processes.map((p) => (
            <option key={p.id} value={String(p.id)}>
              {p.name}
            </option>
          ))}
        </select>
      )}

      {view === 'employee' && (
        <select
          aria-label="Select employee"
          value={filters.employeeId}
          onChange={(e) => onFilterChange({ employeeId: e.target.value })}
          className="rounded-md border border-[#A5A79B] bg-white px-2.5 py-1.5 text-sm text-[#2A1A19]"
        >
          <option value="">Choose Person</option>
          {employees.map((e) => (
            <option key={e.id} value={String(e.id)}>
              {e.code} — {e.name}
            </option>
          ))}
        </select>
      )}
    </div>
  );
}

ViewTabs.propTypes = {
  view: PropTypes.string.isRequired,
  onViewChange: PropTypes.func.isRequired,
  filters: PropTypes.object.isRequired,
  onFilterChange: PropTypes.func.isRequired,
  pods: PropTypes.array.isRequired,
  brands: PropTypes.array.isRequired,
  processes: PropTypes.array.isRequired,
  employees: PropTypes.array.isRequired,
};

import React from 'react';
import PropTypes from 'prop-types';

const VIEWS = [
  { id: 'company', label: 'Everyone (by team)' },
  { id: 'pod', label: 'One team' },
  { id: 'brand', label: 'One client' },
  {
    id: 'process',
    label: 'One process',
    hint: 'A process is a type of work for a client, for example Customer Support',
  },
  { id: 'employee', label: 'One person' },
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
  role = 'OPS_MANAGER',
}) {
  return (
    <div className="flex flex-wrap items-center gap-3">
      <div className="inline-flex flex-wrap rounded-lg border border-[#A5A79B] bg-white p-1 shadow-sm">
        {VIEWS.map((v) => {
          const disabled = role === 'POD_LEAD' && v.id === 'company';
          return (
            <button
              key={v.id}
              type="button"
              disabled={disabled}
              title={disabled ? 'Team Leads can only view their own team.' : v.hint}
              onClick={() => !disabled && onViewChange(v.id)}
              className={`rounded-md px-3 py-1 text-xs font-semibold transition ${
                view === v.id
                  ? 'bg-[#590907] text-[#E8D2B5]'
                  : disabled
                    ? 'text-[#2A1A19]/35 cursor-not-allowed'
                    : 'text-[#2A1A19]/80 hover:bg-[#E8D2B5]/50 hover:text-[#590907]'
              }`}
            >
              {v.label}
            </button>
          );
        })}
      </div>

      {view === 'pod' && (
        <select
          aria-label="Select team"
          value={filters.podId}
          onChange={(e) => onFilterChange({ podId: e.target.value })}
          className="rounded-md border border-[#A5A79B] bg-white px-2.5 py-1.5 text-sm text-[#2A1A19]"
        >
          <option value="">All teams</option>
          {pods.map((p) => (
            <option key={p.id} value={String(p.id)}>
              Team {p.name}
            </option>
          ))}
        </select>
      )}

      {view === 'brand' && (
        <select
          aria-label="Select client"
          value={filters.brandId}
          onChange={(e) => onFilterChange({ brandId: e.target.value })}
          className="rounded-md border border-[#A5A79B] bg-white px-2.5 py-1.5 text-sm text-[#2A1A19]"
        >
          <option value="">Choose client</option>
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
          <option value="">Choose process</option>
          {processes.map((p) => (
            <option key={p.id} value={String(p.id)}>
              {p.name}
            </option>
          ))}
        </select>
      )}

      {view === 'employee' && (
        <select
          aria-label="Select person"
          value={filters.employeeId}
          onChange={(e) => onFilterChange({ employeeId: e.target.value })}
          className="rounded-md border border-[#A5A79B] bg-white px-2.5 py-1.5 text-sm text-[#2A1A19]"
        >
          <option value="">Choose person</option>
          {employees.map((e) => (
            <option key={e.id} value={String(e.id)}>
              {e.name}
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
  role: PropTypes.string,
};

import React from 'react';
import PropTypes from 'prop-types';

const VIEWS = [
  { id: 'company', label: 'Company' },
  { id: 'pod', label: 'Pod' },
  { id: 'brand', label: 'Brand' },
  { id: 'process', label: 'Process' },
  { id: 'employee', label: 'Employee' },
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
      <div className="inline-flex rounded-lg border border-slate-200 bg-white p-1 shadow-sm">
        {VIEWS.map((v) => (
          <button
            key={v.id}
            type="button"
            onClick={() => onViewChange(v.id)}
            className={`rounded-md px-3 py-1 text-xs font-semibold transition ${
              view === v.id
                ? 'bg-slate-900 text-white'
                : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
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
          className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-sm"
        >
          <option value="">All Pods</option>
          {pods.map((p) => (
            <option key={p.id} value={String(p.id)}>
              {p.name}
            </option>
          ))}
        </select>
      )}

      {view === 'brand' && (
        <select
          aria-label="Select brand"
          value={filters.brandId}
          onChange={(e) => onFilterChange({ brandId: e.target.value })}
          className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-sm"
        >
          <option value="">Select Brand</option>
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
          className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-sm"
        >
          <option value="">Select Process</option>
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
          className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-sm"
        >
          <option value="">Select Employee</option>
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

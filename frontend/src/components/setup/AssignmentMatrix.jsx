import React, { useState } from 'react';
import PropTypes from 'prop-types';
import { z } from 'zod';
import Modal from '../common/Modal.jsx';
import EntityForm from './EntityForm.jsx';
import EntityTable from './EntityTable.jsx';
import { apiFetch } from '../../api/client.js';
import { useResourceMutation } from '../../api/masterHooks.js';
import { useRosterContext } from '../../state/RosterContext.jsx';
import { formatPlainDate } from '../../utils/dateHelpers.js';

const assignmentSchema = z.object({
  employee_id: z.coerce.number().int().positive('Select person'),
  process_id: z.coerce.number().int().positive('Select work type'),
  type: z.enum(['PRIMARY', 'SHARED', 'BACKUP']),
  allocation_pct: z.coerce.number().int().min(0).max(100),
  start_date: z.string().min(10, 'Start date required'),
  end_date: z.string().optional(),
  shift_start: z.string().optional(),
  shift_end: z.string().optional(),
});

const ASSIGNMENT_TYPE_INFO = {
  PRIMARY: {
    label: 'Main',
    cls: 'bg-emerald-100 text-emerald-900 border-emerald-300',
    tip: 'Always covers this work when working',
  },
  SHARED: {
    label: 'Shared',
    cls: 'bg-blue-100 text-blue-900 border-blue-300',
    tip: 'Splits time across shared work',
  },
  BACKUP: {
    label: 'Backup',
    cls: 'bg-[#E8D2B5] text-[#590907] border-[#590907]/30',
    tip: 'Only fills gaps when the main person is off',
  },
};

export default function AssignmentMatrix({ assignments, employees, processes }) {
  const { pushToast } = useRosterContext();
  const mut = useResourceMutation('assignments');
  const [openAdd, setOpenAdd] = useState(false);
  const [pendingDelete, setPendingDelete] = useState(null);

  const empMap = Object.fromEntries(employees.map((e) => [e.id, e]));
  const procMap = Object.fromEntries(processes.map((p) => [p.id, p]));

  const handleRequestDelete = async (row) => {
    try {
      const check = await apiFetch(`/assignments/${row.id}?dry_run=true`, { method: 'DELETE' });
      setPendingDelete({ row, unstaffed: check.unstaffed_processes || [] });
    } catch (e) {
      pushToast(e.message, 'error');
    }
  };

  const confirmDelete = async () => {
    if (!pendingDelete) return;
    try {
      await mut.mutateAsync({ method: 'DELETE', id: pendingDelete.row.id });
      pushToast('Assignment removed', 'success');
      setPendingDelete(null);
    } catch (e) {
      pushToast(e.message, 'error');
    }
  };

  const handleCreate = async (vals) => {
    try {
      await mut.mutateAsync({
        method: 'POST',
        body: {
          ...vals,
          end_date: vals.end_date || null,
          shift_start: vals.shift_start || null,
          shift_end: vals.shift_end || null,
        },
      });
      pushToast('Assignment saved', 'success');
      setOpenAdd(false);
    } catch (e) {
      pushToast(e.message, 'error');
    }
  };

  const columns = [
    {
      key: 'employee',
      label: 'Person',
      render: (r) => empMap[r.employee_id]?.name || r.employee_id,
    },
    {
      key: 'process',
      label: 'Client work',
      render: (r) => procMap[r.process_id]?.name || r.process_id,
    },
    {
      key: 'type',
      label: 'Role',
      render: (r) => {
        const meta = ASSIGNMENT_TYPE_INFO[r.type] || {
          label: r.type,
          cls: 'bg-slate-100 text-slate-700 border-slate-200',
          tip: '',
        };
        return (
          <span
            title={meta.tip}
            className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold ${meta.cls}`}
          >
            {meta.label}
          </span>
        );
      },
    },
    { key: 'allocation_pct', label: 'Time split %' },
    {
      key: 'dates',
      label: 'Active dates',
      render: (r) =>
        `${formatPlainDate(r.start_date)} to ${r.end_date ? formatPlainDate(r.end_date) : 'ongoing'}`,
    },
  ];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[#A5A79B]/40 bg-[#F8F5F0] px-4 py-2.5 text-xs text-[#2A1A19]/85">
        <div className="flex flex-wrap items-center gap-4">
          <span title={ASSIGNMENT_TYPE_INFO.PRIMARY.tip}>
            <strong className="text-[#590907]">Main:</strong> {ASSIGNMENT_TYPE_INFO.PRIMARY.tip}
          </span>
          <span title={ASSIGNMENT_TYPE_INFO.SHARED.tip}>
            <strong className="text-[#590907]">Shared:</strong> {ASSIGNMENT_TYPE_INFO.SHARED.tip}
          </span>
          <span title={ASSIGNMENT_TYPE_INFO.BACKUP.tip}>
            <strong className="text-[#590907]">Backup:</strong> {ASSIGNMENT_TYPE_INFO.BACKUP.tip}
          </span>
        </div>
        <button
          type="button"
          onClick={() => setOpenAdd(true)}
          className="rounded-md bg-[#590907] px-3 py-1.5 text-xs font-semibold text-[#E8D2B5] hover:bg-[#590907]/90"
        >
          Add Assignment
        </button>
      </div>

      <EntityTable columns={columns} rows={assignments} onDelete={handleRequestDelete} />

      <Modal open={openAdd} title="Assign someone to client work" onClose={() => setOpenAdd(false)}>
        <EntityForm
          schema={assignmentSchema}
          defaultValues={{
            employee_id: employees[0]?.id || '',
            process_id: processes[0]?.id || '',
            type: 'PRIMARY',
            allocation_pct: 100,
            start_date: '2026-12-01',
            end_date: '',
            shift_start: '',
            shift_end: '',
          }}
          fields={[
            {
              name: 'employee_id',
              label: 'Person',
              type: 'select',
              options: employees.map((e) => ({ value: e.id, label: e.name })),
            },
            {
              name: 'process_id',
              label: 'Client work type',
              type: 'select',
              options: processes.map((p) => ({ value: p.id, label: p.name })),
            },
            {
              name: 'type',
              label: 'Assignment type',
              type: 'select',
              options: [
                { value: 'PRIMARY', label: 'Main (always covers this work when working)' },
                { value: 'SHARED', label: 'Shared (splits time across shared work)' },
                { value: 'BACKUP', label: 'Backup (only fills gaps)' },
              ],
            },
            { name: 'allocation_pct', label: 'Time split %', type: 'number' },
            { name: 'start_date', label: 'Start Date', type: 'date' },
            { name: 'end_date', label: 'End Date (optional)', type: 'date' },
            { name: 'shift_start', label: 'Shift Start (optional)', type: 'time' },
            { name: 'shift_end', label: 'Shift End (optional)', type: 'time' },
          ]}
          onSubmit={handleCreate}
          onCancel={() => setOpenAdd(false)}
          submitting={mut.isPending}
        />
      </Modal>

      <Modal
        open={Boolean(pendingDelete)}
        title="Confirm Assignment Removal"
        onClose={() => setPendingDelete(null)}
        footer={
          <>
            <button
              type="button"
              onClick={() => setPendingDelete(null)}
              className="rounded-md border border-[#A5A79B] px-3 py-1.5 text-sm font-medium text-[#2A1A19]"
            >
              Cancel
            </button>
            <button
              type="button"
              onClick={confirmDelete}
              className="rounded-md bg-rose-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-rose-700"
            >
              Remove Assignment
            </button>
          </>
        }
      >
        {pendingDelete && (
          <div className="space-y-3 text-sm text-[#2A1A19]">
            <p>
              Remove{' '}
              <strong>{empMap[pendingDelete.row.employee_id]?.name}</strong> from{' '}
              <strong>{procMap[pendingDelete.row.process_id]?.name}</strong>?
            </p>
            {pendingDelete.unstaffed.length > 0 && (
              <div className="rounded-md border border-amber-200 bg-amber-50 p-3 text-amber-900">
                Warning: Removing this leaves{' '}
                <strong>
                  {pendingDelete.unstaffed.map((u) => u.process_name).join(', ')}
                </strong>{' '}
                with nobody assigned.
              </div>
            )}
          </div>
        )}
      </Modal>
    </div>
  );
}

AssignmentMatrix.propTypes = {
  assignments: PropTypes.array.isRequired,
  employees: PropTypes.array.isRequired,
  processes: PropTypes.array.isRequired,
};

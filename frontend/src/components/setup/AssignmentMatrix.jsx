import React, { useState } from 'react';
import PropTypes from 'prop-types';
import { z } from 'zod';
import Badge from '../common/Badge.jsx';
import Modal from '../common/Modal.jsx';
import EntityForm from './EntityForm.jsx';
import EntityTable from './EntityTable.jsx';
import { apiFetch } from '../../api/client.js';
import { useResourceMutation } from '../../api/masterHooks.js';
import { useRosterContext } from '../../state/RosterContext.jsx';

const assignmentSchema = z.object({
  employee_id: z.coerce.number().int().positive('Select employee'),
  process_id: z.coerce.number().int().positive('Select process'),
  type: z.enum(['PRIMARY', 'SHARED', 'BACKUP']),
  allocation_pct: z.coerce.number().int().min(0).max(100),
  start_date: z.string().min(10, 'Start date required'),
  end_date: z.string().optional(),
  shift_start: z.string().optional(),
  shift_end: z.string().optional(),
});

export default function AssignmentMatrix({ assignments, employees, processes }) {
  const { pushToast } = useRosterContext();
  const mut = useResourceMutation('assignments');
  const [openAdd, setOpenAdd] = useState(false);
  const [pendingDelete, setPendingDelete] = useState(null); // { row, unstaffed }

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
      pushToast('Assignment deleted', 'success');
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
      pushToast('Assignment created', 'success');
      setOpenAdd(false);
    } catch (e) {
      pushToast(e.message, 'error');
    }
  };

  const columns = [
    {
      key: 'employee',
      label: 'Employee',
      render: (r) => empMap[r.employee_id]?.name || r.employee_id,
    },
    {
      key: 'process',
      label: 'Process',
      render: (r) => procMap[r.process_id]?.name || r.process_id,
    },
    {
      key: 'type',
      label: 'Type',
      render: (r) => (
        <Badge color={r.type === 'PRIMARY' ? 'green' : r.type === 'BACKUP' ? 'purple' : 'blue'}>
          {r.type}
        </Badge>
      ),
    },
    { key: 'allocation_pct', label: 'Alloc %' },
    {
      key: 'dates',
      label: 'Effective Dates',
      render: (r) => `${r.start_date} → ${r.end_date || 'ongoing'}`,
    },
  ];

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <p className="text-sm text-slate-600">
          Links employees to processes as PRIMARY, SHARED, or BACKUP.
        </p>
        <button
          type="button"
          onClick={() => setOpenAdd(true)}
          className="rounded-md bg-slate-900 px-3 py-1.5 text-sm font-medium text-white hover:bg-slate-800"
        >
          Add Assignment
        </button>
      </div>

      <EntityTable columns={columns} rows={assignments} onDelete={handleRequestDelete} />

      <Modal open={openAdd} title="New Assignment" onClose={() => setOpenAdd(false)}>
        <EntityForm
          schema={assignmentSchema}
          defaultValues={{
            employee_id: employees[0]?.id || '',
            process_id: processes[0]?.id || '',
            type: 'PRIMARY',
            allocation_pct: 100,
            start_date: '2026-03-01',
            end_date: '',
            shift_start: '',
            shift_end: '',
          }}
          fields={[
            {
              name: 'employee_id',
              label: 'Employee',
              type: 'select',
              options: employees.map((e) => ({ value: e.id, label: `${e.code} — ${e.name}` })),
            },
            {
              name: 'process_id',
              label: 'Process',
              type: 'select',
              options: processes.map((p) => ({ value: p.id, label: p.name })),
            },
            {
              name: 'type',
              label: 'Type',
              type: 'select',
              options: [
                { value: 'PRIMARY', label: 'PRIMARY' },
                { value: 'SHARED', label: 'SHARED' },
                { value: 'BACKUP', label: 'BACKUP' },
              ],
            },
            { name: 'allocation_pct', label: 'Allocation %', type: 'number' },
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
              className="rounded-md border border-slate-300 px-3 py-1.5 text-sm font-medium text-slate-700"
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
          <div className="space-y-3 text-sm text-slate-700">
            <p>
              Remove{' '}
              <strong>{empMap[pendingDelete.row.employee_id]?.name}</strong> from{' '}
              <strong>{procMap[pendingDelete.row.process_id]?.name}</strong>?
            </p>
            {pendingDelete.unstaffed.length > 0 && (
              <div className="rounded-md border border-amber-200 bg-amber-50 p-3 text-amber-900">
                Warning: Removing this assignment will leave{' '}
                <strong>
                  {pendingDelete.unstaffed.map((u) => u.process_name).join(', ')}
                </strong>{' '}
                with no assigned staff.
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

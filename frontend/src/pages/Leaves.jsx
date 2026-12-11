import React, { useState } from 'react';
import { z } from 'zod';
import Badge from '../components/common/Badge.jsx';
import Modal from '../components/common/Modal.jsx';
import ImpactPreview from '../components/issues/ImpactPreview.jsx';
import EntityForm from '../components/setup/EntityForm.jsx';
import EntityTable from '../components/setup/EntityTable.jsx';
import { useEmployees, useLeaves, useResourceMutation } from '../api/masterHooks.js';
import { useImpactPreview, usePlans } from '../api/planHooks.js';
import { useRosterContext } from '../state/RosterContext.jsx';

const leaveSchema = z
  .object({
    employee_id: z.coerce.number().int().positive('Select employee'),
    start_date: z.string().min(10, 'Start date required'),
    end_date: z.string().min(10, 'End date required'),
    type: z.enum(['PLANNED_LEAVE', 'SICK', 'COMP_OFF', 'UNPAID']),
    reason: z.string().optional(),
  })
  .refine((d) => d.end_date >= d.start_date, {
    message: 'End date must be on or after start date',
    path: ['end_date'],
  });

const STATUS_BADGE = {
  APPROVED: 'green',
  PENDING: 'amber',
  REJECTED: 'red',
  CANCELLED: 'gray',
};

export default function Leaves() {
  const { state, pushToast } = useRosterContext();
  const [statusFilter, setStatusFilter] = useState('');
  const [openCreate, setOpenCreate] = useState(false);
  const [impactModal, setImpactModal] = useState(null); // { leave, data }

  const { data: employees = [] } = useEmployees();
  const { data: leaves = [] } = useLeaves(statusFilter ? { status: statusFilter } : {});
  const { data: plans = [] } = usePlans(state.month);
  const activePlan = plans.find((p) => p.id === state.selectedPlanId) || plans[0] || null;
  const leaveMut = useResourceMutation('leaves');
  const impactMut = useImpactPreview(activePlan?.id);

  const empMap = Object.fromEntries(employees.map((e) => [e.id, e]));

  const handleStatusChange = async (leave, nextStatus) => {
    try {
      await leaveMut.mutateAsync({
        method: 'PATCH',
        id: leave.id,
        body: { status: nextStatus },
      });
      pushToast(`Leave #${leave.id} marked ${nextStatus}`, 'success');
    } catch (e) {
      pushToast(e.message, 'error');
    }
  };

  const columns = [
    {
      key: 'employee_id',
      label: 'Employee',
      render: (r) => empMap[r.employee_id]?.name || r.employee_id,
    },
    { key: 'start_date', label: 'Start' },
    { key: 'end_date', label: 'End' },
    { key: 'type', label: 'Type' },
    {
      key: 'status',
      label: 'Status',
      render: (r) => <Badge color={STATUS_BADGE[r.status] || 'gray'}>{r.status}</Badge>,
    },
    { key: 'reason', label: 'Reason' },
    {
      key: 'decision',
      label: 'Decision',
      render: (r) => (
        <div className="flex items-center gap-2">
          {r.status === 'PENDING' && activePlan && (
            <button
              type="button"
              onClick={async () => {
                try {
                  const data = await impactMut.mutateAsync({ type: 'leave', leave_id: r.id });
                  setImpactModal({ leave: r, data });
                } catch (err) {
                  pushToast(err.message, 'error');
                }
              }}
              className="rounded border border-indigo-300 bg-indigo-50 px-2 py-1 text-xs font-medium text-indigo-700 hover:bg-indigo-100"
            >
              Preview Impact
            </button>
          )}
          {r.status === 'PENDING' && (
            <>
              <button
                type="button"
                onClick={() => handleStatusChange(r, 'APPROVED')}
                className="rounded bg-emerald-600 px-2 py-1 text-xs font-medium text-white hover:bg-emerald-700"
              >
                Approve
              </button>
              <button
                type="button"
                onClick={() => handleStatusChange(r, 'REJECTED')}
                className="rounded bg-rose-600 px-2 py-1 text-xs font-medium text-white hover:bg-rose-700"
              >
                Reject
              </button>
            </>
          )}
          {(r.status === 'PENDING' || r.status === 'APPROVED') && (
            <button
              type="button"
              onClick={() => handleStatusChange(r, 'CANCELLED')}
              className="rounded border border-slate-300 px-2 py-1 text-xs font-medium text-slate-600 hover:bg-slate-50"
            >
              Cancel
            </button>
          )}
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#A5A79B]/50 bg-white p-4 shadow-sm">
        <div>
          <h1 className="text-xl font-bold text-[#590907]">Time Off & Leaves</h1>
          <p className="text-sm text-[#2A1A19]/75">
            Preview how approving a leave affects client coverage before deciding. Only APPROVED leaves block shifts.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <select
            aria-label="Filter leave status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm"
          >
            <option value="">All statuses</option>
            <option value="PENDING">PENDING</option>
            <option value="APPROVED">APPROVED</option>
            <option value="REJECTED">REJECTED</option>
            <option value="CANCELLED">CANCELLED</option>
          </select>
          <button
            type="button"
            onClick={() => setOpenCreate(true)}
            className="rounded-md bg-[#590907] px-3 py-1.5 text-sm font-semibold text-[#E8D2B5] hover:bg-[#590907]/90"
          >
            Request Leave
          </button>
        </div>
      </div>

      <EntityTable columns={columns} rows={leaves} emptyText="No leave requests match this filter." />

      <Modal open={openCreate} title="Request Leave" onClose={() => setOpenCreate(false)}>
        <EntityForm
          schema={leaveSchema}
          defaultValues={{
            employee_id: employees[0]?.id || '',
            start_date: '2026-03-16',
            end_date: '2026-03-16',
            type: 'PLANNED_LEAVE',
            reason: '',
          }}
          fields={[
            {
              name: 'employee_id',
              label: 'Employee',
              type: 'select',
              options: employees.map((e) => ({ value: e.id, label: `${e.code} — ${e.name}` })),
            },
            { name: 'start_date', label: 'Start Date', type: 'date' },
            { name: 'end_date', label: 'End Date', type: 'date' },
            {
              name: 'type',
              label: 'Leave Type',
              type: 'select',
              options: [
                { value: 'PLANNED_LEAVE', label: 'PLANNED_LEAVE' },
                { value: 'SICK', label: 'SICK' },
                { value: 'COMP_OFF', label: 'COMP_OFF' },
                { value: 'UNPAID', label: 'UNPAID' },
              ],
            },
            { name: 'reason', label: 'Reason', type: 'text' },
          ]}
          onSubmit={async (vals) => {
            try {
              await leaveMut.mutateAsync({
                method: 'POST',
                body: { ...vals, status: 'PENDING' },
              });
              pushToast('Leave request created (PENDING)', 'success');
              setOpenCreate(false);
            } catch (e) {
              pushToast(e.message, 'error');
            }
          }}
          onCancel={() => setOpenCreate(false)}
          submitting={leaveMut.isPending}
        />
      </Modal>

      <Modal
        open={Boolean(impactModal)}
        title={`What-if Impact Preview (${empMap[impactModal?.leave?.employee_id]?.name || ''})`}
        onClose={() => setImpactModal(null)}
        footer={
          impactModal && (
            <>
              <button
                type="button"
                onClick={() => setImpactModal(null)}
                className="rounded border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700"
              >
                Close
              </button>
              <button
                type="button"
                onClick={async () => {
                  await handleStatusChange(impactModal.leave, 'APPROVED');
                  setImpactModal(null);
                }}
                className="rounded bg-emerald-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-emerald-700"
              >
                Approve Leave
              </button>
            </>
          )
        }
      >
        <ImpactPreview impact={impactModal?.data} />
      </Modal>
    </div>
  );
}

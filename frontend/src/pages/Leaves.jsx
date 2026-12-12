import React, { useState } from 'react';
import { z } from 'zod';
import Badge from '../components/common/Badge.jsx';
import Modal from '../components/common/Modal.jsx';
import EntityForm from '../components/setup/EntityForm.jsx';
import EntityTable from '../components/setup/EntityTable.jsx';
import { useEmployees, useLeaves, useResourceMutation } from '../api/masterHooks.js';
import {
  useApplySuggestion,
  useLeaveImpact,
  usePlans,
  useRecheckPlan,
} from '../api/planHooks.js';
import { useRosterContext } from '../state/RosterContext.jsx';
import { formatPlainDate } from '../utils/dateHelpers.js';

const leaveSchema = z
  .object({
    employee_id: z.coerce.number().int().positive('Select person'),
    start_date: z.string().min(10, 'Start date required'),
    end_date: z.string().min(10, 'End date required'),
    type: z.enum(['PLANNED_LEAVE', 'SICK', 'COMP_OFF', 'UNPAID']),
    reason: z.string().optional(),
  })
  .refine((d) => d.end_date >= d.start_date, {
    message: 'End date must be on or after start date',
    path: ['end_date'],
  });

const STATUS_DISPLAY = {
  APPROVED: { text: 'Approved', color: 'green' },
  PENDING: { text: 'Waiting for review', color: 'amber' },
  REJECTED: { text: 'Rejected', color: 'red' },
  CANCELLED: { text: 'Cancelled', color: 'gray' },
};

const LEAVE_TYPE_DISPLAY = {
  PLANNED_LEAVE: 'Planned leave',
  SICK: 'Sick leave',
  COMP_OFF: 'Comp-off',
  UNPAID: 'Unpaid leave',
};

export default function Leaves() {
  const { state, pushToast } = useRosterContext();
  const [statusFilter, setStatusFilter] = useState('');
  const [openCreate, setOpenCreate] = useState(false);
  const [impactModal, setImpactModal] = useState(null); // { leave, data }
  const [applyingCover, setApplyingCover] = useState(false);
  const [showHelp, setShowHelp] = useState(false);

  const { data: employees = [] } = useEmployees();
  const { data: leaves = [] } = useLeaves(statusFilter ? { status: statusFilter } : {});
  const { data: plans = [] } = usePlans(state.month);
  const activePlan = plans.find((p) => p.id === state.selectedPlanId) || plans[0] || null;

  const leaveMut = useResourceMutation('leaves');
  const impactMut = useLeaveImpact();
  const recheckMut = useRecheckPlan(activePlan?.id);
  const applySugMut = useApplySuggestion(activePlan?.id);

  const empMap = Object.fromEntries(employees.map((e) => [e.id, e]));
  const isTeamMember = state.role === 'TEAM_MEMBER' || state.role === 'AGENT';
  const isPodLead = state.role === 'POD_LEAD';
  const canApprove = !isTeamMember;
  const selectableEmployees = isTeamMember && state.employeeId
    ? employees.filter((e) => e.id === state.employeeId)
    : isPodLead && state.podId
      ? employees.filter((e) => e.pod_id === state.podId)
      : employees;
  const pendingCount = leaves.filter((l) => l.status === 'PENDING').length;

  const handleStatusChange = async (leave, nextStatus) => {
    try {
      await leaveMut.mutateAsync({
        method: 'PATCH',
        id: leave.id,
        body: { status: nextStatus },
      });
      const label = STATUS_DISPLAY[nextStatus]?.text || nextStatus;
      pushToast(`Leave request marked ${label}`, 'success');
    } catch (e) {
      pushToast(e.message, 'error');
    }
  };

  const handleApproveAndCover = async (leave, coverSug) => {
    setApplyingCover(true);
    try {
      await leaveMut.mutateAsync({
        method: 'PATCH',
        id: leave.id,
        body: { status: 'APPROVED' },
      });

      if (activePlan && activePlan.status === 'DRAFT' && coverSug?.id) {
        const recheck = await recheckMut.mutateAsync();
        const openedGapIssues = (recheck?.issues_opened || []).filter(
          (i) =>
            (i.code === 'COVERAGE_GAP' || i.code === 'UNAVOIDABLE_GAP') &&
            i.date >= leave.start_date &&
            i.date <= leave.end_date,
        );
        let coveredCount = 0;
        for (const iss of openedGapIssues) {
          try {
            await applySugMut.mutateAsync({
              issue_id: iss.id,
              suggestion_id: coverSug.id,
            });
            coveredCount += 1;
          } catch {
            // Skip any single day if backup hit concurrency on one of multiple processes
          }
        }
        pushToast(
          coveredCount > 0
            ? `Approved leave and assigned ${coverSug.cover_employee_name} to cover ${coveredCount} slot(s).`
            : `Approved leave. Check Problems to finish assigning cover.`,
          'success',
        );
      } else {
        pushToast('Leave approved!', 'success');
      }
      setImpactModal(null);
    } catch (err) {
      pushToast(err.message, 'error');
    } finally {
      setApplyingCover(false);
    }
  };

  const columns = [
    {
      key: 'employee_id',
      label: 'Person',
      render: (r) => empMap[r.employee_id]?.name || r.employee_id,
    },
    {
      key: 'start_date',
      label: 'From',
      render: (r) => formatPlainDate(r.start_date),
    },
    {
      key: 'end_date',
      label: 'To',
      render: (r) => formatPlainDate(r.end_date),
    },
    {
      key: 'type',
      label: 'Type',
      render: (r) => LEAVE_TYPE_DISPLAY[r.type] || r.type,
    },
    {
      key: 'status',
      label: 'Status',
      render: (r) => {
        const st = STATUS_DISPLAY[r.status] || { text: r.status, color: 'gray' };
        return <Badge color={st.color}>{st.text}</Badge>;
      },
    },
    { key: 'reason', label: 'Reason' },
    {
      key: 'decision',
      label: 'Actions',
      render: (r) => (
        <div className="flex flex-wrap items-center gap-2">
          {r.status === 'PENDING' && canApprove && (
            <>
              <button
                type="button"
                disabled={impactMut.isPending}
                onClick={async () => {
                  try {
                    const data = await impactMut.mutateAsync(r.id);
                    setImpactModal({ leave: r, data });
                  } catch (err) {
                    pushToast(err.message, 'error');
                  }
                }}
                className="rounded border border-[#590907]/40 bg-[#E8D2B5]/70 px-2.5 py-1 text-xs font-semibold text-[#590907] hover:bg-[#E8D2B5]"
              >
                See what happens if I approve
              </button>
              <button
                type="button"
                onClick={() => handleStatusChange(r, 'APPROVED')}
                className="rounded bg-emerald-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-emerald-700"
              >
                Approve
              </button>
              <button
                type="button"
                onClick={() => handleStatusChange(r, 'REJECTED')}
                className="rounded bg-rose-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-rose-700"
              >
                Reject
              </button>
            </>
          )}
          {(r.status === 'PENDING' || r.status === 'APPROVED') && (
            <button
              type="button"
              onClick={() => handleStatusChange(r, 'CANCELLED')}
              className="rounded border border-[#A5A79B] px-2.5 py-1 text-xs font-medium text-[#2A1A19] hover:bg-[#F8F5F0]"
            >
              Cancel
            </button>
          )}
        </div>
      ),
    },
  ];

  const impactData = impactModal?.data;
  const bestCover = impactData?.best_cover_suggestions?.[0] || null;

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-[#A5A79B]/50 bg-white p-4 shadow-sm space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-xl font-bold text-[#590907]">Leaves</h1>
              <button
                type="button"
                aria-label="Help for Leaves page"
                onClick={() => setShowHelp((v) => !v)}
                className="flex h-6 w-6 items-center justify-center rounded-full border border-[#A5A79B] text-xs font-bold text-[#590907] hover:bg-[#E8D2B5]/50"
              >
                ?
              </button>
            </div>
            <p className="mt-1 text-sm text-[#2A1A19]/80">
              Only approved leave blocks a person from working. Pending requests do not change the schedule until you approve them.
            </p>
          </div>

          <div className="flex items-center gap-3">
            <select
              aria-label="Filter leave status"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="rounded-md border border-[#A5A79B] bg-white px-3 py-1.5 text-sm"
            >
              <option value="">All requests</option>
              <option value="PENDING">Waiting for review</option>
              <option value="APPROVED">Approved</option>
              <option value="REJECTED">Rejected</option>
              <option value="CANCELLED">Cancelled</option>
            </select>
            <button
              type="button"
              onClick={() => setOpenCreate(true)}
              className="rounded-md bg-[#590907] px-3.5 py-1.5 text-sm font-semibold text-[#E8D2B5] hover:bg-[#590907]/90"
            >
              Request Leave
            </button>
          </div>
        </div>

        {showHelp && (
          <div className="rounded-lg border border-[#A5A79B]/50 bg-[#F8F5F0] p-3 text-xs text-[#2A1A19]">
            Before approving any request, click &ldquo;See what happens if I approve&rdquo; to check which clients would lose coverage and who can cover for them.
          </div>
        )}

        <div className="grid grid-cols-1 gap-2 border-t border-[#A5A79B]/30 pt-2.5 text-xs text-[#2A1A19]/80 md:grid-cols-3">
          <div>
            <span className="font-semibold text-[#590907]">What you are looking at: </span>
            All time-off requests and approved leaves for your team.
          </div>
          <div>
            <span className="font-semibold text-[#590907]">Is anything wrong? </span>
            {pendingCount > 0
              ? `${pendingCount} request${pendingCount === 1 ? ' is' : 's are'} waiting for your decision.`
              : 'Nothing is waiting for approval.'}
          </div>
          <div>
            <span className="font-semibold text-[#590907]">What to do next: </span>
            {pendingCount > 0
              ? 'Click "See what happens if I approve" on any waiting request.'
              : 'Add a new request or return to Home.'}
          </div>
        </div>
      </div>

      <EntityTable
        columns={columns}
        rows={leaves}
        emptyText="No leave requests to review right now."
      />

      <Modal open={openCreate} title="Request Leave" onClose={() => setOpenCreate(false)}>
        <EntityForm
          schema={leaveSchema}
          defaultValues={{
            employee_id: (isTeamMember && state.employeeId) || selectableEmployees[0]?.id || '',
            start_date: '2026-12-16',
            end_date: '2026-12-16',
            type: 'PLANNED_LEAVE',
            reason: '',
          }}
          fields={[
            {
              name: 'employee_id',
              label: 'Person',
              type: 'select',
              options: selectableEmployees.map((e) => ({ value: e.id, label: e.name })),
            },
            { name: 'start_date', label: 'Start Date', type: 'date' },
            { name: 'end_date', label: 'End Date', type: 'date' },
            {
              name: 'type',
              label: 'Leave Type',
              type: 'select',
              options: [
                { value: 'PLANNED_LEAVE', label: 'Planned leave' },
                { value: 'SICK', label: 'Sick leave' },
                { value: 'COMP_OFF', label: 'Comp-off' },
                { value: 'UNPAID', label: 'Unpaid leave' },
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
              pushToast('Leave request added (waiting for review)', 'success');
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
        title={`What happens if ${empMap[impactModal?.leave?.employee_id]?.name || ''} takes leave?`}
        onClose={() => setImpactModal(null)}
        footer={
          impactModal && (
            <div className="flex flex-wrap items-center justify-end gap-2">
              <button
                type="button"
                onClick={async () => {
                  await handleStatusChange(impactModal.leave, 'REJECTED');
                  setImpactModal(null);
                }}
                className="rounded-md border border-rose-300 bg-rose-50 px-3 py-1.5 text-xs font-semibold text-rose-800 hover:bg-rose-100"
              >
                Reject
              </button>
              <button
                type="button"
                disabled={applyingCover}
                onClick={async () => {
                  await handleStatusChange(impactModal.leave, 'APPROVED');
                  setImpactModal(null);
                }}
                className="rounded-md border border-[#A5A79B] bg-white px-3 py-1.5 text-xs font-semibold text-[#2A1A19] hover:bg-[#F8F5F0]"
              >
                Approve anyway
              </button>
              {bestCover && (
                <button
                  type="button"
                  disabled={applyingCover}
                  onClick={() => handleApproveAndCover(impactModal.leave, bestCover)}
                  className="rounded-md bg-emerald-700 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-emerald-800 disabled:opacity-50"
                >
                  {applyingCover
                    ? 'Approving & covering...'
                    : `Approve and cover with ${bestCover.cover_employee_name}`}
                </button>
              )}
            </div>
          )
        }
      >
        {impactData ? (
          <div className="space-y-4 text-xs">
            <div
              className={`rounded-lg border p-3.5 text-sm font-medium ${
                impactData.uncovered_days?.length > 0
                  ? 'border-amber-200 bg-amber-50 text-amber-950'
                  : 'border-emerald-200 bg-emerald-50 text-emerald-950'
              }`}
            >
              {impactData.summary}
            </div>

            {impactData.uncovered_days?.length > 0 && (
              <div className="space-y-1.5">
                <div className="font-semibold text-[#590907]">
                  Days that would become uncovered
                </div>
                <div className="max-h-40 overflow-y-auto rounded border border-[#A5A79B]/50 divide-y divide-[#A5A79B]/30">
                  {impactData.uncovered_days.map((d, idx) => (
                    <div
                      key={`${d.process_id}-${d.date}-${idx}`}
                      className="flex items-center justify-between px-3 py-2"
                    >
                      <span className="font-medium text-[#2A1A19]">
                        {d.process} · {d.date_label}
                      </span>
                      <span className="text-rose-700 font-semibold">
                        {`${d.supply} of ${d.required} working`}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {impactData.best_cover_suggestions?.length > 0 && (
              <div className="space-y-1">
                <div className="font-semibold text-[#590907]">Suggested cover</div>
                {impactData.best_cover_suggestions.map((s) => (
                  <div
                    key={s.id}
                    className="rounded border border-emerald-200 bg-emerald-50/70 px-3 py-2 text-emerald-950"
                  >
                    <span className="font-semibold">{s.cover_employee_name}: </span>
                    {s.description}
                  </div>
                ))}
              </div>
            )}
          </div>
        ) : <div />}
      </Modal>
    </div>
  );
}

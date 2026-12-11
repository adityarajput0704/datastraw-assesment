import React, { useEffect, useState } from 'react';
import PropTypes from 'prop-types';
import Badge from '../common/Badge.jsx';
import Modal from '../common/Modal.jsx';
import { useEditEntries, useLockCells } from '../../api/planHooks.js';
import { useRosterContext } from '../../state/RosterContext.jsx';

export default function CellPopover({
  plan,
  employee,
  cell,
  assignments = [],
  processes = [],
  onClose,
}) {
  const { pushToast } = useRosterContext();
  const editMut = useEditEntries(plan?.id);
  const lockMut = useLockCells(plan?.id);

  const [status, setStatus] = useState(cell?.status === 'WEEKLY_OFF' ? 'WEEKLY_OFF' : 'WORK');
  const [callIn, setCallIn] = useState(Boolean(cell?.call_in));
  const [note, setNote] = useState(cell?.note || '');
  const [selectedBackupProcs, setSelectedBackupProcs] = useState([]);

  useEffect(() => {
    if (!cell) return;
    setStatus(cell.status === 'WEEKLY_OFF' ? 'WEEKLY_OFF' : 'WORK');
    setCallIn(Boolean(cell.call_in));
    setNote(cell.note || '');
    setSelectedBackupProcs([]);
  }, [cell]);

  if (!cell || !employee || !plan) return null;

  const isPublished = plan.status !== 'DRAFT';
  const isLeave = cell.status === 'LEAVE' || cell.status === 'COMP_OFF';

  const procMap = Object.fromEntries(processes.map((p) => [p.id, p]));
  const backupAssignments = assignments.filter(
    (a) => a.employee_id === employee.id && (a.type === 'BACKUP' || a.type === 'SHARED'),
  );

  const toggleBackupProc = (pid) => {
    setSelectedBackupProcs((prev) =>
      prev.includes(pid) ? prev.filter((id) => id !== pid) : [...prev, pid],
    );
  };

  const handleSave = async (e) => {
    e.preventDefault();
    try {
      const res = await editMut.mutateAsync({
        expected_revision: plan.revision,
        edits: [
          {
            employee_id: employee.id,
            date: cell.date,
            status,
            call_in: status === 'WORK' ? callIn : false,
            note: note.trim() || null,
            backup_process_ids: backupAssignments.length > 0 ? selectedBackupProcs : undefined,
          },
        ],
      });
      const closedCount = res.issues_closed?.length || 0;
      const openedList = res.issues_opened || [];
      const firstOpenMsg = openedList[0]?.message ? ` (${openedList[0].message})` : '';
      pushToast(
        `Saved & locked. Closed ${closedCount} issue(s), opened ${openedList.length}${firstOpenMsg}`,
        openedList.some((i) => i.severity === 'BLOCKER') ? 'warning' : 'success',
      );
      onClose();
    } catch (err) {
      pushToast(err.message, 'error');
    }
  };

  const handleToggleLock = async () => {
    try {
      await lockMut.mutateAsync({
        cells: [{ employee_id: employee.id, date: cell.date }],
        locked: !cell.locked,
      });
      pushToast(cell.locked ? 'Cell unlocked' : 'Cell locked', 'info');
      onClose();
    } catch (err) {
      pushToast(err.message, 'error');
    }
  };

  return (
    <Modal
      open={Boolean(cell)}
      title={`${employee.name} — ${cell.date}`}
      onClose={onClose}
    >
      <div className="space-y-4">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <Badge color="blue">Current: {cell.status}</Badge>
          {cell.locked && <Badge color="purple">🔒 Locked</Badge>}
          {cell.call_in && <Badge color="amber">Call-in</Badge>}
        </div>

        {(cell.issues || []).length > 0 && (
          <div className="space-y-1 rounded-md border border-rose-200 bg-rose-50 p-3 text-xs text-rose-900">
            <div className="font-semibold">Flagged Issues on this Cell:</div>
            {cell.issues.map((iss) => (
              <div key={iss.id}>
                <strong>[{iss.severity}]</strong> {iss.message}
              </div>
            ))}
          </div>
        )}

        {isPublished ? (
          <div className="rounded-md border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
            This roster is {plan.status}. Published rosters cannot be edited directly — create a revised draft first.
          </div>
        ) : isLeave ? (
          <div className="rounded-md border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700">
            Approved {cell.status} cells are fixed facts and must be changed via the Leaves page.
          </div>
        ) : (
          <form onSubmit={handleSave} className="space-y-3">
            <div>
              <label className="block text-xs font-semibold uppercase text-slate-600 mb-1">
                Status
              </label>
              <select
                aria-label="Cell status"
                value={status}
                onChange={(e) => setStatus(e.target.value)}
                className="w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
              >
                <option value="WORK">WORK</option>
                <option value="WEEKLY_OFF">WEEKLY_OFF</option>
              </select>
            </div>

            {status === 'WORK' && (
              <label className="flex items-center gap-2 text-sm text-slate-700">
                <input
                  type="checkbox"
                  checked={callIn}
                  onChange={(e) => setCallIn(e.target.checked)}
                />
                <span>Mark as Call-in (earns comp-off, satisfies weekly off)</span>
              </label>
            )}

            {status === 'WORK' && backupAssignments.length > 0 && (
              <div>
                <div className="text-xs font-semibold uppercase text-slate-600 mb-1">
                  Backup / Shared Process Coverage
                </div>
                <div className="space-y-1 max-h-32 overflow-y-auto rounded border border-slate-200 p-2">
                  {backupAssignments.map((a) => {
                    const proc = procMap[a.process_id];
                    return (
                      <label key={a.id} className="flex items-center gap-2 text-xs text-slate-700">
                        <input
                          type="checkbox"
                          checked={selectedBackupProcs.includes(a.process_id)}
                          onChange={() => toggleBackupProc(a.process_id)}
                        />
                        <span>{proc?.name || `Process ${a.process_id}`} ({a.type})</span>
                      </label>
                    );
                  })}
                </div>
              </div>
            )}

            <div>
              <label className="block text-xs font-semibold uppercase text-slate-600 mb-1">
                Note (optional)
              </label>
              <input
                type="text"
                value={note}
                onChange={(e) => setNote(e.target.value)}
                placeholder="Reason for manual edit..."
                className="w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
              />
            </div>

            <div className="flex items-center justify-between pt-2">
              <button
                type="button"
                onClick={handleToggleLock}
                className="rounded-md border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                {cell.locked ? 'Unlock Cell' : 'Lock Cell'}
              </button>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={onClose}
                  className="rounded-md border border-slate-300 px-3 py-1.5 text-sm text-slate-700"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={editMut.isPending}
                  className="rounded-md bg-slate-900 px-4 py-1.5 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
                >
                  {editMut.isPending ? 'Saving...' : 'Save & Lock'}
                </button>
              </div>
            </div>
          </form>
        )}
      </div>
    </Modal>
  );
}

CellPopover.propTypes = {
  plan: PropTypes.object,
  employee: PropTypes.object,
  cell: PropTypes.object,
  assignments: PropTypes.array,
  processes: PropTypes.array,
  onClose: PropTypes.func.isRequired,
};

import React, { useEffect, useState } from 'react';
import PropTypes from 'prop-types';
import Badge from '../common/Badge.jsx';
import Modal from '../common/Modal.jsx';
import { useEditEntries, useLockCells } from '../../api/planHooks.js';
import { useRosterContext } from '../../state/RosterContext.jsx';
import { formatPlainDate } from '../../utils/dateHelpers.js';
import { STATUS_STYLES } from '../../utils/statusColours.js';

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

  const initialSelection = cell?.call_in
    ? 'CALL_IN'
    : cell?.status === 'WEEKLY_OFF'
      ? 'WEEKLY_OFF'
      : 'WORK';

  const [selection, setSelection] = useState(initialSelection);
  const [note, setNote] = useState(cell?.note || '');
  const [selectedBackupProcs, setSelectedBackupProcs] = useState([]);

  useEffect(() => {
    if (!cell) return;
    setSelection(
      cell.call_in ? 'CALL_IN' : cell.status === 'WEEKLY_OFF' ? 'WEEKLY_OFF' : 'WORK',
    );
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
    const status = selection === 'WEEKLY_OFF' ? 'WEEKLY_OFF' : 'WORK';
    const callIn = selection === 'CALL_IN';
    try {
      const res = await editMut.mutateAsync({
        expected_revision: plan.revision,
        edits: [
          {
            employee_id: employee.id,
            date: cell.date,
            status,
            call_in: callIn,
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
      pushToast(
        cell.locked ? 'Cell unlocked — system can adjust it again' : 'Cell locked by you',
        'info',
      );
      onClose();
    } catch (err) {
      pushToast(err.message, 'error');
    }
  };

  const currentLabel = STATUS_STYLES[cell.status]?.label || cell.status;

  return (
    <Modal
      open={Boolean(cell)}
      title={`${employee.name} — ${formatPlainDate(cell.date)}`}
      onClose={onClose}
    >
      <div className="space-y-4">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <Badge color="blue">Currently: {currentLabel}</Badge>
          {cell.locked && <Badge color="purple">🔒 Locked by you</Badge>}
          {cell.call_in && <Badge color="amber">Called in</Badge>}
        </div>

        {(cell.issues || []).length > 0 && (
          <div className="space-y-1 rounded-md border border-rose-200 bg-rose-50 p-3 text-xs text-rose-900">
            <div className="font-semibold">Problems on this day:</div>
            {cell.issues.map((iss) => (
              <div key={iss.id}>{iss.message}</div>
            ))}
          </div>
        )}

        {isPublished ? (
          <div className="rounded-md border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
            This schedule is already published and cannot be edited directly. Start a revised draft first to make changes.
          </div>
        ) : isLeave ? (
          <div className="rounded-md border border-[#A5A79B]/50 bg-[#F8F5F0] p-3 text-xs text-[#2A1A19]">
            Approved leave and comp-off days cannot be edited on the schedule. Change them on the Leaves page instead.
          </div>
        ) : (
          <form onSubmit={handleSave} className="space-y-3">
            <div>
              <label className="block text-xs font-semibold text-[#590907] mb-1">
                Change this day to
              </label>
              <select
                aria-label="Cell status"
                value={selection}
                onChange={(e) => setSelection(e.target.value)}
                className="w-full rounded-md border border-[#A5A79B] px-3 py-1.5 text-sm"
              >
                <option value="WORK">Working</option>
                <option value="WEEKLY_OFF">Weekly off</option>
                <option value="CALL_IN">Called in (works on a day off, comp-off owed)</option>
              </select>
            </div>

            {selection !== 'WEEKLY_OFF' && backupAssignments.length > 0 && (
              <div>
                <div className="text-xs font-semibold text-[#590907] mb-1">
                  Also cover another client (optional)
                </div>
                <div className="space-y-1 max-h-32 overflow-y-auto rounded border border-[#A5A79B]/50 p-2">
                  {backupAssignments.map((a) => {
                    const proc = procMap[a.process_id];
                    return (
                      <label key={a.id} className="flex items-center gap-2 text-xs text-[#2A1A19]">
                        <input
                          type="checkbox"
                          checked={selectedBackupProcs.includes(a.process_id)}
                          onChange={() => toggleBackupProc(a.process_id)}
                        />
                        <span>
                          {proc?.name || `Client work`} ({a.type === 'SHARED' ? 'Shared' : 'Backup'})
                        </span>
                      </label>
                    );
                  })}
                </div>
              </div>
            )}

            <div>
              <label className="block text-xs font-semibold text-[#590907] mb-1">
                Note (optional)
              </label>
              <input
                type="text"
                value={note}
                onChange={(e) => setNote(e.target.value)}
                placeholder="Reason for change..."
                className="w-full rounded-md border border-[#A5A79B] px-3 py-1.5 text-sm"
              />
            </div>

            <div className="rounded-md bg-[#F8F5F0] px-3 py-2 text-[11px] text-[#2A1A19]/80">
              Your change is locked so the system will not move it. You can unlock it here.
            </div>

            <div className="flex items-center justify-between pt-1">
              <button
                type="button"
                onClick={handleToggleLock}
                className="rounded-md border border-[#A5A79B] px-3 py-1.5 text-xs font-medium text-[#2A1A19] hover:bg-[#E8D2B5]/40"
              >
                {cell.locked ? 'Unlock cell' : 'Lock cell'}
              </button>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={onClose}
                  className="rounded-md border border-[#A5A79B] px-3 py-1.5 text-sm text-[#2A1A19]"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={editMut.isPending}
                  className="rounded-md bg-[#590907] px-4 py-1.5 text-sm font-semibold text-[#E8D2B5] hover:bg-[#590907]/90 disabled:opacity-50"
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

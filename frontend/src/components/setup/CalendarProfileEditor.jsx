import React, { useState } from 'react';
import PropTypes from 'prop-types';
import { z } from 'zod';
import Badge from '../common/Badge.jsx';
import Modal from '../common/Modal.jsx';
import EntityForm from './EntityForm.jsx';
import EntityTable from './EntityTable.jsx';
import { useResourceMutation } from '../../api/masterHooks.js';
import { useRosterContext } from '../../state/RosterContext.jsx';
import { WEEKDAY_NAMES, formatPlainDate } from '../../utils/dateHelpers.js';

const overrideSchema = z.object({
  process_id: z.coerce.number().int().positive(),
  date: z.string().min(10),
  is_operating: z.boolean(),
  reason: z.string().optional(),
});

export default function CalendarProfileEditor({ profiles, overrides, processes }) {
  const { pushToast } = useRosterContext();
  const profMut = useResourceMutation('calendar-profiles');
  const ovMut = useResourceMutation('calendar-overrides');
  const [openProf, setOpenProf] = useState(false);
  const [openOv, setOpenOv] = useState(false);
  const [name, setName] = useState('');
  const [weekdays, setWeekdays] = useState([0, 1, 2, 3, 4]);
  const [observeHol, setObserveHol] = useState(true);

  const procMap = Object.fromEntries(processes.map((p) => [p.id, p]));

  const toggleDay = (d) => {
    setWeekdays((prev) => (prev.includes(d) ? prev.filter((x) => x !== d) : [...prev, d].sort()));
  };

  const handleSaveProfile = async (e) => {
    e.preventDefault();
    if (!name.trim()) return;
    try {
      await profMut.mutateAsync({
        method: 'POST',
        body: { name: name.trim(), operating_weekdays: weekdays, observe_public_holidays: observeHol },
      });
      pushToast('Calendar profile created', 'success');
      setOpenProf(false);
      setName('');
    } catch (err) {
      pushToast(err.message, 'error');
    }
  };

  return (
    <div className="space-y-6">
      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold text-slate-900">Calendar Profiles</h3>
          <button
            type="button"
            onClick={() => setOpenProf(true)}
            className="rounded-md bg-slate-900 px-3 py-1.5 text-sm font-medium text-white hover:bg-slate-800"
          >
            New Profile
          </button>
        </div>
        <EntityTable
          columns={[
            { key: 'name', label: 'Name' },
            {
              key: 'operating_weekdays',
              label: 'Operating Weekdays',
              render: (r) => r.operating_weekdays.map((w) => WEEKDAY_NAMES[w]).join(', '),
            },
            {
              key: 'observe_public_holidays',
              label: 'Observes Holidays',
              render: (r) => (
                <Badge color={r.observe_public_holidays ? 'blue' : 'gray'}>
                  {r.observe_public_holidays ? 'Yes' : 'No'}
                </Badge>
              ),
            },
          ]}
          rows={profiles}
        />
      </div>

      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold text-slate-900">Calendar Overrides</h3>
          <button
            type="button"
            onClick={() => setOpenOv(true)}
            className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            Add Override
          </button>
        </div>
        <EntityTable
          columns={[
            {
              key: 'process_id',
              label: 'Client work type',
              render: (r) => procMap[r.process_id]?.name || r.process_id,
            },
            {
              key: 'date',
              label: 'Date',
              render: (r) => formatPlainDate(r.date),
            },
            {
              key: 'is_operating',
              label: 'Status',
              render: (r) => (
                <Badge color={r.is_operating ? 'green' : 'red'}>
                  {r.is_operating ? 'Open (Special)' : 'Closed'}
                </Badge>
              ),
            },
            { key: 'reason', label: 'Reason' },
          ]}
          rows={overrides}
          onDelete={async (row) => {
            await ovMut.mutateAsync({ method: 'DELETE', id: row.id });
            pushToast('Override removed', 'success');
          }}
        />
      </div>

      <Modal open={openProf} title="New Calendar Profile" onClose={() => setOpenProf(false)}>
        <form onSubmit={handleSaveProfile} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold uppercase text-slate-600 mb-1">
              Profile Name
            </label>
            <input
              type="text"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. MON_FRI_ONLY"
              className="w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold uppercase text-slate-600 mb-1">
              Operating Weekdays
            </label>
            <div className="flex flex-wrap gap-2">
              {WEEKDAY_NAMES.map((lbl, idx) => (
                <button
                  type="button"
                  key={lbl}
                  onClick={() => toggleDay(idx)}
                  className={`rounded border px-2.5 py-1 text-xs font-medium ${
                    weekdays.includes(idx)
                      ? 'border-slate-900 bg-slate-900 text-white'
                      : 'border-slate-300 bg-white text-slate-700'
                  }`}
                >
                  {lbl}
                </button>
              ))}
            </div>
          </div>
          <label className="flex items-center gap-2 text-sm text-slate-700">
            <input
              type="checkbox"
              checked={observeHol}
              onChange={(e) => setObserveHol(e.target.checked)}
            />
            <span>Observe company public holidays</span>
          </label>
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setOpenProf(false)}
              className="rounded-md border border-slate-300 px-3 py-1.5 text-sm"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="rounded-md bg-slate-900 px-4 py-1.5 text-sm font-medium text-white"
            >
              Save Profile
            </button>
          </div>
        </form>
      </Modal>

      <Modal open={openOv} title="Add Calendar Override" onClose={() => setOpenOv(false)}>
        <EntityForm
          schema={overrideSchema}
          defaultValues={{
            process_id: processes[0]?.id || '',
            date: '2026-03-01',
            is_operating: true,
            reason: '',
          }}
          fields={[
            {
              name: 'process_id',
              label: 'Client work type',
              type: 'select',
              options: processes.map((p) => ({ value: p.id, label: p.name })),
            },
            { name: 'date', label: 'Date', type: 'date' },
            { name: 'is_operating', label: 'Force Open?', type: 'checkbox' },
            { name: 'reason', label: 'Reason', type: 'text', placeholder: 'Sale day / Shutdown' },
          ]}
          onSubmit={async (vals) => {
            await ovMut.mutateAsync({ method: 'POST', body: vals });
            pushToast('Calendar override saved', 'success');
            setOpenOv(false);
          }}
          onCancel={() => setOpenOv(false)}
        />
      </Modal>
    </div>
  );
}

CalendarProfileEditor.propTypes = {
  profiles: PropTypes.array.isRequired,
  overrides: PropTypes.array.isRequired,
  processes: PropTypes.array.isRequired,
};

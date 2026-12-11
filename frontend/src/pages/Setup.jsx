import React, { useState } from 'react';
import { z } from 'zod';
import Badge from '../components/common/Badge.jsx';
import Modal from '../components/common/Modal.jsx';
import AssignmentMatrix from '../components/setup/AssignmentMatrix.jsx';
import CalendarProfileEditor from '../components/setup/CalendarProfileEditor.jsx';
import EntityForm from '../components/setup/EntityForm.jsx';
import EntityTable from '../components/setup/EntityTable.jsx';
import {
  useAssignments,
  useBrands,
  useCalendarOverrides,
  useCalendarProfiles,
  useCoverageRules,
  useEmployees,
  useHolidays,
  usePods,
  useProcessTypes,
  useProcesses,
  useResourceMutation,
  useSettings,
} from '../api/masterHooks.js';
import { useRosterContext } from '../state/RosterContext.jsx';
import { WEEKDAY_NAMES } from '../utils/dateHelpers.js';

const TABS = [
  'Employees',
  'Pods',
  'Brands',
  'Processes',
  'Assignments',
  'Calendars',
  'Coverage Rules',
  'Holidays',
  'Settings',
];

const podSchema = z.object({
  name: z.string().min(1, 'Pod name required'),
  lead_employee_id: z.string().optional(),
});

const empSchema = z.object({
  code: z.string().min(1, 'Code required'),
  name: z.string().min(1, 'Name required'),
  pod_id: z.coerce.number().int().positive('Select pod'),
  role: z.enum(['AGENT', 'LEAD', 'FLOATER']),
  skills_csv: z.string(),
  preferred_csv: z.string(),
  max_backup_concurrency: z.coerce.number().int().min(0).max(10),
  joined_on: z.string().optional(),
  left_on: z.string().optional(),
});

const brandSchema = z.object({
  name: z.string().min(1, 'Name required'),
  code: z.string().min(1, 'Code required'),
  pod_id: z.string().optional(),
});

const processSchema = z.object({
  brand_id: z.coerce.number().int().positive(),
  process_type_id: z.coerce.number().int().positive(),
  name: z.string().min(1, 'Name required'),
  calendar_profile_id: z.coerce.number().int().positive(),
  min_staff_default: z.coerce.number().int().min(0).max(100),
  priority: z.enum(['NORMAL', 'HIGH']),
});

const coverageRuleSchema = z.object({
  process_id: z.coerce.number().int().positive('Select process'),
  weekday: z.string().optional(),
  date: z.string().optional(),
  min_staff: z.coerce.number().int().min(0).max(100),
  note: z.string().optional(),
});

const holidaySchema = z.object({
  date: z.string().min(10, 'Date required'),
  name: z.string().min(1, 'Name required'),
  region: z.string().optional(),
});

export default function Setup() {
  const [activeTab, setActiveTab] = useState('Employees');
  const { pushToast } = useRosterContext();

  const { data: pods = [] } = usePods();
  const { data: employees = [] } = useEmployees();
  const { data: brands = [] } = useBrands();
  const { data: processTypes = [] } = useProcessTypes();
  const { data: processes = [] } = useProcesses();
  const { data: profiles = [] } = useCalendarProfiles();
  const { data: overrides = [] } = useCalendarOverrides();
  const { data: coverageRules = [] } = useCoverageRules();
  const { data: assignments = [] } = useAssignments();
  const { data: holidays = [] } = useHolidays();
  const { data: settings = {} } = useSettings();

  const podMut = useResourceMutation('pods');
  const empMut = useResourceMutation('employees');
  const brandMut = useResourceMutation('brands');
  const procMut = useResourceMutation('processes');
  const ruleMut = useResourceMutation('coverage-rules');
  const holMut = useResourceMutation('holidays');
  const settingsMut = useResourceMutation('settings');

  const [modalKind, setModalKind] = useState(null);
  const [editing, setEditing] = useState(null);
  const [settingsDraft, setSettingsDraft] = useState(null);

  const podMap = Object.fromEntries(pods.map((p) => [p.id, p]));
  const empMap = Object.fromEntries(employees.map((e) => [e.id, e]));
  const brandMap = Object.fromEntries(brands.map((b) => [b.id, b]));
  const profMap = Object.fromEntries(profiles.map((c) => [c.id, c]));
  const procMap = Object.fromEntries(processes.map((p) => [p.id, p]));

  const currentSettings = settingsDraft || settings;

  const closeModal = () => {
    setModalKind(null);
    setEditing(null);
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#A5A79B]/50 bg-white p-4 shadow-sm">
        <div>
          <h1 className="text-xl font-bold text-[#590907]">Team, Clients & Rules</h1>
          <p className="text-sm text-[#2A1A19]/75">
            Manage staff, pods, client brands, calendars, staffing minimums, holidays, and global rest settings without changing code.
          </p>
        </div>
      </div>

      <div className="flex flex-wrap gap-1 border-b border-[#A5A79B]/50 pb-2">
        {TABS.map((tab) => (
          <button
            key={tab}
            type="button"
            onClick={() => setActiveTab(tab)}
            className={`rounded-md px-3 py-1.5 text-sm font-medium transition ${
              activeTab === tab
                ? 'bg-[#590907] text-[#E8D2B5]'
                : 'text-[#2A1A19]/75 hover:bg-[#E8D2B5]/50 hover:text-[#590907]'
            }`}
          >
            {tab}
          </button>
        ))}
      </div>

      {activeTab === 'Employees' && (
        <div className="space-y-3">
          <div className="flex justify-end">
            <button
              type="button"
              onClick={() => {
                setEditing(null);
                setModalKind('employee');
              }}
              className="rounded-md bg-slate-900 px-3 py-1.5 text-sm font-medium text-white"
            >
              Add Employee
            </button>
          </div>
          <EntityTable
            columns={[
              { key: 'code', label: 'Code' },
              { key: 'name', label: 'Name' },
              { key: 'pod_id', label: 'Pod', render: (r) => podMap[r.pod_id]?.name || r.pod_id },
              { key: 'role', label: 'Role', render: (r) => <Badge color="blue">{r.role}</Badge> },
              { key: 'skills', label: 'Skills', render: (r) => (r.skills || []).join(', ') || '—' },
              {
                key: 'preferred_off_weekdays',
                label: 'Preferred Offs',
                render: (r) =>
                  (r.preferred_off_weekdays || []).map((w) => WEEKDAY_NAMES[w]).join(', ') || '—',
              },
              {
                key: 'active',
                label: 'Status',
                render: (r) => (
                  <Badge color={r.active ? 'green' : 'gray'}>
                    {r.active ? 'Active' : 'Inactive'}
                  </Badge>
                ),
              },
            ]}
            rows={employees}
            onEdit={(row) => {
              setEditing(row);
              setModalKind('employee');
            }}
            onDelete={async (row) => {
              await empMut.mutateAsync({ method: 'DELETE', id: row.id });
              pushToast(`${row.name} deactivated`, 'info');
            }}
          />
        </div>
      )}

      {activeTab === 'Pods' && (
        <div className="space-y-3">
          <div className="flex justify-end">
            <button
              type="button"
              onClick={() => {
                setEditing(null);
                setModalKind('pod');
              }}
              className="rounded-md bg-slate-900 px-3 py-1.5 text-sm font-medium text-white"
            >
              Add Pod
            </button>
          </div>
          <EntityTable
            columns={[
              { key: 'name', label: 'Pod Name' },
              {
                key: 'lead_employee_id',
                label: 'Pod Lead',
                render: (r) => empMap[r.lead_employee_id]?.name || 'Unassigned',
              },
            ]}
            rows={pods}
            onEdit={(row) => {
              setEditing(row);
              setModalKind('pod');
            }}
          />
        </div>
      )}

      {activeTab === 'Brands' && (
        <div className="space-y-3">
          <div className="flex justify-end">
            <button
              type="button"
              onClick={() => {
                setEditing(null);
                setModalKind('brand');
              }}
              className="rounded-md bg-slate-900 px-3 py-1.5 text-sm font-medium text-white"
            >
              Add Brand
            </button>
          </div>
          <EntityTable
            columns={[
              { key: 'code', label: 'Code' },
              { key: 'name', label: 'Name' },
              {
                key: 'pod_id',
                label: 'Home Pod',
                render: (r) => podMap[r.pod_id]?.name || '—',
              },
              {
                key: 'active',
                label: 'Status',
                render: (r) => (
                  <Badge color={r.active ? 'green' : 'gray'}>
                    {r.active ? 'Active' : 'Inactive'}
                  </Badge>
                ),
              },
            ]}
            rows={brands}
            onEdit={(row) => {
              setEditing(row);
              setModalKind('brand');
            }}
            onDelete={async (row) => {
              await brandMut.mutateAsync({ method: 'DELETE', id: row.id });
              pushToast(`${row.name} deactivated`, 'info');
            }}
          />
        </div>
      )}

      {activeTab === 'Processes' && (
        <div className="space-y-3">
          <div className="flex justify-end">
            <button
              type="button"
              onClick={() => {
                setEditing(null);
                setModalKind('process');
              }}
              className="rounded-md bg-slate-900 px-3 py-1.5 text-sm font-medium text-white"
            >
              Add Process
            </button>
          </div>
          <EntityTable
            columns={[
              { key: 'name', label: 'Process' },
              {
                key: 'brand_id',
                label: 'Brand',
                render: (r) => brandMap[r.brand_id]?.name || r.brand_id,
              },
              {
                key: 'calendar_profile_id',
                label: 'Calendar',
                render: (r) => profMap[r.calendar_profile_id]?.name || r.calendar_profile_id,
              },
              { key: 'min_staff_default', label: 'Min Staff' },
              {
                key: 'priority',
                label: 'Priority',
                render: (r) => (
                  <Badge color={r.priority === 'HIGH' ? 'red' : 'gray'}>{r.priority}</Badge>
                ),
              },
              {
                key: 'active',
                label: 'Status',
                render: (r) => (
                  <Badge color={r.active ? 'green' : 'gray'}>
                    {r.active ? 'Active' : 'Inactive'}
                  </Badge>
                ),
              },
            ]}
            rows={processes}
            onEdit={(row) => {
              setEditing(row);
              setModalKind('process');
            }}
            onDelete={async (row) => {
              await procMut.mutateAsync({ method: 'DELETE', id: row.id });
              pushToast(`${row.name} deactivated`, 'info');
            }}
          />
        </div>
      )}

      {activeTab === 'Assignments' && (
        <AssignmentMatrix
          assignments={assignments}
          employees={employees}
          processes={processes}
        />
      )}

      {activeTab === 'Calendars' && (
        <CalendarProfileEditor
          profiles={profiles}
          overrides={overrides}
          processes={processes}
        />
      )}

      {activeTab === 'Coverage Rules' && (
        <div className="space-y-3">
          <div className="flex items-center justify-between">
            <p className="text-sm text-slate-600">
              Resolution order: specific date, then weekday, then process default.
            </p>
            <button
              type="button"
              onClick={() => {
                setEditing(null);
                setModalKind('coverageRule');
              }}
              className="rounded-md bg-slate-900 px-3 py-1.5 text-sm font-medium text-white"
            >
              Add Coverage Rule
            </button>
          </div>
          <EntityTable
            columns={[
              {
                key: 'process_id',
                label: 'Process',
                render: (r) => procMap[r.process_id]?.name || r.process_id,
              },
              {
                key: 'scope',
                label: 'Scope',
                render: (r) =>
                  r.date
                    ? `Date: ${r.date}`
                    : r.weekday !== null && r.weekday !== undefined
                      ? `Weekday: ${WEEKDAY_NAMES[r.weekday]}`
                      : 'Default',
              },
              { key: 'min_staff', label: 'Min Staff' },
              { key: 'note', label: 'Note' },
            ]}
            rows={coverageRules}
            onDelete={async (row) => {
              await ruleMut.mutateAsync({ method: 'DELETE', id: row.id });
              pushToast('Coverage rule deleted', 'success');
            }}
          />
        </div>
      )}

      {activeTab === 'Holidays' && (
        <div className="space-y-3">
          <div className="flex justify-end">
            <button
              type="button"
              onClick={() => setModalKind('holiday')}
              className="rounded-md bg-slate-900 px-3 py-1.5 text-sm font-medium text-white"
            >
              Add Holiday
            </button>
          </div>
          <EntityTable
            columns={[
              { key: 'date', label: 'Date' },
              { key: 'name', label: 'Holiday Name' },
              { key: 'region', label: 'Region' },
            ]}
            rows={holidays}
            onDelete={async (row) => {
              await holMut.mutateAsync({ method: 'DELETE', id: row.id });
              pushToast('Holiday removed', 'success');
            }}
          />
        </div>
      )}

      {activeTab === 'Settings' && (
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            await settingsMut.mutateAsync({ method: 'PUT', body: { values: currentSettings } });
            setSettingsDraft(null);
            pushToast('Settings saved', 'success');
          }}
          className="max-w-xl space-y-4 rounded-lg border border-slate-200 bg-white p-5"
        >
          <div className="grid grid-cols-2 gap-4">
            <label className="text-sm">
              <span className="block text-xs font-semibold uppercase text-slate-600 mb-1">
                Weekly Off Count
              </span>
              <input
                type="number"
                min="0"
                max="7"
                value={currentSettings.weekly_off_count ?? 1}
                onChange={(e) =>
                  setSettingsDraft({ ...currentSettings, weekly_off_count: Number(e.target.value) })
                }
                className="w-full rounded border border-slate-300 px-3 py-1.5"
              />
            </label>
            <label className="text-sm">
              <span className="block text-xs font-semibold uppercase text-slate-600 mb-1">
                Max Consecutive Days
              </span>
              <input
                type="number"
                min="1"
                max="31"
                value={currentSettings.max_consecutive_days ?? 6}
                onChange={(e) =>
                  setSettingsDraft({
                    ...currentSettings,
                    max_consecutive_days: Number(e.target.value),
                  })
                }
                className="w-full rounded border border-slate-300 px-3 py-1.5"
              />
            </label>
            <label className="text-sm">
              <span className="block text-xs font-semibold uppercase text-slate-600 mb-1">
                Rest vs Coverage
              </span>
              <select
                value={currentSettings.rest_vs_coverage ?? 'PROTECT_REST'}
                onChange={(e) =>
                  setSettingsDraft({ ...currentSettings, rest_vs_coverage: e.target.value })
                }
                className="w-full rounded border border-slate-300 px-3 py-1.5"
              >
                <option value="PROTECT_REST">PROTECT_REST (Default)</option>
                <option value="COVERAGE_FIRST">COVERAGE_FIRST</option>
              </select>
            </label>
            <label className="text-sm">
              <span className="block text-xs font-semibold uppercase text-slate-600 mb-1">
                Solver Time Limit (s)
              </span>
              <input
                type="number"
                min="1"
                max="120"
                value={currentSettings.solver_time_limit_seconds ?? 20}
                onChange={(e) =>
                  setSettingsDraft({
                    ...currentSettings,
                    solver_time_limit_seconds: Number(e.target.value),
                  })
                }
                className="w-full rounded border border-slate-300 px-3 py-1.5"
              />
            </label>
          </div>
          <label className="flex items-center gap-2 text-sm text-slate-700">
            <input
              type="checkbox"
              checked={Boolean(currentSettings.enforce_pending_leaves)}
              onChange={(e) =>
                setSettingsDraft({
                  ...currentSettings,
                  enforce_pending_leaves: e.target.checked,
                })
              }
            />
            <span>Enforce PENDING leaves as fixed blockers</span>
          </label>
          <button
            type="submit"
            className="rounded-md bg-slate-900 px-4 py-1.5 text-sm font-medium text-white"
          >
            Save Settings
          </button>
        </form>
      )}

      {/* Modals for CRUD */}
      <Modal
        open={modalKind === 'pod'}
        title={editing ? 'Edit Pod' : 'New Pod'}
        onClose={closeModal}
      >
        <EntityForm
          schema={podSchema}
          defaultValues={{
            name: editing?.name || '',
            lead_employee_id: editing?.lead_employee_id ? String(editing.lead_employee_id) : '',
          }}
          fields={[
            { name: 'name', label: 'Pod Name' },
            {
              name: 'lead_employee_id',
              label: 'Pod Lead',
              type: 'select',
              placeholder: 'Select lead (optional)',
              options: employees.map((e) => ({ value: String(e.id), label: e.name })),
            },
          ]}
          onSubmit={async (vals) => {
            const payload = {
              name: vals.name,
              lead_employee_id: vals.lead_employee_id ? Number(vals.lead_employee_id) : null,
            };
            await podMut.mutateAsync({
              method: editing ? 'PATCH' : 'POST',
              id: editing?.id,
              body: payload,
            });
            pushToast('Pod saved', 'success');
            closeModal();
          }}
          onCancel={closeModal}
        />
      </Modal>

      <Modal
        open={modalKind === 'employee'}
        title={editing ? 'Edit Employee' : 'New Employee'}
        onClose={closeModal}
      >
        <EntityForm
          schema={empSchema}
          defaultValues={{
            code: editing?.code || '',
            name: editing?.name || '',
            pod_id: editing?.pod_id || pods[0]?.id || '',
            role: editing?.role || 'AGENT',
            skills_csv: (editing?.skills || ['CS']).join(', '),
            preferred_csv: (editing?.preferred_off_weekdays || []).join(', '),
            max_backup_concurrency: editing?.max_backup_concurrency ?? 1,
            joined_on: editing?.joined_on || '2026-01-01',
            left_on: editing?.left_on || '',
          }}
          fields={[
            { name: 'code', label: 'Employee Code', placeholder: 'E037' },
            { name: 'name', label: 'Full Name' },
            {
              name: 'pod_id',
              label: 'Pod',
              type: 'select',
              options: pods.map((p) => ({ value: p.id, label: p.name })),
            },
            {
              name: 'role',
              label: 'Role',
              type: 'select',
              options: [
                { value: 'AGENT', label: 'AGENT' },
                { value: 'LEAD', label: 'LEAD' },
                { value: 'FLOATER', label: 'FLOATER' },
              ],
            },
            { name: 'skills_csv', label: 'Skills (comma-separated, e.g. CS, ACC)' },
            { name: 'preferred_csv', label: 'Preferred Off Weekdays (0=Mon .. 6=Sun)' },
            { name: 'max_backup_concurrency', label: 'Max Backup Concurrency', type: 'number' },
            { name: 'joined_on', label: 'Joined On', type: 'date' },
            { name: 'left_on', label: 'Left On (optional)', type: 'date' },
          ]}
          onSubmit={async (vals) => {
            const payload = {
              code: vals.code.trim(),
              name: vals.name.trim(),
              pod_id: vals.pod_id,
              role: vals.role,
              skills: vals.skills_csv
                .split(',')
                .map((s) => s.trim().toUpperCase())
                .filter(Boolean),
              preferred_off_weekdays: vals.preferred_csv
                .split(',')
                .map((s) => s.trim())
                .filter((s) => s !== '')
                .map(Number)
                .filter((n) => !Number.isNaN(n) && n >= 0 && n <= 6),
              max_backup_concurrency: vals.max_backup_concurrency,
              joined_on: vals.joined_on || null,
              left_on: vals.left_on || null,
            };
            await empMut.mutateAsync({
              method: editing ? 'PATCH' : 'POST',
              id: editing?.id,
              body: payload,
            });
            pushToast('Employee saved', 'success');
            closeModal();
          }}
          onCancel={closeModal}
        />
      </Modal>

      <Modal
        open={modalKind === 'brand'}
        title={editing ? 'Edit Brand' : 'New Brand'}
        onClose={closeModal}
      >
        <EntityForm
          schema={brandSchema}
          defaultValues={{
            name: editing?.name || '',
            code: editing?.code || '',
            pod_id: editing?.pod_id ? String(editing.pod_id) : '',
          }}
          fields={[
            { name: 'name', label: 'Brand Name' },
            { name: 'code', label: 'Code' },
            {
              name: 'pod_id',
              label: 'Home Pod',
              type: 'select',
              placeholder: 'Select pod (optional)',
              options: pods.map((p) => ({ value: String(p.id), label: p.name })),
            },
          ]}
          onSubmit={async (vals) => {
            await brandMut.mutateAsync({
              method: editing ? 'PATCH' : 'POST',
              id: editing?.id,
              body: {
                name: vals.name.trim(),
                code: vals.code.trim().toUpperCase(),
                pod_id: vals.pod_id ? Number(vals.pod_id) : null,
              },
            });
            pushToast('Brand saved', 'success');
            closeModal();
          }}
          onCancel={closeModal}
        />
      </Modal>

      <Modal
        open={modalKind === 'process'}
        title={editing ? 'Edit Process' : 'New Process'}
        onClose={closeModal}
      >
        <EntityForm
          schema={processSchema}
          defaultValues={{
            brand_id: editing?.brand_id || brands[0]?.id || '',
            process_type_id: editing?.process_type_id || processTypes[0]?.id || '',
            name: editing?.name || '',
            calendar_profile_id: editing?.calendar_profile_id || profiles[0]?.id || '',
            min_staff_default: editing?.min_staff_default ?? 1,
            priority: editing?.priority || 'NORMAL',
          }}
          fields={[
            {
              name: 'brand_id',
              label: 'Brand',
              type: 'select',
              options: brands.map((b) => ({ value: b.id, label: b.name })),
            },
            {
              name: 'process_type_id',
              label: 'Process Type',
              type: 'select',
              options: processTypes.map((pt) => ({ value: pt.id, label: `${pt.code} — ${pt.name}` })),
            },
            { name: 'name', label: 'Process Name' },
            {
              name: 'calendar_profile_id',
              label: 'Calendar Profile',
              type: 'select',
              options: profiles.map((cp) => ({ value: cp.id, label: cp.name })),
            },
            { name: 'min_staff_default', label: 'Min Staff Default', type: 'number' },
            {
              name: 'priority',
              label: 'Priority',
              type: 'select',
              options: [
                { value: 'NORMAL', label: 'NORMAL' },
                { value: 'HIGH', label: 'HIGH' },
              ],
            },
          ]}
          onSubmit={async (vals) => {
            await procMut.mutateAsync({
              method: editing ? 'PATCH' : 'POST',
              id: editing?.id,
              body: vals,
            });
            pushToast('Process saved', 'success');
            closeModal();
          }}
          onCancel={closeModal}
        />
      </Modal>

      <Modal open={modalKind === 'coverageRule'} title="New Coverage Rule" onClose={closeModal}>
        <EntityForm
          schema={coverageRuleSchema}
          defaultValues={{
            process_id: processes[0]?.id || '',
            weekday: '0',
            date: '',
            min_staff: 2,
            note: 'Monday minimum',
          }}
          fields={[
            {
              name: 'process_id',
              label: 'Process',
              type: 'select',
              options: processes.map((p) => ({ value: p.id, label: p.name })),
            },
            {
              name: 'weekday',
              label: 'Weekday (leave blank for specific date)',
              type: 'select',
              placeholder: 'None (use date or default)',
              options: WEEKDAY_NAMES.map((lbl, idx) => ({ value: String(idx), label: lbl })),
            },
            { name: 'date', label: 'Specific Date (optional)', type: 'date' },
            { name: 'min_staff', label: 'Minimum Staff', type: 'number' },
            { name: 'note', label: 'Note', type: 'text' },
          ]}
          onSubmit={async (vals) => {
            await ruleMut.mutateAsync({
              method: 'POST',
              body: {
                process_id: vals.process_id,
                weekday: vals.date ? null : vals.weekday !== '' ? Number(vals.weekday) : null,
                date: vals.date || null,
                min_staff: vals.min_staff,
                note: vals.note || null,
              },
            });
            pushToast('Coverage rule added', 'success');
            closeModal();
          }}
          onCancel={closeModal}
        />
      </Modal>

      <Modal open={modalKind === 'holiday'} title="Add Public Holiday" onClose={closeModal}>
        <EntityForm
          schema={holidaySchema}
          defaultValues={{ date: '2026-03-04', name: '', region: 'IN' }}
          fields={[
            { name: 'date', label: 'Date', type: 'date' },
            { name: 'name', label: 'Holiday Name' },
            { name: 'region', label: 'Region' },
          ]}
          onSubmit={async (vals) => {
            await holMut.mutateAsync({ method: 'POST', body: vals });
            pushToast('Holiday added', 'success');
            closeModal();
          }}
          onCancel={closeModal}
        />
      </Modal>
    </div>
  );
}

import React, { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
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
import { WEEKDAY_NAMES, formatPlainDate } from '../utils/dateHelpers.js';

const TAB_CONFIG = [
  {
    id: 'Employees',
    label: 'Employees',
    description: 'Everyone on your team, their skills, preferred weekly off days, and join or leave dates.',
  },
  {
    id: 'Pods',
    label: 'Teams',
    description: 'Groups of staff led by a team lead who look after a set of clients.',
  },
  {
    id: 'Brands',
    label: 'Clients',
    description: 'The clients your teams support.',
  },
  {
    id: 'Processes',
    label: 'Work types',
    description: 'The kinds of work for each client (such as Customer Support), their open days, and staff needed.',
  },
  {
    id: 'Assignments',
    label: 'Assignments',
    description: 'Who works on what: Main always covers it, Shared splits time, Backup only fills gaps.',
  },
  {
    id: 'Calendars',
    label: 'Calendars',
    description: 'Which days of the week a client is open, plus any special one-off open or closed dates.',
  },
  {
    id: 'Coverage Rules',
    label: 'Coverage Rules',
    description: 'How many people are needed on busy weekdays or special dates (overrides the default).',
  },
  {
    id: 'Holidays',
    label: 'Holidays',
    description: 'Public holidays for the year. Clients that observe holidays are closed on these dates.',
  },
  {
    id: 'Settings',
    label: 'Settings',
    description: 'Company-wide rest and scheduling defaults used whenever a new draft is built.',
  },
];

const podSchema = z.object({
  name: z.string().min(1, 'Team name required'),
  lead_employee_id: z.string().optional(),
});

const empSchema = z.object({
  code: z.string().min(1, 'Code required'),
  name: z.string().min(1, 'Name required'),
  pod_id: z.coerce.number().int().positive('Select team'),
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
  process_id: z.coerce.number().int().positive('Select work type'),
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

const ROLE_DISPLAY = {
  AGENT: 'Team member',
  LEAD: 'Lead',
  FLOATER: 'Floater',
};

export default function Setup() {
  const [searchParams] = useSearchParams();
  const initialTab = searchParams.get('tab');
  const [activeTab, setActiveTab] = useState(
    TAB_CONFIG.some((t) => t.id === initialTab) ? initialTab : 'Employees',
  );
  const [showHelp, setShowHelp] = useState(false);
  const { pushToast } = useRosterContext();

  useEffect(() => {
    if (initialTab && TAB_CONFIG.some((t) => t.id === initialTab)) {
      setActiveTab(initialTab);
    }
  }, [initialTab]);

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
  const currentTabMeta = TAB_CONFIG.find((t) => t.id === activeTab) || TAB_CONFIG[0];

  const closeModal = () => {
    setModalKind(null);
    setEditing(null);
  };

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-[#A5A79B]/50 bg-white p-4 shadow-sm space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-xl font-bold text-[#590907]">Team & Rules</h1>
              <button
                type="button"
                aria-label="Help for Team & Rules page"
                onClick={() => setShowHelp((v) => !v)}
                className="flex h-6 w-6 items-center justify-center rounded-full border border-[#A5A79B] text-xs font-bold text-[#590907] hover:bg-[#E8D2B5]/50"
              >
                ?
              </button>
            </div>
            <p className="mt-1 text-sm text-[#2A1A19]/80">
              Manage people, teams, clients, work types, assignments, calendars, holidays, and rest rules in one place.
            </p>
          </div>
        </div>

        {showHelp && (
          <div className="rounded-lg border border-[#A5A79B]/50 bg-[#F8F5F0] p-3 text-xs text-[#2A1A19]">
            Any changes made here take effect the next time you build a draft or click &ldquo;Check again&rdquo; on an existing draft.
          </div>
        )}

        <div className="grid grid-cols-1 gap-2 border-t border-[#A5A79B]/30 pt-2.5 text-xs text-[#2A1A19]/80 md:grid-cols-3">
          <div>
            <span className="font-semibold text-[#590907]">What you are looking at: </span>
            Your team setup, client calendars, and scheduling rules.
          </div>
          <div>
            <span className="font-semibold text-[#590907]">Is anything wrong? </span>
            If a client shows a Setup problem on Problems, assign someone under Assignments.
          </div>
          <div>
            <span className="font-semibold text-[#590907]">What to do next: </span>
            Pick a tab below to review or update any rule.
          </div>
        </div>
      </div>

      <div className="flex flex-wrap gap-1 border-b border-[#A5A79B]/50 pb-2">
        {TAB_CONFIG.map((tab) => (
          <button
            key={tab.id}
            type="button"
            onClick={() => setActiveTab(tab.id)}
            className={`rounded-md px-3 py-1.5 text-sm font-medium transition ${
              activeTab === tab.id
                ? 'bg-[#590907] text-[#E8D2B5]'
                : 'text-[#2A1A19]/75 hover:bg-[#E8D2B5]/50 hover:text-[#590907]'
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* One-line explanation at top of the active tab */}
      <div className="rounded-lg border border-[#A5A79B]/40 bg-[#E8D2B5]/35 px-4 py-2 text-xs font-medium text-[#590907]">
        {currentTabMeta.description}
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
              className="rounded-md bg-[#590907] px-3 py-1.5 text-sm font-semibold text-[#E8D2B5]"
            >
              Add Person
            </button>
          </div>
          <EntityTable
            columns={[
              { key: 'code', label: 'Staff code' },
              { key: 'name', label: 'Name' },
              { key: 'pod_id', label: 'Team', render: (r) => podMap[r.pod_id]?.name || r.pod_id },
              {
                key: 'role',
                label: 'Role',
                render: (r) => <Badge color="blue">{ROLE_DISPLAY[r.role] || r.role}</Badge>,
              },
              { key: 'skills', label: 'Skills', render: (r) => (r.skills || []).join(', ') || '—' },
              {
                key: 'preferred_off_weekdays',
                label: 'Preferred off days',
                render: (r) =>
                  (r.preferred_off_weekdays || []).map((w) => WEEKDAY_NAMES[w]).join(', ') || 'No preference',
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
              pushToast(`${row.name} marked inactive`, 'info');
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
              className="rounded-md bg-[#590907] px-3 py-1.5 text-sm font-semibold text-[#E8D2B5]"
            >
              Add Team
            </button>
          </div>
          <EntityTable
            columns={[
              { key: 'name', label: 'Team name' },
              {
                key: 'lead_employee_id',
                label: 'Team lead',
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
              className="rounded-md bg-[#590907] px-3 py-1.5 text-sm font-semibold text-[#E8D2B5]"
            >
              Add Client
            </button>
          </div>
          <EntityTable
            columns={[
              { key: 'code', label: 'Short code' },
              { key: 'name', label: 'Client name' },
              {
                key: 'pod_id',
                label: 'Main team',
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
              pushToast(`${row.name} marked inactive`, 'info');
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
              className="rounded-md bg-[#590907] px-3 py-1.5 text-sm font-semibold text-[#E8D2B5]"
            >
              Add Work Type
            </button>
          </div>
          <EntityTable
            columns={[
              { key: 'name', label: 'Work type' },
              {
                key: 'brand_id',
                label: 'Client',
                render: (r) => brandMap[r.brand_id]?.name || r.brand_id,
              },
              {
                key: 'calendar_profile_id',
                label: 'Open days calendar',
                render: (r) => profMap[r.calendar_profile_id]?.name || r.calendar_profile_id,
              },
              { key: 'min_staff_default', label: 'People needed per day' },
              {
                key: 'priority',
                label: 'Importance',
                render: (r) => (
                  <Badge color={r.priority === 'HIGH' ? 'red' : 'gray'}>
                    {r.priority === 'HIGH' ? 'High' : 'Normal'}
                  </Badge>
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
              pushToast(`${row.name} marked inactive`, 'info');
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
          <div className="flex justify-end">
            <button
              type="button"
              onClick={() => {
                setEditing(null);
                setModalKind('coverageRule');
              }}
              className="rounded-md bg-[#590907] px-3 py-1.5 text-sm font-semibold text-[#E8D2B5]"
            >
              Add Coverage Rule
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
                key: 'scope',
                label: 'When',
                render: (r) =>
                  r.date
                    ? formatPlainDate(r.date)
                    : r.weekday !== null && r.weekday !== undefined
                      ? `Every ${WEEKDAY_NAMES[r.weekday]}`
                      : 'All days',
              },
              { key: 'min_staff', label: 'People needed' },
              { key: 'note', label: 'Note' },
            ]}
            rows={coverageRules}
            onDelete={async (row) => {
              await ruleMut.mutateAsync({ method: 'DELETE', id: row.id });
              pushToast('Coverage rule removed', 'success');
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
              className="rounded-md bg-[#590907] px-3 py-1.5 text-sm font-semibold text-[#E8D2B5]"
            >
              Add Holiday
            </button>
          </div>
          <EntityTable
            columns={[
              { key: 'date', label: 'Date', render: (r) => formatPlainDate(r.date) },
              { key: 'name', label: 'Holiday name' },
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
          className="max-w-2xl space-y-4 rounded-xl border border-[#A5A79B]/50 bg-white p-5 shadow-sm"
        >
          <div className="space-y-4">
            <label className="block text-sm">
              <span className="block font-semibold text-[#590907] mb-1">
                Weekly offs per person per week
              </span>
              <span className="block text-xs text-[#2A1A19]/70 mb-1.5">
                Default: 1 day off in every 7-day week.
              </span>
              <input
                type="number"
                min="0"
                max="7"
                value={currentSettings.weekly_off_count ?? 1}
                onChange={(e) =>
                  setSettingsDraft({ ...currentSettings, weekly_off_count: Number(e.target.value) })
                }
                className="w-32 rounded border border-[#A5A79B] px-3 py-1.5 text-sm"
              />
            </label>

            <label className="block text-sm">
              <span className="block font-semibold text-[#590907] mb-1">
                Longest run of working days
              </span>
              <span className="block text-xs text-[#2A1A19]/70 mb-1.5">
                Default: 6 days in a row before a rest day is needed.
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
                className="w-32 rounded border border-[#A5A79B] px-3 py-1.5 text-sm"
              />
            </label>

            <label className="block text-sm">
              <span className="block font-semibold text-[#590907] mb-1">
                If a weekly off clashes with client cover
              </span>
              <select
                value={currentSettings.rest_vs_coverage ?? 'PROTECT_REST'}
                onChange={(e) =>
                  setSettingsDraft({ ...currentSettings, rest_vs_coverage: e.target.value })
                }
                className="w-full rounded border border-[#A5A79B] px-3 py-1.5 text-sm"
              >
                <option value="PROTECT_REST">
                  Keep the weekly off and show a gap (recommended)
                </option>
                <option value="COVERAGE_FIRST">
                  Cancel the weekly off to cover the client
                </option>
              </select>
            </label>

            <label className="block text-sm">
              <span className="block font-semibold text-[#590907] mb-1">
                Maximum time to search for the best schedule (seconds)
              </span>
              <span className="block text-xs text-[#2A1A19]/70 mb-1.5">
                Default: 20 seconds.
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
                className="w-32 rounded border border-[#A5A79B] px-3 py-1.5 text-sm"
              />
            </label>

            <label className="block text-sm">
              <span className="block font-semibold text-[#590907] mb-1">
                Automation level
              </span>
              <span className="block text-xs text-[#2A1A19]/70 mb-1.5">
                How much the system fixes on its own before asking you.
              </span>
              <select
                value={Number(currentSettings.automation_level ?? 2)}
                onChange={(e) =>
                  setSettingsDraft({
                    ...currentSettings,
                    automation_level: Number(e.target.value),
                  })
                }
                className="w-full rounded border border-[#A5A79B] px-3 py-1.5 text-sm"
              >
                <option value={1}>Suggest only — wait for me to approve every fix</option>
                <option value={2}>Auto-apply safe fixes (recommended)</option>
                <option value={3}>Full autopilot until final approval</option>
              </select>
            </label>

            <label className="block text-sm">
              <span className="block font-semibold text-[#590907] mb-1">
                Build next month&apos;s draft early (days before month start)
              </span>
              <span className="block text-xs text-[#2A1A19]/70 mb-1.5">
                Default: 10 days before the 1st of next month.
              </span>
              <input
                type="number"
                min="1"
                max="28"
                value={currentSettings.auto_build_days_before_month ?? 10}
                onChange={(e) =>
                  setSettingsDraft({
                    ...currentSettings,
                    auto_build_days_before_month: Number(e.target.value),
                  })
                }
                className="w-32 rounded border border-[#A5A79B] px-3 py-1.5 text-sm"
              />
            </label>
          </div>

          <label className="flex items-center gap-2 text-sm text-[#2A1A19]">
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
            <span>Hold pending leave requests off the schedule before they are approved</span>
          </label>

          <button
            type="submit"
            className="rounded-md bg-[#590907] px-4 py-2 text-sm font-semibold text-[#E8D2B5] hover:bg-[#590907]/90"
          >
            Save Settings
          </button>
        </form>
      )}

      {/* Modals for CRUD */}
      <Modal
        open={modalKind === 'pod'}
        title={editing ? 'Edit Team' : 'New Team'}
        onClose={closeModal}
      >
        <EntityForm
          schema={podSchema}
          defaultValues={{
            name: editing?.name || '',
            lead_employee_id: editing?.lead_employee_id ? String(editing.lead_employee_id) : '',
          }}
          fields={[
            { name: 'name', label: 'Team Name' },
            {
              name: 'lead_employee_id',
              label: 'Team Lead',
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
            pushToast('Team saved', 'success');
            closeModal();
          }}
          onCancel={closeModal}
        />
      </Modal>

      <Modal
        open={modalKind === 'employee'}
        title={editing ? 'Edit Person' : 'Add Person'}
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
            { name: 'code', label: 'Staff Code', placeholder: 'E037' },
            { name: 'name', label: 'Full Name' },
            {
              name: 'pod_id',
              label: 'Team',
              type: 'select',
              options: pods.map((p) => ({ value: p.id, label: p.name })),
            },
            {
              name: 'role',
              label: 'Role',
              type: 'select',
              options: [
                { value: 'AGENT', label: 'Team member' },
                { value: 'LEAD', label: 'Team lead' },
                { value: 'FLOATER', label: 'Floater (backup across teams)' },
              ],
            },
            { name: 'skills_csv', label: 'Skills (for example CS, ACC)' },
            { name: 'preferred_csv', label: 'Preferred off days (0=Mon .. 6=Sun)' },
            { name: 'max_backup_concurrency', label: 'Max backup clients per day', type: 'number' },
            { name: 'joined_on', label: 'Start date', type: 'date' },
            { name: 'left_on', label: 'Last working day (optional)', type: 'date' },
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
            pushToast('Person saved', 'success');
            closeModal();
          }}
          onCancel={closeModal}
        />
      </Modal>

      <Modal
        open={modalKind === 'brand'}
        title={editing ? 'Edit Client' : 'New Client'}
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
            { name: 'name', label: 'Client Name' },
            { name: 'code', label: 'Short Code' },
            {
              name: 'pod_id',
              label: 'Main Team',
              type: 'select',
              placeholder: 'Select team (optional)',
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
            pushToast('Client saved', 'success');
            closeModal();
          }}
          onCancel={closeModal}
        />
      </Modal>

      <Modal
        open={modalKind === 'process'}
        title={editing ? 'Edit Work Type' : 'New Work Type'}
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
              label: 'Client',
              type: 'select',
              options: brands.map((b) => ({ value: b.id, label: b.name })),
            },
            {
              name: 'process_type_id',
              label: 'Work Category',
              type: 'select',
              options: processTypes.map((pt) => ({ value: pt.id, label: `${pt.code} — ${pt.name}` })),
            },
            { name: 'name', label: 'Work Type Name' },
            {
              name: 'calendar_profile_id',
              label: 'Open Days Calendar',
              type: 'select',
              options: profiles.map((cp) => ({ value: cp.id, label: cp.name })),
            },
            { name: 'min_staff_default', label: 'People Needed Per Day', type: 'number' },
            {
              name: 'priority',
              label: 'Importance',
              type: 'select',
              options: [
                { value: 'NORMAL', label: 'Normal' },
                { value: 'HIGH', label: 'High (covered first when tight)' },
              ],
            },
          ]}
          onSubmit={async (vals) => {
            await procMut.mutateAsync({
              method: editing ? 'PATCH' : 'POST',
              id: editing?.id,
              body: vals,
            });
            pushToast('Work type saved', 'success');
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
              label: 'Client Work Type',
              type: 'select',
              options: processes.map((p) => ({ value: p.id, label: p.name })),
            },
            {
              name: 'weekday',
              label: 'Day of week (leave blank for specific date)',
              type: 'select',
              placeholder: 'None (use date or default)',
              options: WEEKDAY_NAMES.map((lbl, idx) => ({ value: String(idx), label: lbl })),
            },
            { name: 'date', label: 'Specific Date (optional)', type: 'date' },
            { name: 'min_staff', label: 'People Needed', type: 'number' },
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
          defaultValues={{ date: '2026-12-25', name: '', region: 'IN' }}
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

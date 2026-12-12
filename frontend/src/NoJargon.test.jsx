import React from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { vi } from 'vitest';
import App from './App.jsx';

const BANNED_PATTERNS = [
  { name: 'validate', re: /\bvalidate\b/i },
  { name: 'fingerprint', re: /\bfingerprint\b/i },
  { name: 'plan #', re: /\bplan\s*#/i },
  { name: 'level', re: /\blevel\b/i },
  { name: 'priority', re: /\bpriority\b/i },
  { name: 'OPEN', re: /\bOPEN\b/ },
  { name: 'process id', re: /\bprocess\s+id\b/i },
  { name: 'raw JSON', re: /\{[\s\n]*"[a-z_]+":/i },
  { name: 'ISO date', re: /\b20\d{2}-\d{2}-\d{2}\b/ },
];

function mockAllEndpoints() {
  return vi.fn(async (url) => {
    const u = String(url);
    let data = [];
    if (u.includes('/dashboard')) {
      data = {
        month: '2026-12',
        current_month: '2026-12',
        is_past_month: false,
        staff_count: 36,
        pod_count: 4,
        brand_count: 30,
        process_count: 62,
        pending_leaves_count: 1,
        active_plan: {
          id: 2,
          month: '2026-12',
          name: 'December 2026 Draft v1',
          version: 1,
          status: 'DRAFT',
          is_stale: false,
          open_blocker_count: 2,
        },
        coverage_pct: 96.4,
        required_shifts: 1718,
        covered_shifts: 1656,
        setup_problems_count: 1,
        schedule_problems_count: 1,
        problem_groups: [
          {
            group_id: 'COVERAGE_GAP:5:WEEKLY_OFF',
            kind: 'SCHEDULE',
            severity: 'BLOCKER',
            title: 'Skyline CS has nobody working on 3 days',
            explanation: 'Aditya is on weekly off on Tue 1 Dec, Mon 7 Dec and Mon 14 Dec.',
          },
        ],
      };
    } else if (u.includes('/plans/2/issues/grouped')) {
      data = {
        plan_id: 2,
        setup_count: 1,
        schedule_count: 1,
        total_groups: 2,
        groups: [
          {
            group_id: 'PROCESS_UNSTAFFED:20:NO_ASSIGNED_STAFF',
            kind: 'SETUP',
            severity: 'BLOCKER',
            state: 'OPEN',
            title: 'Crestline ACC has nobody assigned (25 days)',
            explanation: 'Nobody is assigned to Crestline ACC on Tue 1 Dec (+24 more).',
            issue_ids: [1],
            highlight_cells: [],
            setup_target_tab: 'Assignments',
            setup_action_label: 'Assign someone to Crestline ACC',
            recommended_fix: null,
            other_fixes: [],
          },
          {
            group_id: 'COVERAGE_GAP:5:WEEKLY_OFF',
            kind: 'SCHEDULE',
            severity: 'BLOCKER',
            state: 'OPEN',
            title: 'Skyline CS has nobody working on 3 days',
            explanation: 'Aditya is on weekly off on Tue 1 Dec, Mon 7 Dec and Mon 14 Dec.',
            issue_ids: [2],
            highlight_cells: [{ employee_id: 21, date: '2026-12-01' }],
            recommended_fix: {
              id: 'use_backup_9',
              issue_id: 2,
              label: 'Ask Isha from the team to help cover',
              preview: 'Covers Tue 1 Dec with no new problems.',
              new_blockers: 0,
              new_warnings: 0,
            },
            other_fixes: [],
          },
        ],
      };
    } else if (u.includes('/plans/2/roster')) {
      data = {
        plan_id: 2,
        month: '2026-12',
        view: 'company',
        days: [{ date: '2026-12-01', weekday: 1, is_weekend: false, holiday: null }],
        rows: [
          {
            employee: { id: 2, code: 'E002', name: 'Aarav', pod: 'Alpha', role: 'AGENT' },
            cells: [
              {
                date: '2026-12-01',
                status: 'WORK',
                locked: false,
                call_in: false,
                covers: ['Glowbar/CS'],
                issues: [],
              },
            ],
          },
        ],
        coverage: [
          {
            process_id: 1,
            brand_id: 1,
            brand: 'Glowbar',
            process: 'Glowbar/CS',
            date: '2026-12-01',
            required: 1,
            supply: 1,
            state: 'OK',
            off_employees: [],
          },
        ],
      };
    } else if (u.includes('/plans/2/coverage')) {
      data = {
        plan_id: 2,
        month: '2026-12',
        days: ['2026-12-01'],
        coverage: [
          {
            process_id: 2,
            brand_id: 2,
            brand: 'Skyline',
            process: 'Skyline/CS',
            priority: 'NORMAL',
            date: '2026-12-01',
            required: 1,
            supply: 0,
            state: 'GAP',
            off_employees: [{ id: 21, name: 'Aditya', status: 'WEEKLY_OFF' }],
          },
        ],
      };
    } else if (u.includes('/plans')) {
      data = [
        {
          id: 2,
          month: '2026-12',
          name: 'December 2026 Draft v1',
          version: 1,
          status: 'DRAFT',
          is_stale: false,
          open_blocker_count: 2,
        },
      ];
    } else if (u.includes('/employees')) {
      data = [
        {
          id: 2,
          code: 'E002',
          name: 'Aarav',
          pod_id: 1,
          role: 'AGENT',
          skills: ['CS'],
          preferred_off_weekdays: [6],
          active: true,
        },
      ];
    } else if (u.includes('/pods')) {
      data = [{ id: 1, name: 'Alpha', lead_employee_id: 2 }];
    } else if (u.includes('/brands')) {
      data = [{ id: 1, code: 'GLOW', name: 'Glowbar', pod_id: 1, active: true }];
    } else if (u.includes('/processes')) {
      data = [
        {
          id: 1,
          brand_id: 1,
          process_type_id: 1,
          name: 'Glowbar CS',
          calendar_profile_id: 1,
          min_staff_default: 1,
          priority: 'HIGH',
          active: true,
        },
      ];
    } else if (u.includes('/leaves')) {
      data = [
        {
          id: 10,
          employee_id: 2,
          start_date: '2026-12-14',
          end_date: '2026-12-16',
          type: 'PLANNED_LEAVE',
          status: 'PENDING',
          reason: 'Wedding travel',
        },
      ];
    } else if (u.includes('/audit')) {
      data = [
        {
          id: 1,
          ts: '2026-12-12T09:40:00Z',
          actor: 'MANAGER',
          action: 'plan.generate',
          plan_id: 2,
          payload: { month: '2026-12', version: 1 },
        },
      ];
    } else if (u.includes('/settings')) {
      data = { weekly_off_count: 1, max_consecutive_days: 6, rest_vs_coverage: 'PROTECT_REST' };
    }
    return {
      ok: true,
      headers: { get: () => 'application/json' },
      json: async () => data,
    };
  });
}

describe('Ground rule 2: No developer jargon or ISO dates in rendered screen text', () => {
  it('verifies every screen renders plain English with zero banned terms', async () => {
    vi.stubGlobal('fetch', mockAllEndpoints());
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });

    const { container } = render(
      <QueryClientProvider client={qc}>
        <MemoryRouter initialEntries={['/']}>
          <App />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    const checkNoBannedText = (screenName) => {
      const visibleText = container.textContent || '';
      for (const { name, re } of BANNED_PATTERNS) {
        expect(visibleText, `Found banned term "${name}" on ${screenName}`).not.toMatch(re);
      }
    };

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'Needs your decision' })).toBeInTheDocument();
    });
    checkNoBannedText('Home');

    for (const [linkText, waitText] of [
      ['Schedule', 'Covering another client'],
      ['Problems', 'Schedule problems (1)'],
      ['Leaves', 'Mon 14 Dec'],
      ['Client Coverage', 'Missing 1'],
      ['Team & Rules', 'Aarav'],
      ['History', 'Operations Manager built December 2026 draft (version 1).'],
    ]) {
      await userEvent.click(screen.getByRole('link', { name: linkText }));
      await waitFor(() => {
        expect(screen.getByText(waitText)).toBeInTheDocument();
      });
      checkNoBannedText(linkText);
    }

    // Also open global "How this works" modal
    await userEvent.click(screen.getByRole('button', { name: 'How this works' }));
    await waitFor(() => {
      expect(screen.getByText('Quick glossary')).toBeInTheDocument();
    });
    checkNoBannedText('How this works modal');

    vi.unstubAllGlobals();
  });
});

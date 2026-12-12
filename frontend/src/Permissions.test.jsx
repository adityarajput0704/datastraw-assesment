import React from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { vi } from 'vitest';
import App from './App.jsx';

describe('Role switcher and UI permissions', () => {
  function stubApi() {
    return vi.fn(async (url) => {
      const u = String(url);
      let data = [];
      if (u.includes('/pods')) {
        data = [
          { id: 1, name: 'Alpha', lead_employee_id: 1 },
          { id: 2, name: 'Bravo', lead_employee_id: 10 },
        ];
      } else if (u.includes('/employees')) {
        data = [
          { id: 1, code: 'E001', name: 'Neha', pod_id: 1, role: 'LEAD', active: true },
          { id: 2, code: 'E002', name: 'Aarav', pod_id: 1, role: 'AGENT', active: true },
        ];
      } else if (u.includes('/brands')) {
        data = [{ id: 1, code: 'GLOW', name: 'Glowbar', pod_id: 1, active: true }];
      } else if (u.includes('/processes')) {
        data = [{ id: 1, brand_id: 1, name: 'Glowbar CS', active: true }];
      } else if (u.includes('/dashboard')) {
        data = {
          month: '2026-12',
          staff_count: 36,
          pod_count: 4,
          brand_count: 30,
          process_count: 62,
          pending_leaves_count: 1,
          active_plan: { id: 2, month: '2026-12', version: 1, status: 'DRAFT', is_stale: false, open_blocker_count: 0 },
          coverage_pct: 95,
          required_shifts: 100,
          covered_shifts: 95,
          setup_problems_count: 0,
          schedule_problems_count: 0,
          problem_groups: [],
        };
      } else if (u.includes('/plans/2/issues/grouped')) {
        data = {
          plan_id: 2,
          setup_count: 0,
          schedule_count: 1,
          total_groups: 1,
          groups: [
            {
              group_id: 'COVERAGE_GAP:5:WEEKLY_OFF',
              kind: 'SCHEDULE',
              severity: 'BLOCKER',
              state: 'OPEN',
              title: 'Skyline CS has nobody working on 3 days',
              explanation: 'Aditya is on weekly off.',
              issue_ids: [10],
              highlight_cells: [],
              recommended_fix: null,
              other_fixes: [],
            },
          ],
        };
      } else if (u.includes('/plans/2/roster')) {
        data = {
          plan_id: 2,
          month: '2026-12',
          view: 'employee',
          days: [{ date: '2026-12-01', weekday: 1, is_weekend: false, holiday: null }],
          rows: [
            {
              employee: { id: 2, code: 'E002', name: 'Aarav', pod: 'Alpha', role: 'AGENT' },
              cells: [{ date: '2026-12-01', status: 'WORK', locked: false, call_in: false, covers: [], issues: [] }],
            },
          ],
          coverage: [],
        };
      } else if (u.includes('/plans')) {
        data = [{ id: 2, month: '2026-12', name: 'Dec Draft', version: 1, status: 'DRAFT', is_stale: false, open_blocker_count: 0 }];
      } else if (u.includes('/leaves')) {
        data = [{ id: 10, employee_id: 2, start_date: '2026-12-14', end_date: '2026-12-16', type: 'PLANNED_LEAVE', status: 'PENDING', reason: 'Trip' }];
      }
      return { ok: true, headers: { get: () => 'application/json' }, json: async () => data };
    });
  }

  it('hides Setup/History for Pod Lead, disables Publish & Leave as is with tooltip, and restricts Team Member nav', async () => {
    const fetchMock = stubApi();
    vi.stubGlobal('fetch', fetchMock);
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });

    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter initialEntries={['/issues']}>
          <App />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    await waitFor(() => {
      expect(screen.getByRole('link', { name: 'Team & Rules' })).toBeInTheDocument();
      expect(screen.getByRole('button', { name: 'Publish' })).toBeEnabled();
    });

    // Switch to Pod Lead
    await userEvent.selectOptions(screen.getByLabelText('Viewing as role'), 'POD_LEAD');
    expect(screen.queryByRole('link', { name: 'Team & Rules' })).not.toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'History' })).not.toBeInTheDocument();
    expect(screen.getByLabelText('Viewing as team')).toBeInTheDocument();

    // Navigate to Problems as Pod Lead -> Publish and Leave as is disabled with Ops Manager tooltip
    await userEvent.click(screen.getByRole('link', { name: 'Problems' }));
    await waitFor(() => {
      expect(screen.getByText('Skyline CS has nobody working on 3 days')).toBeInTheDocument();
    });
    const pubBtn = screen.getByRole('button', { name: 'Publish' });
    expect(pubBtn).toBeDisabled();
    expect(pubBtn).toHaveAttribute('title', 'Only the Operations Manager can publish.');
    const ackBtn = screen.getByRole('button', { name: 'Leave as is' });
    expect(ackBtn).toBeDisabled();
    expect(ackBtn).toHaveAttribute('title', 'Only the Operations Manager can accept an unfixed risk.');

    // Switch to Team Member -> sees only My Schedule and My Leaves
    await userEvent.selectOptions(screen.getByLabelText('Viewing as role'), 'TEAM_MEMBER');
    await waitFor(() => {
      expect(screen.getByLabelText('Viewing as person')).toBeInTheDocument();
    });
    expect(screen.getByRole('link', { name: 'My Schedule' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'My Leaves' })).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Problems' })).not.toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Client Coverage' })).not.toBeInTheDocument();

    // Verify headers include X-Role and X-Employee-Id
    const lastCallHeaders = fetchMock.mock.calls.at(-1)[1].headers;
    expect(lastCallHeaders['X-Role']).toBe('TEAM_MEMBER');
    expect(lastCallHeaders['X-Employee-Id']).toBe('2');

    vi.unstubAllGlobals();
  });
});

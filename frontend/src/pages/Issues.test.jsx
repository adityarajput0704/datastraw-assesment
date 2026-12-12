import React from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { vi } from 'vitest';
import Issues from './Issues.jsx';
import CellPopover from '../components/roster/CellPopover.jsx';
import ToastContainer from '../components/common/Toast.jsx';
import { RosterProvider } from '../state/RosterContext.jsx';

function wrap(ui) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <RosterProvider>
        <MemoryRouter>{ui}</MemoryRouter>
        <ToastContainer />
      </RosterProvider>
    </QueryClientProvider>,
  );
}

describe('Problems page and CellPopover', () => {
  it('renders Setup/Schedule tabs, Apply this fix, See other options, Leave as is, and blocks Publish', async () => {
    const ackCalls = [];
    const applyCalls = [];
    const fetchMock = vi.fn(async (url, opts = {}) => {
      const u = String(url);
      let data = [];
      if (u.includes('/plans/2/issues/group-acknowledge') && opts.method === 'POST') {
        const body = JSON.parse(opts.body);
        ackCalls.push(body);
        return {
          ok: true,
          headers: { get: () => 'application/json' },
          json: async () => ({ acknowledged_count: body.issue_ids.length, reason: body.reason }),
        };
      }
      if (u.includes('/plans/2/suggestions/apply') && opts.method === 'POST') {
        const body = JSON.parse(opts.body);
        applyCalls.push(body);
        return {
          ok: true,
          headers: { get: () => 'application/json' },
          json: async () => ({ applied: 'USE_BACKUP', issues_closed: [{ id: 10 }] }),
        };
      }
      if (u.includes('/plans?month=')) {
        data = [
          {
            id: 2,
            month: '2026-12',
            name: 'December 2026 Draft v1',
            status: 'DRAFT',
            version: 1,
            is_stale: false,
            open_blocker_count: 2,
          },
        ];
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
              code: 'PROCESS_UNSTAFFED',
              cause: 'NO_ASSIGNED_STAFF',
              state: 'OPEN',
              title: 'Crestline ACC has nobody assigned (25 days)',
              explanation: 'Nobody is assigned to Crestline ACC on Tue 1 Dec (+24 more). Assign someone in Team & Rules.',
              issue_ids: [1, 2],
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
              code: 'COVERAGE_GAP',
              cause: 'WEEKLY_OFF',
              state: 'OPEN',
              title: 'Skyline CS has nobody working on 3 days',
              explanation: 'Aditya is on weekly off on Tue 1 Dec, Mon 7 Dec and Mon 14 Dec.',
              issue_ids: [10, 11, 12],
              highlight_cells: [{ employee_id: 21, date: '2026-12-01' }],
              recommended_fix: {
                id: 'use_backup_9',
                issue_id: 10,
                type: 'USE_BACKUP',
                label: 'Ask Isha from the team to help cover',
                preview: 'Covers Tue 1 Dec without creating new gaps.',
                new_blockers: 0,
                new_warnings: 0,
              },
              other_fixes: [
                {
                  id: 'call_in_21',
                  issue_id: 10,
                  type: 'CALL_IN_WITH_COMP_OFF',
                  label: 'Call in Aditya (owes 1 comp-off day)',
                  preview: 'Ask Aditya to work on their weekly off.',
                  new_blockers: 0,
                  new_warnings: 1,
                },
              ],
            },
          ],
        };
      }
      return {
        ok: true,
        headers: { get: () => 'application/json' },
        json: async () => data,
      };
    });
    vi.stubGlobal('fetch', fetchMock);

    wrap(<Issues />);

    await waitFor(() => {
      expect(screen.getByText('Skyline CS has nobody working on 3 days')).toBeInTheDocument();
    });

    expect(screen.getByRole('button', { name: 'Setup problems (1)' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Schedule problems (1)' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Auto-fix nearby shifts' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Check again' })).toBeInTheDocument();

    const pubBtn = screen.getByRole('button', { name: 'Publish' });
    expect(pubBtn).toBeDisabled();

    // Expand other options & apply recommended fix
    await userEvent.click(screen.getByRole('button', { name: 'See other options' }));
    expect(screen.getByText('Call in Aditya (owes 1 comp-off day)')).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: 'Apply this fix' }));
    await waitFor(() => {
      expect(applyCalls.length).toBe(1);
      expect(applyCalls[0].suggestion_id).toBe('use_backup_9');
    });

    // Leave as is form with required reason
    await userEvent.click(screen.getByRole('button', { name: 'Leave as is' }));
    await userEvent.type(
      screen.getByLabelText(/Why is it OK to leave this/i),
      'Client approved backup handover',
    );
    await userEvent.click(screen.getByRole('button', { name: 'Save reason' }));

    await waitFor(() => {
      expect(ackCalls.length).toBe(1);
      expect(ackCalls[0].reason).toBe('Client approved backup handover');
      expect(ackCalls[0].issue_ids).toEqual([10, 11, 12]);
    });

    // Switch to Setup problems tab and confirm deep-link button exists
    await userEvent.click(screen.getByRole('button', { name: 'Setup problems (1)' }));
    expect(screen.getByText('Crestline ACC has nobody assigned (25 days)')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Assign someone to Crestline ACC' })).toHaveAttribute(
      'href',
      '/setup?tab=Assignments',
    );

    vi.unstubAllGlobals();
  });

  it('saves manual cell edit via CellPopover and displays delta toast', async () => {
    const fetchMock = vi.fn(async (url, opts = {}) => {
      if (String(url).includes('/entries') && opts.method === 'PUT') {
        return {
          ok: true,
          headers: { get: () => 'application/json' },
          json: async () => ({
            revision: 2,
            updated_count: 1,
            issues_closed: [{ id: 1 }],
            issues_opened: [{ id: 2, severity: 'BLOCKER', message: 'Glowbar CS uncovered' }],
          }),
        };
      }
      return {
        ok: true,
        headers: { get: () => 'application/json' },
        json: async () => ({}),
      };
    });
    vi.stubGlobal('fetch', fetchMock);

    const onClose = vi.fn();
    wrap(
      <CellPopover
        plan={{ id: 1, status: 'DRAFT', revision: 1 }}
        employee={{ id: 2, name: 'Aarav' }}
        cell={{ date: '2026-12-02', status: 'WORK', locked: false, call_in: false, issues: [] }}
        onClose={onClose}
      />,
    );

    await userEvent.selectOptions(screen.getByLabelText('Cell status'), 'WEEKLY_OFF');
    await userEvent.click(screen.getByRole('button', { name: 'Save & Lock' }));

    await waitFor(() => {
      expect(screen.getByText(/Closed 1 issue\(s\), opened 1/i)).toBeInTheDocument();
      expect(onClose).toHaveBeenCalled();
    });

    vi.unstubAllGlobals();
  });
});

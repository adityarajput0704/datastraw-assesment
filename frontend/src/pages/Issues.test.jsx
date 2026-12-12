import React from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import { vi } from 'vitest';
import Issues from './Issues.jsx';
import CellPopover from '../components/roster/CellPopover.jsx';
import ToastContainer from '../components/common/Toast.jsx';
import { RosterProvider } from '../state/RosterContext.jsx';

function wrap(ui) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <RosterProvider>
          {ui}
          <ToastContainer />
        </RosterProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('Issues page and CellPopover', () => {
  it('groups issues by cause, disables Publish with tooltip, and acknowledges BLOCKER with reason', async () => {
    const ackCalls = [];
    const fetchMock = vi.fn(async (url, opts = {}) => {
      const u = String(url);
      if (u.includes('/acknowledge') && opts.method === 'POST') {
        ackCalls.push(JSON.parse(opts.body));
        return {
          ok: true,
          headers: { get: () => 'application/json' },
          json: async () => ({ id: 101, state: 'ACKNOWLEDGED' }),
        };
      }
      let data = [];
      if (u.includes('/plans?') || u.endsWith('/plans')) {
        data = [
          {
            id: 1,
            month: '2026-03',
            version: 1,
            name: 'March v1',
            status: 'DRAFT',
            is_stale: false,
            open_blocker_count: 1,
          },
        ];
      } else if (u.includes('/issues')) {
        data = [
          {
            id: 101,
            code: 'COVERAGE_GAP',
            severity: 'BLOCKER',
            level: 'COVERAGE',
            date: '2026-03-08',
            employee_id: 2,
            process_id: 1,
            process_name: 'Glowbar CS',
            message: 'Glowbar CS has 0 of 1 required on 2026-03-08',
            details: { cause: 'WEEKLY_OFF' },
            state: 'OPEN',
          },
          {
            id: 102,
            code: 'COVERAGE_GAP',
            severity: 'BLOCKER',
            level: 'COVERAGE',
            date: '2026-03-15',
            employee_id: 2,
            process_id: 1,
            process_name: 'Glowbar CS',
            message: 'Glowbar CS has 0 of 1 required on 2026-03-15',
            details: { cause: 'WEEKLY_OFF' },
            state: 'OPEN',
          },
        ];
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
      expect(screen.getByText(/Glowbar CS has 2 days with nobody working for client/i)).toBeInTheDocument();
    });

    const pubBtn = screen.getByRole('button', { name: 'Publish Schedule' });
    expect(pubBtn).toBeDisabled();
    expect(pubBtn.getAttribute('title')).toContain('1 must-fix');

    await userEvent.click(screen.getByRole('button', { name: /See Fixes \(2\)/i }));
    const acceptBtns = screen.getAllByRole('button', { name: 'Accept with Reason' });
    await userEvent.click(acceptBtns[0]);
    await userEvent.type(
      screen.getByPlaceholderText(/Explain why this gap is accepted/i),
      'Client notified',
    );
    await userEvent.click(screen.getByRole('button', { name: 'Confirm Accept' }));

    await waitFor(() => {
      expect(ackCalls.length).toBe(1);
      expect(ackCalls[0].reason).toBe('Client notified');
    });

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
        cell={{ date: '2026-03-02', status: 'WORK', locked: false, call_in: false, issues: [] }}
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

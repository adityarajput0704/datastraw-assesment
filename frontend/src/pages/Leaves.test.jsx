import React from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { vi } from 'vitest';
import Leaves from './Leaves.jsx';
import { RosterProvider } from '../state/RosterContext.jsx';

describe('Leaves page', () => {
  it('renders plain dates, previews impact before approving, and approves with suggested cover', async () => {
    const patchCalls = [];
    const fetchMock = vi.fn(async (url, opts = {}) => {
      const u = String(url);
      if (u.includes('/leaves/10/impact') && opts.method === 'POST') {
        return {
          ok: true,
          headers: { get: () => 'application/json' },
          json: async () => ({
            leave_id: 10,
            employee_name: 'Aarav',
            affected_brands: ['Glowbar'],
            uncovered_days: [
              {
                date: '2026-12-14',
                date_label: 'Mon 14 Dec',
                process_id: 1,
                process: 'Glowbar CS',
                supply: 0,
                required: 1,
              },
            ],
            best_cover_suggestions: [
              {
                id: 'use_backup_9',
                cover_employee_id: 9,
                cover_employee_name: 'Isha',
                description: 'Ask Isha to cover Glowbar CS.',
              },
            ],
            summary: 'Approving this leaves Glowbar with nobody on Mon 14 Dec. Suggested cover: Isha.',
          }),
        };
      }
      if (opts.method === 'PATCH') {
        patchCalls.push({ u, body: JSON.parse(opts.body) });
        return {
          ok: true,
          headers: { get: () => 'application/json' },
          json: async () => ({
            id: 10,
            employee_id: 2,
            start_date: '2026-12-14',
            end_date: '2026-12-16',
            type: 'PLANNED_LEAVE',
            status: 'APPROVED',
            reason: 'Travel',
          }),
        };
      }
      const data = u.includes('/employees')
        ? [{ id: 2, code: 'E002', name: 'Aarav' }]
        : u.includes('/plans')
          ? [{ id: 2, month: '2026-12', status: 'DRAFT' }]
          : [
              {
                id: 10,
                employee_id: 2,
                start_date: '2026-12-14',
                end_date: '2026-12-16',
                type: 'PLANNED_LEAVE',
                status: 'PENDING',
                reason: 'Travel',
              },
            ];
      return {
        ok: true,
        headers: { get: () => 'application/json' },
        json: async () => data,
      };
    });
    vi.stubGlobal('fetch', fetchMock);

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <RosterProvider>
          <Leaves />
        </RosterProvider>
      </QueryClientProvider>,
    );

    await waitFor(() => {
      expect(screen.getByText('Aarav')).toBeInTheDocument();
      expect(screen.getByText('Mon 14 Dec')).toBeInTheDocument();
      expect(screen.getAllByText('Waiting for review').length).toBeGreaterThanOrEqual(1);
    });

    await userEvent.click(screen.getByRole('button', { name: 'See what happens if I approve' }));
    await waitFor(() => {
      expect(
        screen.getByText(/Approving this leaves Glowbar with nobody on Mon 14 Dec\. Suggested cover: Isha\./i),
      ).toBeInTheDocument();
    });

    await userEvent.click(screen.getByRole('button', { name: 'Approve and cover with Isha' }));
    await waitFor(() => {
      expect(patchCalls.length).toBe(1);
      expect(patchCalls[0].body.status).toBe('APPROVED');
    });

    vi.unstubAllGlobals();
  });
});

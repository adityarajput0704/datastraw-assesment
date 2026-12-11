import React from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { vi } from 'vitest';
import Leaves from './Leaves.jsx';
import { RosterProvider } from '../state/RosterContext.jsx';

describe('Leaves page', () => {
  it('renders leaves and approves a pending leave', async () => {
    const patchCalls = [];
    const fetchMock = vi.fn(async (url, opts = {}) => {
      const u = String(url);
      if (opts.method === 'PATCH') {
        patchCalls.push({ u, body: JSON.parse(opts.body) });
        return {
          ok: true,
          headers: { get: () => 'application/json' },
          json: async () => ({ id: 10, employee_id: 2, start_date: '2026-03-13', end_date: '2026-03-15', type: 'PLANNED_LEAVE', status: 'APPROVED', reason: 'Travel' }),
        };
      }
      const data = u.includes('/employees')
        ? [{ id: 2, code: 'E002', name: 'Aarav' }]
        : [
            {
              id: 10,
              employee_id: 2,
              start_date: '2026-03-13',
              end_date: '2026-03-15',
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
      expect(screen.getByRole('button', { name: 'Approve' })).toBeInTheDocument();
    });

    await userEvent.click(screen.getByRole('button', { name: 'Approve' }));
    await waitFor(() => {
      expect(patchCalls.length).toBe(1);
      expect(patchCalls[0].body.status).toBe('APPROVED');
    });

    vi.unstubAllGlobals();
  });
});

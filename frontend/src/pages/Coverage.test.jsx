import React from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { vi } from 'vitest';
import Coverage from './Coverage.jsx';
import { RosterProvider } from '../state/RosterContext.jsx';

describe('Client Coverage page', () => {
  it('groups by client, collapses covered clients by default, shows Missing N only on gaps, and supports toggle', async () => {
    const fetchMock = vi.fn(async (url) => {
      const u = String(url);
      let data = [];
      if (u.includes('/brands')) {
        data = [
          { id: 1, name: 'Glowbar' },
          { id: 2, name: 'Skyline' },
        ];
      } else if (u.includes('/plans?month=')) {
        data = [{ id: 2, month: '2026-12', name: 'Dec Draft', status: 'DRAFT', version: 1 }];
      } else if (u.includes('/plans/2/coverage')) {
        data = {
          plan_id: 2,
          month: '2026-12',
          days: ['2026-12-06', '2026-12-07'],
          coverage: [
            {
              process_id: 1,
              brand_id: 1,
              brand: 'Glowbar',
              process: 'Glowbar/CS',
              priority: 'HIGH',
              date: '2026-12-06',
              required: 1,
              supply: 1,
              state: 'OK',
              off_employees: [],
            },
            {
              process_id: 1,
              brand_id: 1,
              brand: 'Glowbar',
              process: 'Glowbar/CS',
              priority: 'HIGH',
              date: '2026-12-07',
              required: 0,
              supply: 0,
              state: 'CLOSED',
              off_employees: [],
            },
            {
              process_id: 2,
              brand_id: 2,
              brand: 'Skyline',
              process: 'Skyline/CS',
              priority: 'NORMAL',
              date: '2026-12-06',
              required: 1,
              supply: 1,
              state: 'AT_RISK',
              off_employees: [],
            },
            {
              process_id: 2,
              brand_id: 2,
              brand: 'Skyline',
              process: 'Skyline/CS',
              priority: 'NORMAL',
              date: '2026-12-07',
              required: 1,
              supply: 0,
              state: 'GAP',
              off_employees: [{ id: 21, name: 'Aditya', status: 'WEEKLY_OFF' }],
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

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <RosterProvider>
          <MemoryRouter>
            <Coverage />
          </MemoryRouter>
        </RosterProvider>
      </QueryClientProvider>,
    );

    await waitFor(() => {
      expect(screen.getByText('Skyline CS')).toBeInTheDocument();
    });

    // Only clients with problems shown by default (Glowbar row hidden)
    expect(screen.queryByRole('button', { name: /Glowbar/i })).not.toBeInTheDocument();
    expect(screen.getByText('Missing 1')).toBeInTheDocument();
    expect(
      screen.getByTitle('Skyline CS, Mon 7 Dec: 0 people working, 1 needed. Aditya is on weekly off.'),
    ).toBeInTheDocument();

    // Unchecking toggle shows Glowbar (collapsed by default)
    await userEvent.click(screen.getByLabelText('Show only clients with problems'));
    expect(screen.getByRole('button', { name: /Glowbar/i })).toBeInTheDocument();
    expect(screen.queryByText('Glowbar CS')).not.toBeInTheDocument();

    // Expanding Glowbar reveals its process and dash closed box
    await userEvent.click(screen.getByRole('button', { name: /Glowbar/i }));
    expect(screen.getByText('Glowbar CS')).toBeInTheDocument();
    expect(screen.getAllByText('-').length).toBeGreaterThanOrEqual(1);

    vi.unstubAllGlobals();
  });
});

import React from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { vi } from 'vitest';
import Setup from './Setup.jsx';
import { RosterProvider } from '../state/RosterContext.jsx';

function renderWithProviders(ui) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <RosterProvider>
        <MemoryRouter>{ui}</MemoryRouter>
      </RosterProvider>
    </QueryClientProvider>,
  );
}

describe('Setup page', () => {
  it('switches tabs and displays employees and coverage rules', async () => {
    const fetchMock = vi.fn(async (url) => {
      const u = String(url);
      let data = [];
      if (u.includes('/pods')) data = [{ id: 1, name: 'Alpha', lead_employee_id: 1 }];
      else if (u.includes('/employees'))
        data = [
          {
            id: 1,
            code: 'E002',
            name: 'Aarav',
            pod_id: 1,
            role: 'AGENT',
            skills: ['CS', 'ACC'],
            preferred_off_weekdays: [6],
            max_backup_concurrency: 1,
            active: true,
          },
        ];
      else if (u.includes('/processes'))
        data = [{ id: 1, brand_id: 1, process_type_id: 1, name: 'Glowbar CS', calendar_profile_id: 1, min_staff_default: 1, priority: 'HIGH', active: true }];
      else if (u.includes('/coverage-rules'))
        data = [{ id: 1, process_id: 1, weekday: 0, date: null, min_staff: 2, note: 'Monday min 2' }];
      else if (u.includes('/settings'))
        data = { weekly_off_count: 1, max_consecutive_days: 6, rest_vs_coverage: 'PROTECT_REST' };
      return {
        ok: true,
        headers: { get: () => 'application/json' },
        json: async () => data,
      };
    });
    vi.stubGlobal('fetch', fetchMock);

    renderWithProviders(<Setup />);

    await waitFor(() => {
      expect(screen.getByText('Aarav')).toBeInTheDocument();
    });

    await userEvent.click(screen.getByRole('button', { name: 'Coverage Rules' }));
    await waitFor(() => {
      expect(screen.getByText('Monday min 2')).toBeInTheDocument();
    });

    vi.unstubAllGlobals();
  });
});

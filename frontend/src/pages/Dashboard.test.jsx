import React from 'react';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { vi } from 'vitest';
import Dashboard from './Dashboard.jsx';
import { RosterProvider } from '../state/RosterContext.jsx';

vi.mock('../api/planHooks.js', () => ({
  useDashboard: () => ({
    isLoading: false,
    data: {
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
        open_blocker_count: 12,
      },
      coverage_pct: 96.4,
      required_shifts: 1718,
      covered_shifts: 1656,
      setup_problems_count: 1,
      schedule_problems_count: 6,
      problem_groups: [
        {
          group_id: 'PROCESS_UNSTAFFED:20:UNSTAFFED',
          kind: 'SETUP',
          severity: 'BLOCKER',
          title: 'Crestline ACC has nobody assigned (25 days)',
          explanation: 'Nobody is assigned to Crestline ACC on Tue 1 Dec (+24 more).',
        },
        {
          group_id: 'COVERAGE_GAP:5:WEEKLY_OFF',
          kind: 'SCHEDULE',
          severity: 'BLOCKER',
          title: 'Skyline CS has nobody working on 3 days',
          explanation: 'Aditya is on weekly off on Tue 1 Dec, Mon 7 Dec and Mon 14 Dec.',
        },
      ],
    },
  }),
  useGeneratePlan: () => ({ mutateAsync: vi.fn(), isPending: false }),
  useJobStatus: () => ({ data: null }),
}));

describe('Home guided checklist', () => {
  it('renders plain-English checklist, status banner, number cards, and grouped problems', () => {
    const queryClient = new QueryClient();
    render(
      <QueryClientProvider client={queryClient}>
        <RosterProvider>
          <MemoryRouter>
            <Dashboard />
          </MemoryRouter>
        </RosterProvider>
      </QueryClientProvider>,
    );

    expect(screen.getByRole('heading', { name: /December 2026 roster/i })).toBeInTheDocument();
    expect(
      screen.getByText(/Follow the 3 steps below\. The system builds the schedule\./i),
    ).toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent(
      /Draft ready\. 7 problems stop you from publishing\./i,
    );

    expect(screen.getByText('Check the inputs')).toBeInTheDocument();
    expect(screen.getByText('Build the schedule')).toBeInTheDocument();
    expect(screen.getByText('Fix problems and publish')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Fix setup' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Open schedule' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Fix problems (7)' })).toBeInTheDocument();

    expect(screen.getByText('Team: 36 people, 30 clients')).toBeInTheDocument();
    expect(screen.getByText('Clients covered: 96.4%')).toBeInTheDocument();
    expect(
      screen.getByText('Clients have someone working on 1656 of 1718 needed days'),
    ).toBeInTheDocument();
    expect(screen.getByText('Leave requests waiting: 1')).toBeInTheDocument();
    expect(screen.getByText('Problems: 7 (block publishing)')).toBeInTheDocument();

    expect(screen.getByText('What needs your attention')).toBeInTheDocument();
    expect(screen.getByText('Crestline ACC has nobody assigned (25 days)')).toBeInTheDocument();
    expect(screen.getAllByRole('link', { name: 'Fix' })).toHaveLength(2);
    expect(screen.getByRole('link', { name: 'See all problems' })).toBeInTheDocument();
  });
});

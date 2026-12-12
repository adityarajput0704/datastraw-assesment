import React from 'react';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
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
      active_plan: {
        id: 2,
        month: '2026-12',
        name: 'December 2026 Draft v1',
        version: 1,
        status: 'DRAFT',
      },
      coverage_pct: 96.4,
      required_shifts: 1718,
      covered_shifts: 1656,
    },
  }),
  useInbox: () => ({
    isLoading: false,
    data: {
      month: '2026-12',
      plan: { id: 2, name: 'December 2026 Draft v1', status: 'DRAFT', version: 1 },
      total_decisions_waiting: 2,
      unread_count: 1,
      top_decisions: [
        {
          id: 'leave-1',
          kind: 'leave',
          leave_id: 1,
          employee_id: 2,
          title: 'Aarav requested leave (Mon 14 Dec to Wed 16 Dec)',
          summary: 'Approving this leaves Glowbar with nobody on 3 days.',
          badge: 'Creates a gap: suggested cover Isha',
          recommended_label: 'Approve and cover with Isha',
          recommended_action: 'approve_and_cover',
          other_options: [{ label: 'Reject request', action: 'reject' }],
        },
        {
          id: 'issue-skyline',
          kind: 'issue_group',
          plan_id: 2,
          issue_ids: [10],
          representative_issue_id: 10,
          title: 'Skyline CS has nobody working on 3 days',
          summary: 'Aditya is on weekly off on Tue 1 Dec, Mon 7 Dec and Mon 14 Dec.',
          badge: 'Needs judgement',
          recommended_label: 'Ask Isha to cover',
          recommended_action: 'apply_suggestion',
          recommended_suggestion_id: 's1',
          other_options: [],
        },
      ],
      waiting_for_approval: [
        {
          id: 'leave-1',
          title: 'Aarav requested leave (Mon 14 Dec to Wed 16 Dec)',
          badge: 'Creates a gap: suggested cover Isha',
        },
      ],
      needs_judgement: [
        {
          id: 'issue-skyline',
          title: 'Skyline CS has nobody working on 3 days',
          summary: 'Aditya is on weekly off on Tue 1 Dec, Mon 7 Dec and Mon 14 Dec.',
        },
      ],
      done_for_you: [
        {
          id: 'auto-1',
          summary: 'Auto: Isha now covers Glowbar on Mon 14 Dec.',
        },
      ],
    },
  }),
  useInboxDecide: () => ({ mutateAsync: vi.fn(), isPending: false }),
  useGeneratePlan: () => ({ mutateAsync: vi.fn(), isPending: false }),
  useJobStatus: () => ({ data: null }),
  usePlanSummary: () => ({ data: null }),
  usePublishPlan: () => ({ mutateAsync: vi.fn(), isPending: false }),
}));

describe('Needs your decision Approvals Inbox', () => {
  it('renders top decisions, three inbox sections, See other options, and publish button', async () => {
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

    expect(screen.getByRole('heading', { name: 'Needs your decision' })).toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent(
      /2 decisions waiting before December 2026 can be published\./i,
    );

    expect(screen.getByText('Waiting for approval (1)')).toBeInTheDocument();
    expect(screen.getByText('Needs your judgement (1)')).toBeInTheDocument();
    expect(screen.getByText('Done for you (1)')).toBeInTheDocument();
    expect(screen.getByText('Auto: Isha now covers Glowbar on Mon 14 Dec.')).toBeInTheDocument();

    const publishBtn = screen.getByRole('button', { name: 'Approve and publish' });
    expect(publishBtn).toBeDisabled();
    expect(publishBtn).toHaveAttribute(
      'title',
      'Cannot publish yet: 2 decisions waiting',
    );

    await userEvent.click(screen.getAllByRole('button', { name: 'See other options' })[0]);
    expect(screen.getByRole('button', { name: 'Reject request' })).toBeInTheDocument();
  });
});

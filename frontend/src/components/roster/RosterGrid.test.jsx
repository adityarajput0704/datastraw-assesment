import React from 'react';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { vi } from 'vitest';
import CoverageStrip from './CoverageStrip.jsx';
import RosterGrid from './RosterGrid.jsx';
import ViewTabs from './ViewTabs.jsx';

const sampleRoster = {
  plan_id: 1,
  month: '2026-03',
  view: 'company',
  days: [
    { date: '2026-03-01', weekday: 6, is_weekend: true, holiday: null },
    { date: '2026-03-02', weekday: 0, is_weekend: false, holiday: null },
    { date: '2026-03-04', weekday: 2, is_weekend: false, holiday: 'Holi' },
  ],
  rows: [
    {
      employee: { id: 2, code: 'E002', name: 'Aarav', pod: 'Alpha', role: 'AGENT' },
      cells: [
        {
          date: '2026-03-01',
          status: 'WEEKLY_OFF',
          locked: true,
          call_in: false,
          source: 'MANUAL',
          covers: [],
          issues: [{ id: 10, severity: 'BLOCKER', message: 'Glowbar CS uncovered' }],
        },
        {
          date: '2026-03-02',
          status: 'WORK',
          locked: false,
          call_in: false,
          source: 'AUTO',
          covers: ['Glowbar/CS'],
          issues: [{ id: 11, severity: 'WARNING', message: 'Streak warning' }],
        },
        {
          date: '2026-03-04',
          status: 'HOLIDAY_OFF',
          locked: false,
          call_in: false,
          source: 'AUTO',
          covers: [],
          issues: [],
        },
      ],
    },
  ],
  coverage: [
    {
      process_id: 1,
      process: 'Glowbar/CS',
      date: '2026-03-01',
      required: 1,
      supply: 0,
      state: 'GAP',
      off_employees: [{ id: 2, name: 'Aarav', status: 'WEEKLY_OFF' }],
    },
    {
      process_id: 1,
      process: 'Glowbar/CS',
      date: '2026-03-02',
      required: 1,
      supply: 1,
      state: 'OK',
      off_employees: [],
    },
    {
      process_id: 1,
      process: 'Glowbar/CS',
      date: '2026-03-04',
      required: 0,
      supply: 0,
      state: 'CLOSED',
      off_employees: [],
    },
  ],
};

describe('RosterGrid, CoverageStrip, and ViewTabs', () => {
  it('renders cell statuses, locks, issue markers, and highlights selected cells', () => {
    render(
      <RosterGrid
        roster={sampleRoster}
        highlightedCells={[{ employeeId: 2, date: '2026-03-01' }]}
      />,
    );

    expect(screen.getByText('Pod Alpha')).toBeInTheDocument();
    expect(screen.getByText('Aarav')).toBeInTheDocument();
    expect(screen.getByText('Holi')).toBeInTheDocument();
    expect(screen.getByText('WO')).toBeInTheDocument();
    expect(screen.getByText('W')).toBeInTheDocument();
    expect(screen.getByText('H')).toBeInTheDocument();
    expect(screen.getByLabelText('Locked')).toBeInTheDocument();
    expect(screen.getByTestId('issue-marker-blocker')).toBeInTheDocument();
    expect(screen.getByTestId('issue-marker-warning')).toBeInTheDocument();
  });

  it('renders CoverageStrip with GAP and OK states', () => {
    render(<CoverageStrip days={sampleRoster.days} coverage={sampleRoster.coverage} />);
    const gapCell = screen.getByText('0/1');
    expect(gapCell).toHaveAttribute('data-cov-state', 'GAP');
    const okCell = screen.getByText('1/1');
    expect(okCell).toHaveAttribute('data-cov-state', 'OK');
  });

  it('switches views via ViewTabs', async () => {
    const onViewChange = vi.fn();
    render(
      <ViewTabs
        view="company"
        onViewChange={onViewChange}
        filters={{ podId: '', brandId: '', processId: '', employeeId: '' }}
        onFilterChange={vi.fn()}
        pods={[{ id: 1, name: 'Alpha' }]}
        brands={[]}
        processes={[]}
        employees={[]}
      />,
    );

    await userEvent.click(screen.getByRole('button', { name: 'One Team' }));
    expect(onViewChange).toHaveBeenCalledWith('pod');
  });
});

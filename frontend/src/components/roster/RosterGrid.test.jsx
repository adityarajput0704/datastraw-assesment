import React from 'react';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { vi } from 'vitest';
import CoverageStrip from './CoverageStrip.jsx';
import Legend from '../common/Legend.jsx';
import RosterGrid from './RosterGrid.jsx';
import ViewTabs from './ViewTabs.jsx';

const sampleRoster = {
  plan_id: 1,
  month: '2026-12',
  view: 'company',
  days: [
    { date: '2026-12-01', weekday: 1, is_weekend: false, holiday: null },
    { date: '2026-12-02', weekday: 2, is_weekend: false, holiday: null },
    { date: '2026-12-25', weekday: 4, is_weekend: false, holiday: 'Christmas' },
  ],
  rows: [
    {
      employee: { id: 2, code: 'E002', name: 'Aarav', pod: 'Alpha', role: 'AGENT' },
      cells: [
        {
          date: '2026-12-01',
          status: 'WEEKLY_OFF',
          locked: true,
          call_in: false,
          source: 'MANUAL',
          covers: [],
          issues: [{ id: 10, severity: 'BLOCKER', message: 'Glowbar CS has nobody working.' }],
        },
        {
          date: '2026-12-02',
          status: 'WORK',
          locked: false,
          call_in: false,
          source: 'AUTO',
          covers: ['Glowbar/CS'],
          issues: [{ id: 11, severity: 'WARNING', message: 'Long working streak.' }],
        },
        {
          date: '2026-12-25',
          status: 'HOLIDAY_OFF',
          locked: false,
          call_in: false,
          source: 'AUTO',
          covers: [],
          issues: [],
        },
      ],
    },
    {
      employee: { id: 9, code: 'E009', name: 'Isha', pod: 'Alpha', role: 'FLOATER' },
      cells: [
        {
          date: '2026-12-01',
          status: 'WORK',
          locked: false,
          call_in: false,
          source: 'AUTO',
          covers: ['Glowbar/CS'],
          note: 'Covering Glowbar CS',
          issues: [],
        },
        {
          date: '2026-12-02',
          status: 'WORK',
          locked: false,
          call_in: false,
          source: 'AUTO',
          covers: [],
          issues: [],
        },
        {
          date: '2026-12-25',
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
      date: '2026-12-01',
      required: 1,
      supply: 0,
      state: 'GAP',
      off_employees: [{ id: 2, name: 'Aarav', status: 'WEEKLY_OFF' }],
    },
    {
      process_id: 1,
      process: 'Glowbar/CS',
      date: '2026-12-02',
      required: 1,
      supply: 1,
      state: 'OK',
      off_employees: [],
    },
    {
      process_id: 1,
      process: 'Glowbar/CS',
      date: '2026-12-25',
      required: 0,
      supply: 0,
      state: 'CLOSED',
      off_employees: [],
    },
  ],
};

describe('RosterGrid, CoverageStrip, Legend, and ViewTabs', () => {
  it('renders plain tooltips, client sub-labels, Floater badge, and red-dot callback', async () => {
    const onDotClick = vi.fn();
    render(
      <RosterGrid
        roster={sampleRoster}
        highlightedCells={[{ employeeId: 2, date: '2026-12-01' }]}
        employeeClientsMap={{ 2: 'Glowbar' }}
        onProblemDotClick={onDotClick}
      />,
    );

    expect(screen.getByText('Team Alpha')).toBeInTheDocument();
    expect(screen.getByText('Aarav')).toBeInTheDocument();
    expect(screen.getByText('Glowbar')).toBeInTheDocument();
    expect(screen.getByText('Floater')).toHaveAttribute(
      'title',
      'Floaters are backup staff who help other teams.',
    );
    expect(screen.getByText('Christmas')).toBeInTheDocument();
    expect(screen.getByText('WO')).toBeInTheDocument();
    expect(screen.getByText('W+')).toBeInTheDocument();
    expect(screen.getByLabelText('Locked')).toBeInTheDocument();
    expect(
      screen.getByTitle(/Aarav works on Wed 2 Dec\. Covers Glowbar CS\./i),
    ).toBeInTheDocument();

    await userEvent.click(screen.getByTestId('issue-marker-blocker'));
    expect(onDotClick).toHaveBeenCalledTimes(1);
    expect(screen.getByTestId('issue-marker-warning')).toBeInTheDocument();
  });

  it('renders all 9 legend items in plain English', () => {
    render(<Legend />);
    expect(screen.getByText('Working')).toBeInTheDocument();
    expect(screen.getByText('Weekly off')).toBeInTheDocument();
    expect(screen.getByText('Client closed')).toBeInTheDocument();
    expect(screen.getByText('Public holiday')).toBeInTheDocument();
    expect(screen.getByText('Approved leave')).toBeInTheDocument();
    expect(screen.getByText('Comp-off day')).toBeInTheDocument();
    expect(screen.getByText('Not employed')).toBeInTheDocument();
    expect(screen.getByText('Covering another client')).toBeInTheDocument();
    expect(screen.getByText('Locked by you')).toBeInTheDocument();
    expect(screen.getByText('Problem on this day')).toBeInTheDocument();
  });

  it('renders CoverageStrip with GAP and OK states', () => {
    render(<CoverageStrip days={sampleRoster.days} coverage={sampleRoster.coverage} />);
    const gapCell = screen.getByText('0/1');
    expect(gapCell).toHaveAttribute('data-cov-state', 'GAP');
    const okCell = screen.getByText('1/1');
    expect(okCell).toHaveAttribute('data-cov-state', 'OK');
  });

  it('switches views via ViewTabs using plain labels', async () => {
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

    expect(screen.getByRole('button', { name: 'One client' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'One process' })).toHaveAttribute(
      'title',
      'A process is a type of work for a client, for example Customer Support',
    );
    await userEvent.click(screen.getByRole('button', { name: 'One team' }));
    expect(onViewChange).toHaveBeenCalledWith('pod');
  });
});

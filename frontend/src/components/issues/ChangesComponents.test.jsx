import React from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { vi } from 'vitest';
import DiffViewer from './DiffViewer.jsx';
import ImpactPreview from './ImpactPreview.jsx';
import SuggestionList from './SuggestionList.jsx';
import { RosterProvider } from '../../state/RosterContext.jsx';

function wrap(ui) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <RosterProvider>{ui}</RosterProvider>
    </QueryClientProvider>,
  );
}

describe('ImpactPreview, SuggestionList, and DiffViewer', () => {
  it('renders ImpactPreview affected brands and daily supply table', () => {
    render(
      <ImpactPreview
        impact={{
          affected_brands: ['Glowbar'],
          issues_opened: [{ severity: 'BLOCKER', message: 'Glowbar CS uncovered on 2026-03-14' }],
          issues_closed: [],
          daily_supply_vs_required: [
            { process: 'Glowbar CS', date: '2026-03-14', supply: 0, required: 1 },
          ],
        }}
      />,
    );

    expect(screen.getByText('1 issue(s) would open')).toBeInTheDocument();
    expect(screen.getByText('Glowbar')).toBeInTheDocument();
    expect(screen.getByText('0 / 1')).toBeInTheDocument();
  });

  it('loads and applies ranked suggestions via SuggestionList', async () => {
    const applyCalls = [];
    const fetchMock = vi.fn(async (url, opts = {}) => {
      if (String(url).includes('/suggestions/apply') && opts.method === 'POST') {
        applyCalls.push(JSON.parse(opts.body));
        return {
          ok: true,
          headers: { get: () => 'application/json' },
          json: async () => ({ applied: 'USE_BACKUP', issues_closed: [{ id: 10 }] }),
        };
      }
      return {
        ok: true,
        headers: { get: () => 'application/json' },
        json: async () => [
          {
            id: 'use_backup_9',
            type: 'USE_BACKUP',
            label: 'Use backup Isha',
            description: 'Assign Isha to cover Glowbar CS',
            new_blockers: 0,
            issues_closed: 1,
            warning_labels: [],
          },
        ],
      };
    });
    vi.stubGlobal('fetch', fetchMock);

    wrap(
      <SuggestionList
        planId={1}
        issue={{ id: 10, code: 'COVERAGE_GAP', date: '2026-03-14', process_id: 1 }}
      />,
    );

    await userEvent.click(screen.getByRole('button', { name: 'Show Ranked Suggestions' }));
    await waitFor(() => {
      expect(screen.getByText('Use backup Isha')).toBeInTheDocument();
    });

    await userEvent.click(screen.getByRole('button', { name: 'Apply' }));
    await waitFor(() => {
      expect(applyCalls.length).toBe(1);
      expect(applyCalls[0].suggestion_id).toBe('use_backup_9');
    });

    vi.unstubAllGlobals();
  });

  it('renders DiffViewer changes and calls onApply', async () => {
    const onApply = vi.fn();
    render(
      <DiffViewer
        proposal={{
          changed_cells: [
            { employee_name: 'Isha', date: '2026-03-14', old_status: 'WEEKLY_OFF', new_status: 'WORK' },
          ],
          issues_closed: [{ code: 'COVERAGE_GAP' }],
          issues_opened: [],
          fairness_delta: 0,
        }}
        onApply={onApply}
        onDiscard={vi.fn()}
      />,
    );

    expect(screen.getByText('Isha')).toBeInTheDocument();
    expect(screen.getByText('1 cell(s) changed')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Apply Repair' }));
    expect(onApply).toHaveBeenCalledTimes(1);
  });
});

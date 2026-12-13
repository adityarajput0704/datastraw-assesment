import React from 'react';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { vi } from 'vitest';
import App from './App.jsx';

describe('App scaffold and How this works', () => {
  it('renders plain navigation, Home roster title, and opens How this works glossary', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url) => ({
        ok: true,
        headers: { get: () => 'application/json' },
        json: async () =>
          String(url).endsWith('/startup') ? { status: 'ready', month: '2026-12' } : [],
      })),
    );
    const queryClient = new QueryClient();
    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <App />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    expect(await screen.findByText('Smart Roster')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Problems' })).toBeInTheDocument();
    expect(screen.getByText('Viewing as:')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: /Needs your decision/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Notifications/i })).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: 'How this works' }));
    expect(screen.getByText('How Smart Roster works')).toBeInTheDocument();
    expect(screen.getByText('From setup to published schedule in 8 steps')).toBeInTheDocument();
    expect(screen.getByText('Quick glossary')).toBeInTheDocument();
    expect(screen.getByText('Comp-off')).toBeInTheDocument();
    vi.unstubAllGlobals();
  });
});

import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { getHubTheme } from '../../../styles/themes';
import { mapBudgetSnapshotDto, type BudgetSnapshotDto } from '../../../types/api';
import type { BudgetSnapshot } from '../../../types/domain';
import { HubShell } from '../../shell/HubShell';
import { BudgetMeter } from '../BudgetMeter';
import { RuntimeGuardrailBanner } from '../GuardrailBanner';

const SAMPLE_BUDGET: BudgetSnapshotDto = {
  canonical_currency: 'USD',
  enabled_currencies: ['USD', 'EGP', 'EUR'],
  fx_rates: { USD: 1.0, EGP: 50.0, EUR: 0.92 },
  fx_source: 'redis',
  user_daily: {
    spent_usd: 1.25,
    cap_usd: 5.0,
    remaining_usd: 3.75,
    percent_used: 25.0,
    exceeded: false,
    currencies: {
      USD: {
        rate: 1.0,
        spent: 1.25,
        cap: 5.0,
        remaining: 3.75,
        formatted_spent: '$1.25',
        formatted_cap: '$5.00',
        formatted_remaining: '$3.75',
      },
      EGP: {
        rate: 50.0,
        spent: 62.5,
        cap: 250.0,
        remaining: 187.5,
        formatted_spent: 'EGP 62.50',
        formatted_cap: 'EGP 250.00',
        formatted_remaining: 'EGP 187.50',
      },
      EUR: {
        rate: 0.92,
        spent: 1.15,
        cap: 4.6,
        remaining: 3.45,
        formatted_spent: 'EUR 1.15',
        formatted_cap: 'EUR 4.60',
        formatted_remaining: 'EUR 3.45',
      },
    },
  },
  user_monthly: {
    spent_usd: 10.0,
    cap_usd: 50.0,
    remaining_usd: 40.0,
    percent_used: 20.0,
    exceeded: false,
    currencies: {
      USD: {
        rate: 1.0,
        spent: 10.0,
        cap: 50.0,
        remaining: 40.0,
        formatted_spent: '$10.00',
        formatted_cap: '$50.00',
        formatted_remaining: '$40.00',
      },
      EGP: {
        rate: 50.0,
        spent: 500.0,
        cap: 2500.0,
        remaining: 2000.0,
        formatted_spent: 'EGP 500.00',
        formatted_cap: 'EGP 2,500.00',
        formatted_remaining: 'EGP 2,000.00',
      },
      EUR: {
        rate: 0.92,
        spent: 9.2,
        cap: 46.0,
        remaining: 36.8,
        formatted_spent: 'EUR 9.20',
        formatted_cap: 'EUR 46.00',
        formatted_remaining: 'EUR 36.80',
      },
    },
  },
  global_daily: {
    spent_usd: 5.0,
    cap_usd: 100.0,
    remaining_usd: 95.0,
    percent_used: 5.0,
    exceeded: false,
    currencies: {},
  },
  global_monthly: {
    spent_usd: 20.0,
    cap_usd: 1000.0,
    remaining_usd: 980.0,
    percent_used: 2.0,
    exceeded: false,
    currencies: {},
  },
};

const SAMPLE_BUDGET_DOMAIN: BudgetSnapshot = mapBudgetSnapshotDto(SAMPLE_BUDGET);

describe('BudgetMeter and 402/429 Guardrails', () => {
  const theme = getHubTheme('dark');

  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    cleanup();
  });

  it('renders multi-currency budget meter and switches between USD, EGP, and configured currencies', () => {
    const onSelectCurrency = vi.fn();

    const { rerender } = render(
      <BudgetMeter
        theme={theme}
        budget={SAMPLE_BUDGET_DOMAIN}
        selectedCurrency="USD"
        onSelectCurrency={onSelectCurrency}
      />,
    );

    expect(screen.getByTestId('budget-meter')).toHaveTextContent('$1.25 / $5.00');
    expect(screen.getByTestId('budget-meter')).toHaveTextContent('EGP 62.50');

    fireEvent.click(screen.getByRole('button', { name: 'EGP' }));
    expect(onSelectCurrency).toHaveBeenCalledWith('EGP');

    rerender(
      <BudgetMeter
        theme={theme}
        budget={SAMPLE_BUDGET_DOMAIN}
        selectedCurrency="EGP"
        onSelectCurrency={onSelectCurrency}
      />,
    );
    expect(screen.getByTestId('budget-meter')).toHaveTextContent('EGP 62.50 / EGP 250.00');
  });

  it('renders 402 budget exceeded banner with one-click Ollama fallback and 429 retry guidance', () => {
    const onSelectFallback = vi.fn();
    const onDismiss = vi.fn();

    const { rerender } = render(
      <RuntimeGuardrailBanner
        theme={theme}
        guardrail={{
          status: 402,
          code: 'BUDGET_CAP_EXCEEDED',
          message: 'Cloud budget cap exceeded (user_daily).',
          correlationId: 'cor_402_ui',
          breachedScope: 'user_daily',
          budget: SAMPLE_BUDGET_DOMAIN,
          suggestedFallbackModelId: 'ollama/qwen2.5:14b',
        }}
        selectedCurrency="EGP"
        onSwitchToFallback={onSelectFallback}
        onDismiss={onDismiss}
      />,
    );

    const banner402 = screen.getByTestId('runtime-guardrail-banner');
    expect(banner402).toHaveTextContent('Cloud budget cap exceeded');
    expect(banner402).toHaveTextContent('$1.25 / $5.00');
    expect(banner402).toHaveTextContent('EGP 62.50 / EGP 250.00');
    expect(banner402).toHaveTextContent('cor_402_ui');

    fireEvent.click(screen.getByRole('button', { name: /Switch to Ollama/i }));
    expect(onSelectFallback).toHaveBeenCalledWith('ollama/qwen2.5:14b');

    rerender(
      <RuntimeGuardrailBanner
        theme={theme}
        guardrail={{
          status: 429,
          code: 'RATE_LIMITED',
          message: 'Too many requests. Please retry in 12 seconds.',
          correlationId: 'cor_429_ui',
          retryAfterSeconds: 12,
        }}
        selectedCurrency="USD"
        onSwitchToFallback={onSelectFallback}
        onDismiss={onDismiss}
      />,
    );

    const banner429 = screen.getByTestId('runtime-guardrail-banner');
    expect(banner429).toHaveTextContent('12s');
    expect(banner429).toHaveTextContent('cor_429_ui');
  });

  it('surfaces 402 guardrail in HubShell on /api/chat and switches to local Ollama in one click', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = typeof input === 'string' ? input : input instanceof URL ? input.toString() : input.url;
      if (url.endsWith('/api/auth/me')) {
        return new Response(
          JSON.stringify({
            owner_type: 'public',
            owner_id: 'vis_test',
            quota: { turns_used: 1, turns_limit: 15, threads_used: 0, threads_limit: 5, window_hours: 24 },
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        );
      }
      if (url.endsWith('/api/models')) {
        return new Response(
          JSON.stringify({
            cloud: [
              {
                id: 'gemini-2.5-flash',
                name: 'Gemini 2.5 Flash',
                provider: 'Google',
                tier: 'cloud',
                available: true,
                capabilities: { tools: true, vision: true, fast: true },
                context_window: '1M',
              },
            ],
            local: [
              {
                id: 'ollama/qwen2.5:14b',
                name: 'qwen2.5:14b',
                provider: 'Ollama',
                tier: 'local',
                runtime: 'ollama',
                available: true,
                capabilities: { tools: true, vision: false, fast: false },
                context_window: '32K',
              },
            ],
            local_runtime: { status: 'online', engine: 'ollama' },
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        );
      }
      if (url.endsWith('/api/threads')) {
        return new Response(JSON.stringify({ threads: [] }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }
      if (url.endsWith('/api/sheets')) {
        return new Response(
          JSON.stringify({ sheet_name: 'Q4_AI_Hub_Tracker', mode: 'sandbox', rows: [] }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        );
      }
      if (url.endsWith('/api/budget')) {
        return new Response(JSON.stringify(SAMPLE_BUDGET), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        });
      }
      if (url.endsWith('/api/chat')) {
        return new Response(
          JSON.stringify({
            code: 'BUDGET_CAP_EXCEEDED',
            message: 'Cloud budget cap exceeded (user_daily).',
            id_correlation: 'cor_chat_402',
            error_class: 'permanent',
            breached_scope: 'user_daily',
            suggested_fallback_model_id: 'ollama/qwen2.5:14b',
            budget: SAMPLE_BUDGET,
          }),
          { status: 402, headers: { 'Content-Type': 'application/json' } },
        );
      }
      return new Response('{}', { status: 200, headers: { 'Content-Type': 'application/json' } });
    });

    render(<HubShell />);

    await waitFor(() => {
      expect(screen.getByTestId('budget-meter')).toBeInTheDocument();
    });

    const input = screen.getByPlaceholderText(/Message 9-Agent AI Hub/i);
    fireEvent.change(input, { target: { value: 'Test cloud budget block' } });
    fireEvent.click(screen.getByRole('button', { name: /Send message/i }));

    await waitFor(() => {
      expect(screen.getByTestId('runtime-guardrail-banner')).toBeInTheDocument();
    });
    expect(screen.getByTestId('runtime-guardrail-banner')).toHaveTextContent('cor_chat_402');

    fireEvent.click(screen.getByRole('button', { name: /Switch to Ollama/i }));

    await waitFor(() => {
      expect(screen.queryByTestId('runtime-guardrail-banner')).not.toBeInTheDocument();
    });
    expect(
      screen.getByRole('button', { name: /Select Cloud or Local LLM Model Profile/i }),
    ).toHaveTextContent('qwen2.5:14b');
  });
});

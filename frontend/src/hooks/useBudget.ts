import { useCallback, useEffect, useState } from 'react';
import { fetchBudgetSnapshot } from '../api/budget';
import type { BudgetSnapshotDto } from '../types/api';

const CURRENCY_STORAGE_KEY = 'hub_budget_currency';

function readInitialCurrency(): string {
  if (typeof window === 'undefined') {
    return 'USD';
  }
  return window.localStorage.getItem(CURRENCY_STORAGE_KEY) || 'USD';
}

export function useBudget() {
  const [budget, setBudget] = useState<BudgetSnapshotDto | null>(null);
  const [selectedCurrency, setSelectedCurrencyState] = useState<string>(readInitialCurrency);

  const setSelectedCurrency = useCallback((currency: string) => {
    const normalized = currency.trim().toUpperCase() || 'USD';
    setSelectedCurrencyState(normalized);
    if (typeof window !== 'undefined') {
      window.localStorage.setItem(CURRENCY_STORAGE_KEY, normalized);
    }
  }, []);

  const refreshBudget = useCallback(async () => {
    try {
      const snapshot = await fetchBudgetSnapshot();
      setBudget(snapshot);
    } catch {
      // Keep existing snapshot if background refresh fails
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    fetchBudgetSnapshot()
      .then((snapshot) => {
        if (!cancelled) {
          setBudget(snapshot);
        }
      })
      .catch(() => {
        // Budget meter is non-blocking on initial load
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return {
    budget,
    setBudget,
    selectedCurrency,
    setSelectedCurrency,
    refreshBudget,
  };
}

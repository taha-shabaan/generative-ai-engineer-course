import type { HubThemeTokens } from '../../styles/themes';
import type { BudgetSnapshotDto } from '../../types/api';

interface BudgetMeterProps {
  theme: HubThemeTokens;
  budget: BudgetSnapshotDto | null;
  selectedCurrency: string;
  onSelectCurrency: (currency: string) => void;
}

export function BudgetMeter({
  theme,
  budget,
  selectedCurrency,
  onSelectCurrency,
}: BudgetMeterProps) {
  if (!budget || !budget.user_daily || !Array.isArray(budget.enabled_currencies)) {
    return null;
  }

  const currencies = budget.enabled_currencies.length > 0 ? budget.enabled_currencies : ['USD', 'EGP'];
  const activeCode = currencies.includes(selectedCurrency) ? selectedCurrency : 'USD';
  const daily = budget.user_daily;
  const activeDisplay = daily.currencies[activeCode];
  const egpDisplay = daily.currencies.EGP;

  const percent = Math.min(100, Math.max(0, daily.percent_used));
  const barColor = daily.exceeded
    ? 'bg-rose-500'
    : percent >= 80
      ? 'bg-amber-500'
      : 'bg-emerald-500';

  const primaryLabel = activeDisplay
    ? `${activeDisplay.formatted_spent} / ${activeDisplay.formatted_cap}`
    : `$${daily.spent_usd.toFixed(2)} / $${daily.cap_usd.toFixed(2)}`;

  const secondaryCode = activeCode === 'USD' ? (egpDisplay ? 'EGP' : null) : 'USD';
  const secondaryDisplay = secondaryCode ? daily.currencies[secondaryCode] : undefined;

  return (
    <div
      data-testid="budget-meter"
      className={`mb-2 rounded-xl px-2.5 py-2 text-[11px] ${theme.cardSurface}`}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="font-semibold">Cloud Budget (Daily)</span>
        <div className="flex items-center gap-1" role="group" aria-label="Budget display currency">
          {currencies.map((code) => (
            <button
              key={code}
              type="button"
              onClick={() => onSelectCurrency(code)}
              className={`rounded-md px-1.5 py-0.5 text-[10px] font-medium transition ${
                activeCode === code ? theme.pillActive : theme.pillIdle
              }`}
            >
              {code}
            </button>
          ))}
        </div>
      </div>

      <div className="mt-1 flex items-baseline justify-between gap-2">
        <span className="font-mono font-semibold">{primaryLabel}</span>
        {secondaryDisplay && (
          <span className={`font-mono text-[10px] ${theme.mutedText}`}>
            ≈ {secondaryDisplay.formatted_spent}
          </span>
        )}
      </div>

      <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-slate-500/20">
        <div className={`h-full transition-all ${barColor}`} style={{ width: `${percent}%` }} />
      </div>

      <div className={`mt-1 flex items-center justify-between text-[10px] ${theme.mutedText}`}>
        <span>
          Monthly:{' '}
          {budget.user_monthly.currencies[activeCode]?.formatted_spent ??
            `$${budget.user_monthly.spent_usd.toFixed(2)}`}
        </span>
        <span>Ollama: $0.00</span>
      </div>
    </div>
  );
}

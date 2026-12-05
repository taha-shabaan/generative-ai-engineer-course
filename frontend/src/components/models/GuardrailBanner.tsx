import { AlertTriangle, X } from 'lucide-react';
import type { HubThemeTokens } from '../../styles/themes';
import type { BudgetSnapshotDto } from '../../types/api';
import type { LocalRuntimeStatus, ModelProfile } from '../../types/domain';

export interface RuntimeGuardrailIssue {
  status: 402 | 429;
  code: string;
  message: string;
  correlationId?: string;
  retryAfterSeconds?: number;
  breachedScope?: string;
  budget?: BudgetSnapshotDto;
  suggestedFallbackModelId?: string;
}

export interface CompatibilityIssue {
  code: 'CAPABILITY_MISMATCH' | 'LOCAL_RUNTIME_OFFLINE' | 'MODEL_UNAVAILABLE';
  message: string;
  fallbackModel: ModelProfile | null;
}

function findCompatibleFallbackModel(
  models: ModelProfile[],
  localRuntimeStatus: LocalRuntimeStatus,
  requiresTools: boolean,
  requiresVision: boolean,
): ModelProfile | null {
  return (
    models.find((model) => {
      if (!model.available) return false;
      if (model.tier === 'local' && localRuntimeStatus === 'offline') return false;
      if (requiresTools && !model.capabilities.tools) return false;
      if (requiresVision && !model.capabilities.vision) return false;
      return true;
    }) ?? null
  );
}

export function getCompatibilityIssue(params: {
  activeModel: ModelProfile | null;
  allModels: ModelProfile[];
  localRuntimeStatus: LocalRuntimeStatus;
  agentName: string;
  requiresTools: boolean;
  requiresVision: boolean;
}): CompatibilityIssue | null {
  const { activeModel, allModels, localRuntimeStatus, agentName, requiresTools, requiresVision } =
    params;

  if (!activeModel) {
    return null;
  }

  const fallbackModel = findCompatibleFallbackModel(
    allModels,
    localRuntimeStatus,
    requiresTools,
    requiresVision,
  );

  if (activeModel.tier === 'local' && localRuntimeStatus === 'offline') {
    return {
      code: 'LOCAL_RUNTIME_OFFLINE',
      message: `${activeModel.name} is offline because the local LLM runtime is unreachable.`,
      fallbackModel,
    };
  }

  if (!activeModel.available) {
    return {
      code: 'MODEL_UNAVAILABLE',
      message: `${activeModel.name} is unavailable because its server API key is not configured.`,
      fallbackModel,
    };
  }

  const missing: string[] = [];
  if (requiresTools && !activeModel.capabilities.tools) {
    missing.push('Tools');
  }
  if (requiresVision && !activeModel.capabilities.vision) {
    missing.push('Vision');
  }

  if (missing.length > 0) {
    return {
      code: 'CAPABILITY_MISMATCH',
      message: `${activeModel.name} lacks required ${missing.join(' & ')} capability for ${agentName}.`,
      fallbackModel,
    };
  }

  return null;
}

interface GuardrailBannerProps {
  theme: HubThemeTokens;
  issue: CompatibilityIssue | null;
  onSelectModel: (modelId: string) => void;
}

export function GuardrailBanner({ theme, issue, onSelectModel }: GuardrailBannerProps) {
  if (!issue) {
    return null;
  }

  return (
    <div
      role="alert"
      data-testid="guardrail-banner"
      className={`mx-auto mb-3 flex max-w-3xl flex-wrap items-center justify-between gap-2 rounded-2xl border px-3.5 py-2.5 text-xs ${theme.gatingBanner}`}
    >
      <div className="flex items-center gap-2">
        <AlertTriangle className="h-4 w-4 shrink-0 text-amber-500" />
        <span>{issue.message}</span>
      </div>
      {issue.fallbackModel && (
        <button
          type="button"
          onClick={() => onSelectModel(issue.fallbackModel!.id)}
          className={`rounded-xl px-2.5 py-1 text-xs font-medium transition ${theme.pillActive}`}
        >
          Switch to {issue.fallbackModel.name}
        </button>
      )}
    </div>
  );
}

interface RuntimeGuardrailBannerProps {
  theme: HubThemeTokens;
  guardrail: RuntimeGuardrailIssue | null;
  selectedCurrency: string;
  onSwitchToFallback: (modelId: string) => void;
  onDismiss: () => void;
}

export function RuntimeGuardrailBanner({
  theme,
  guardrail,
  selectedCurrency,
  onSwitchToFallback,
  onDismiss,
}: RuntimeGuardrailBannerProps) {
  if (!guardrail) {
    return null;
  }

  const scopeKey =
    guardrail.breachedScope === 'user_monthly' ||
    guardrail.breachedScope === 'global_daily' ||
    guardrail.breachedScope === 'global_monthly'
      ? guardrail.breachedScope
      : 'user_daily';
  const scopeBreakdown = guardrail.budget?.[scopeKey];
  const usdBreakdown = scopeBreakdown?.currencies?.USD;
  const activeBreakdown =
    selectedCurrency !== 'USD' ? scopeBreakdown?.currencies?.[selectedCurrency] : scopeBreakdown?.currencies?.EGP;

  return (
    <div
      role="alert"
      data-testid="runtime-guardrail-banner"
      className={`mx-auto mb-3 flex max-w-3xl flex-wrap items-center justify-between gap-2 rounded-2xl border px-3.5 py-2.5 text-xs ${theme.gatingBanner}`}
    >
      <div className="min-w-0 flex-1 space-y-1">
        <div className="flex items-center gap-2 font-medium">
          <AlertTriangle className="h-4 w-4 shrink-0 text-amber-500" />
          <span>{guardrail.message}</span>
        </div>
        <div className={`flex flex-wrap items-center gap-2 text-[11px] ${theme.mutedText}`}>
          {guardrail.status === 402 && usdBreakdown && (
            <span>
              USD: {usdBreakdown.formatted_spent} / {usdBreakdown.formatted_cap}
            </span>
          )}
          {guardrail.status === 402 && activeBreakdown && (
            <span>
              · {activeBreakdown.formatted_spent} / {activeBreakdown.formatted_cap}
            </span>
          )}
          {guardrail.status === 429 && guardrail.retryAfterSeconds != null && (
            <span>Retry in {guardrail.retryAfterSeconds}s</span>
          )}
          {guardrail.correlationId && (
            <span className="font-mono text-[10px]">id: {guardrail.correlationId}</span>
          )}
        </div>
      </div>

      <div className="flex items-center gap-1.5">
        {guardrail.status === 402 && guardrail.suggestedFallbackModelId && (
          <button
            type="button"
            onClick={() => onSwitchToFallback(guardrail.suggestedFallbackModelId!)}
            className={`rounded-xl px-2.5 py-1 text-xs font-medium transition ${theme.pillActive}`}
          >
            Switch to Ollama ($0.00)
          </button>
        )}
        <button
          type="button"
          aria-label="Dismiss guardrail"
          onClick={onDismiss}
          className="rounded-lg p-1 hover:bg-white/10"
        >
          <X className="h-3.5 w-3.5" />
        </button>
      </div>
    </div>
  );
}

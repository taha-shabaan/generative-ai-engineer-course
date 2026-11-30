import { AlertTriangle } from 'lucide-react';
import type { HubThemeTokens } from '../../styles/themes';
import type { LocalRuntimeStatus, ModelProfile } from '../../types/domain';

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

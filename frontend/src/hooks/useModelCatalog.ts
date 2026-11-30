import { useEffect, useState } from 'react';
import { fetchModels, refreshLocalModels } from '../api/models';
import type { ModelsCatalog } from '../types/api';
import type { LocalRuntimeStatus, ModelProfile } from '../types/domain';

export interface ModelsApiAdapter {
  fetchModels: typeof fetchModels;
  refreshLocalModels: typeof refreshLocalModels;
}

export interface UseModelCatalogOptions {
  modelsApi?: ModelsApiAdapter;
}

export interface ModelCatalogState {
  modelsCatalog: ModelsCatalog;
  allModels: ModelProfile[];
  selectedModelId: string;
  setSelectedModelId: React.Dispatch<React.SetStateAction<string>>;
  activeModel: ModelProfile | null;
  localRuntimeStatus: LocalRuntimeStatus;
  isProbingLocal: boolean;
  handleProbeLocalRuntime: () => Promise<void>;
}

const DEFAULT_MODELS_API: ModelsApiAdapter = {
  fetchModels,
  refreshLocalModels,
};

/**
 * Manages the Cloud and Local Model Profile catalog, selected Model Profile,
 * and on-demand local LLM Provider probing.
 */
export function useModelCatalog(options: UseModelCatalogOptions = {}): ModelCatalogState {
  const { modelsApi = DEFAULT_MODELS_API } = options;

  const [modelsCatalog, setModelsCatalog] = useState<ModelsCatalog>({
    cloud: [],
    local: [],
    localRuntime: { status: 'offline' },
  });
  const [selectedModelId, setSelectedModelId] = useState<string>('');
  const [isProbingLocal, setIsProbingLocal] = useState(false);

  useEffect(() => {
    let cancelled = false;

    modelsApi
      .fetchModels()
      .then((catalog) => {
        if (!cancelled) {
          setModelsCatalog(catalog);
          setSelectedModelId((prev) => {
            if (prev) return prev;
            const firstAvailableCloud = catalog.cloud.find((m) => m.available);
            return firstAvailableCloud?.id || catalog.cloud[0]?.id || catalog.local[0]?.id || '';
          });
        }
      })
      .catch(() => {
        // Keep empty catalog if /api/models is temporarily unreachable
      });

    return () => {
      cancelled = true;
    };
  }, [modelsApi]);

  const handleProbeLocalRuntime = async () => {
    setIsProbingLocal(true);
    try {
      const catalog = await modelsApi.refreshLocalModels();
      setModelsCatalog(catalog);
    } finally {
      setIsProbingLocal(false);
    }
  };

  const allModels: ModelProfile[] = [...modelsCatalog.cloud, ...modelsCatalog.local];
  const activeModel = allModels.find((m) => m.id === selectedModelId) ?? null;
  const localRuntimeStatus: LocalRuntimeStatus = isProbingLocal
    ? 'probing'
    : modelsCatalog.localRuntime.status;

  return {
    modelsCatalog,
    allModels,
    selectedModelId,
    setSelectedModelId,
    activeModel,
    localRuntimeStatus,
    isProbingLocal,
    handleProbeLocalRuntime,
  };
}

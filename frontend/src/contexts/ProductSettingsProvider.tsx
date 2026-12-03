import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import { api } from '../lib/api';
import type { DeepPartial, ProductUserSettings, ProductWorkspaceSettings } from '../lib/api';
import { ProductSettingsContext } from '../hooks/useProductSettings';

type ResourceState<T> = {
  scope: string | null;
  data: T | null;
  loading: boolean;
  error: string | null;
  savedAt: number | null;
};

function errorMessage(error: unknown) {
  return error instanceof Error ? error.message : 'Settings request failed. Please try again.';
}

function useSettingsResource<T>(scope: string | null, fetchSettings: (signal?: AbortSignal) => Promise<T>) {
  const [state, setState] = useState<ResourceState<T>>({
    scope, data: null, loading: Boolean(scope), error: null, savedAt: null,
  });
  const [pendingWrites, setPendingWrites] = useState(0);
  const request = useRef(0);
  const writeQueue = useRef<Promise<unknown>>(Promise.resolve());

  const load = useCallback(async (signal?: AbortSignal) => {
    if (!scope) return;
    const id = ++request.current;
    setState((prev) => ({
      scope, data: prev.scope === scope ? prev.data : null,
      loading: true, error: null, savedAt: prev.scope === scope ? prev.savedAt : null,
    }));
    try {
      await writeQueue.current.catch(() => undefined);
      if (signal?.aborted || request.current !== id) return;
      // Even explicit reloads must bypass the shared GET response cache.
      const data = await fetchSettings(signal ?? new AbortController().signal);
      if (!signal?.aborted && request.current === id) {
        setState((prev) => ({ ...prev, data, loading: false }));
      }
    } catch (error) {
      if (!signal?.aborted && request.current === id) {
        setState((prev) => ({ ...prev, error: errorMessage(error), loading: false }));
      }
    }
  }, [fetchSettings, scope]);

  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    return () => controller.abort();
  }, [load]);

  const write = useCallback(async (operation: () => Promise<T>) => {
    if (!scope) throw new Error('No settings scope selected');
    const id = ++request.current;
    setPendingWrites((pending) => pending + 1);
    setState((prev) => prev.scope === scope ? { ...prev, error: null } : prev);
    const token = api.getToken();
    const job = writeQueue.current.catch(() => undefined).then(() => {
      if (api.getToken() !== token) throw new Error('Your session changed. Try saving again.');
      return operation();
    });
    writeQueue.current = job;
    try {
      const data = await job;
      setState((prev) => prev.scope === scope
        ? { scope, data, loading: false, error: null, savedAt: Date.now() }
        : prev);
      return data;
    } catch (error) {
      setState((prev) => prev.scope === scope && request.current === id
        ? { ...prev, loading: false, error: errorMessage(error) }
        : prev);
      throw error;
    } finally {
      setPendingWrites((pending) => pending - 1);
    }
  }, [scope]);

  const current = state.scope === scope && scope ? state : null;
  return {
    data: current?.data ?? null,
    loading: current?.loading ?? Boolean(scope),
    error: current?.error ?? null,
    savedAt: current?.savedAt ?? null,
    saving: pendingWrites > 0,
    load,
    write,
  };
}

const fetchUserSettings = (signal?: AbortSignal) => api.getMySettings(signal);

export function ProductSettingsProvider({
  userId, workspaceId, children,
}: {
  userId: string;
  workspaceId: string | null;
  children: ReactNode;
}) {
  const fetchWorkspaceSettings = useCallback(
    (signal?: AbortSignal) => api.getWorkspaceSettings(workspaceId!, signal),
    [workspaceId],
  );
  const { write: writeUser, load: loadUser, ...user } = useSettingsResource(userId, fetchUserSettings);
  const { write: writeWorkspace, load: loadWorkspace, ...workspace } = useSettingsResource(workspaceId, fetchWorkspaceSettings);

  const actions = useMemo(() => ({
    reload: async () => { await Promise.all([loadUser(), loadWorkspace()]); },
    updateUserSettings: (patch: DeepPartial<ProductUserSettings>) => writeUser(() => api.updateMySettings(patch)),
    updateWorkspaceSettings: (patch: DeepPartial<ProductWorkspaceSettings>) =>
      writeWorkspace(() => api.updateWorkspaceSettings(workspaceId!, patch)),
    resetUserSettings: () => writeUser(() => api.resetMySettings()),
    resetWorkspaceSettings: () => writeWorkspace(() => api.resetWorkspaceSettings(workspaceId!)),
  }), [loadUser, loadWorkspace, writeUser, writeWorkspace, workspaceId]);

  return (
    <ProductSettingsContext.Provider value={{
      ...actions,
      user: user.data,
      workspace: workspace.data,
      error: user.error ?? workspace.error,
      loading: user.loading || workspace.loading,
      saving: user.saving || workspace.saving,
      savedAt: Math.max(user.savedAt ?? 0, workspace.savedAt ?? 0) || null,
    }}>
      {children}
    </ProductSettingsContext.Provider>
  );
}

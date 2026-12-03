import { createContext, useContext } from 'react';
import type {
  DeepPartial,
  ProductUserSettings,
  ProductWorkspaceSettings,
  UserSettingsResponse,
  WorkspaceSettingsResponse,
} from '../lib/api';

export type ProductSettingsContextValue = {
  user: UserSettingsResponse | null;
  workspace: WorkspaceSettingsResponse | null;
  loading: boolean;
  saving: boolean;
  error: string | null;
  savedAt: number | null;
  reload: () => Promise<void>;
  updateUserSettings: (patch: DeepPartial<ProductUserSettings>) => Promise<UserSettingsResponse>;
  updateWorkspaceSettings: (patch: DeepPartial<ProductWorkspaceSettings>) => Promise<WorkspaceSettingsResponse>;
  resetUserSettings: () => Promise<UserSettingsResponse>;
  resetWorkspaceSettings: () => Promise<WorkspaceSettingsResponse>;
};

export const ProductSettingsContext = createContext<ProductSettingsContextValue | null>(null);

export function useProductSettings() {
  const settings = useContext(ProductSettingsContext);
  if (!settings) throw new Error('Product settings require a ProductSettingsProvider');
  return settings;
}

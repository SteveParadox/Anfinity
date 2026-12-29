/**
 * Production-ready API Client for Anfinity
 * Includes retry logic, timeout handling, error management, and request logging
 */

import {
  transformApprovalWorkflowItemFromAPI,
  transformApprovalWorkflowSummaryFromAPI,
  transformApprovalWorkflowTransitionFromAPI,
  transformNoteCommentFromAPI,
  transformNoteContributionFromAPI,
  transformNoteFromAPI,
  transformOnboardingCurriculumFromAPI,
  transformPaginatedNotes,
  transformPaginatedDocuments,
  transformThinkingSessionAccessFromAPI,
  transformThinkingSessionFromAPI,
  transformThinkingSessionSummaryFromAPI,
  transformUserNotificationFromAPI,
} from './transformers';
import type {
  ApprovalWorkflowItem,
  ApprovalWorkflowPriority,
  ApprovalWorkflowStatus,
  ApprovalWorkflowSummary,
  ApprovalWorkflowTransition,
  KnowledgeGraph,
  KnowledgeGraphFilters,
  Note as AppNote,
  NoteAccess,
  NoteComment,
  NoteContribution,
  NoteConnectionSuggestion,
  OnboardingCurriculum,
  NoteInvite,
  NoteVersion,
  ThinkingSession,
  ThinkingSessionAccess,
  ThinkingSessionPhase,
  ThinkingSessionSummary,
  UserNotification,
  Workflow,
  WorkflowAction,
  WorkflowCondition,
  WorkflowTriggerType,
  WorkspacePermissions,
  WorkspacePermissionSection,
} from '@/types';

export function normalizeApiBaseUrl(value: string): string {
  const normalized = value.trim().replace(/\/+$/, '');
  return normalized || 'http://localhost:8080';
}

const API_BASE_URL = normalizeApiBaseUrl(import.meta.env.VITE_API_URL || 'http://localhost:8080');
const API_TIMEOUT = parseInt(import.meta.env.VITE_API_TIMEOUT || '30000'); // 30 seconds
const MAX_RETRIES = parseInt(import.meta.env.VITE_API_MAX_RETRIES || '3');
const RETRY_DELAY = parseInt(import.meta.env.VITE_API_RETRY_DELAY || '1000'); // ms
const DEFAULT_GET_CACHE_TTL = parseInt(import.meta.env.VITE_API_GET_CACHE_TTL || '5000');

function transformNoteInviteFromAPI(invite: any): NoteInvite {
  return {
    id: invite.id,
    noteId: invite.note_id || invite.noteId,
    inviterUserId: invite.inviter_user_id || invite.inviterUserId || undefined,
    inviteeEmail: invite.invitee_email || invite.inviteeEmail || undefined,
    inviteeUserId: invite.invitee_user_id || invite.inviteeUserId || undefined,
    role: invite.role || 'viewer',
    status: invite.status || 'pending',
    expiresAt: invite.expires_at ? new Date(invite.expires_at) : new Date(),
    acceptedAt: invite.accepted_at ? new Date(invite.accepted_at) : undefined,
    revokedAt: invite.revoked_at ? new Date(invite.revoked_at) : undefined,
    message: invite.message || undefined,
    createdAt: invite.created_at ? new Date(invite.created_at) : new Date(),
    updatedAt: invite.updated_at ? new Date(invite.updated_at) : new Date(),
  };
}

function transformAutomationFromAPI(item: any): Workflow {
  return {
    id: item.id,
    workspaceId: item.workspace_id || item.workspaceId,
    name: item.name,
    triggerType: item.trigger_type || item.triggerType,
    conditions: item.conditions || [],
    actions: item.actions || [],
    isActive: Boolean(item.enabled ?? item.isActive),
    createdAt: item.created_at ? new Date(item.created_at) : new Date(),
    updatedAt: item.updated_at ? new Date(item.updated_at) : undefined,
  };
}

// Error Types
export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public details?: Record<string, any>
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

export class ValidationError extends ApiError {
  constructor(message: string, details?: Record<string, any>) {
    super(422, 'VALIDATION_ERROR', message, details);
    this.name = 'ValidationError';
  }
}

export class AuthenticationError extends ApiError {
  constructor(message: string = 'Authentication required') {
    super(401, 'AUTHENTICATION_ERROR', message);
    this.name = 'AuthenticationError';
  }
}

export class AuthorizationError extends ApiError {
  constructor(message: string = 'Insufficient permissions') {
    super(403, 'AUTHORIZATION_ERROR', message);
    this.name = 'AuthorizationError';
  }
}

export class EntitlementError extends ApiError {
  constructor(message: string = 'Upgrade required', details?: Record<string, any>) {
    super(402, 'ENTITLEMENT_REQUIRED', message, details);
    this.name = 'EntitlementError';
  }
}

export class NotFoundError extends ApiError {
  constructor(message: string = 'Resource not found') {
    super(404, 'NOT_FOUND', message);
    this.name = 'NotFoundError';
  }
}

export class ServerError extends ApiError {
  constructor(message: string = 'Internal server error') {
    super(500, 'INTERNAL_ERROR', message);
    this.name = 'ServerError';
  }
}

export class RateLimitError extends ApiError {
  constructor(message: string = 'Rate limit exceeded') {
    super(429, 'RATE_LIMIT_EXCEEDED', message);
    this.name = 'RateLimitError';
  }
}

// Types
export interface Document {
  id: string;
  workspace_id: string;
  title: string;
  source_type: string;
  source_metadata: Record<string, any>;
  storage_url?: string;
  status: 'pending' | 'processing' | 'indexed' | 'failed';
  token_count: number;
  chunk_count: number;
  processed_at?: string;
  created_at: string;
  updated_at?: string;
}

export interface Note {
  id: string;
  workspace_id?: string;
  user_id: string;
  title: string;
  content: string;
  summary?: string;
  note_type: string;
  tags: string[];
  connections: string[];
  ai_generated: boolean;
  confidence_score?: number;
  source_url?: string;
  word_count?: number;
  created_at: string;
  updated_at: string;
}

export interface Workspace {
  id: string;
  name: string;
  description?: string;
  role?: 'owner' | 'admin' | 'member' | 'viewer';
  owner_id: string;
  settings: Record<string, any>;
  created_at: string;
  updated_at?: string;
  member_count?: number;
  members?: Array<Record<string, any>>;
}

export interface ProductUserSettings {
  ai_search: {
    smart_highlights: boolean;
    show_source_cards: boolean;
    show_similarity_scores: boolean;
    default_top_k: number;
  };
  notifications: {
    in_app_comments: boolean;
    in_app_mentions: boolean;
    in_app_replies: boolean;
    in_app_approvals: boolean;
    digest_frequency: 'off' | 'daily' | 'weekly';
  };
  collaboration: {
    presence_visible: boolean;
    show_collaborator_cursors: boolean;
    allow_note_invites: boolean;
  };
  appearance: {
    theme: 'dark' | 'light' | 'system';
    density: 'compact' | 'comfortable';
  };
  onboarding: {
    assistant_tips: boolean;
  };
}

export interface ProductWorkspaceSettings {
  ai_search: {
    ask_past_self_enabled: boolean;
    min_note_similarity: number;
    source_cards_default: boolean;
  };
  notes: {
    default_visibility: 'private' | 'workspace';
    auto_tagging_enabled: boolean;
    summary_generation_enabled: boolean;
    connection_suggestions_enabled: boolean;
    decay_classification_enabled: boolean;
  };
  collaboration: {
    comment_threads_enabled: boolean;
    mentions_enabled: boolean;
    invite_policy: 'owners_admins' | 'members';
  };
  integrations: {
    auto_sync_enabled: boolean;
    sync_frequency: 'manual' | 'hourly' | 'daily';
  };
  automations: {
    enabled: boolean;
    notify_on_failure: boolean;
  };
  approvals: {
    enabled: boolean;
    default_priority: 'low' | 'normal' | 'high' | 'critical';
    default_due_days: number;
  };
}

export interface UserSettingsResponse {
  user_id: string;
  settings: ProductUserSettings;
  defaults: ProductUserSettings;
}

export interface WorkspaceStatsResponse {
  documents: {
    total: number;
    indexed: number;
    processing: number;
    pending?: number;
    failed?: number;
  };
  notes: {
    total: number;
    embedded: number;
    without_embeddings: number;
  };
  chunks: {
    total: number;
    embedded: number;
    pending: number;
    failed: number;
  };
  vectors: number;
}

export interface WorkspaceSettingsResponse {
  workspace_id: string;
  settings: ProductWorkspaceSettings;
  defaults: ProductWorkspaceSettings;
  can_update: boolean;
}

export interface BillingPlanLimit {
  limit: number | null;
  overage_rate_cents: number | null;
  label: string;
  unit_label: string;
}

export interface BillingPlanDefinition {
  key: 'free' | 'pro' | 'team' | 'enterprise';
  name: string;
  description: string;
  monthly_price_cents: number;
  annual_price_cents: number | null;
  annual_per_month_cents: number | null;
  annual_savings_cents: number | null;
  features: string[];
  entitlement_keys: string[];
  limits: Record<string, BillingPlanLimit>;
  highlighted: boolean;
  cta_label: string;
  stripe_price_ids: {
    monthly: string | null;
    annual: string | null;
  };
  supports_team_features?: boolean;
  supports_admin_features?: boolean;
  public?: boolean;
  overage_rules?: Record<string, string>;
}

export interface BillingSubscription {
  plan_key: 'free' | 'pro' | 'team' | 'enterprise';
  billing_interval: 'monthly' | 'annual';
  status: 'active' | 'trialing' | 'past_due' | 'canceled' | 'unpaid' | 'incomplete';
  period_start?: string | null;
  period_end?: string | null;
  cancel_at_period_end?: boolean;
  currency?: string;
}

export interface BillingUsageMetric {
  metric_key: string;
  label: string;
  description: string;
  unit_label: string;
  current_usage: number;
  limit: number | null;
  percentage_used: number | null;
  period_start: string;
  period_end: string;
  projected_usage: number;
  projected_overage_units: number;
  projected_overage_cents: number;
  overage_rate_cents: number | null;
}

export interface BillingUsageResponse {
  workspace_id: string;
  plan: BillingPlanDefinition;
  subscription: BillingSubscription;
  usage_metrics: BillingUsageMetric[];
  projected_monthly_cost: {
    base_monthly_cents: number;
    projected_overage_cents: number;
    projected_total_monthly_cents: number;
  };
}

export type DeepPartial<T> = {
  [K in keyof T]?: T[K] extends object ? DeepPartial<T[K]> : T[K];
};

export interface SearchResult {
  chunk_id: string;
  document_id: string;
  document_title: string;
  content: string;
  highlight: string;
  highlights?: SmartHighlight[];
  matched_chunks?: MatchedSearchChunk[];
  confidence?: 'low' | 'medium' | 'high' | string;
  confidence_score?: number;
  match_summary?: Record<string, any>;
  tags: string[];
  source_kind: string;
  source_type: string;
  chunk_index: number;
  token_count: number;
  context_before?: string | null;
  context_after?: string | null;
  metadata?: Record<string, any>;
  created_at: string;
  interaction_count: number;
  similarity_score: number;
  recency_score: number;
  usage_score: number;
  final_score: number;
}

export interface SmartHighlight {
  text: string;
  start_offset: number;
  end_offset: number;
  score: number;
  matched_terms: string[];
  heading?: string | null;
  confidence: 'low' | 'medium' | 'high' | string;
}

export interface MatchedSearchChunk {
  chunk_id: string;
  note_id: string;
  chunk_index: number;
  text: string;
  start_offset: number;
  end_offset: number;
  heading?: string | null;
  score: number;
  semantic_score: number;
  lexical_score: number;
  evidence_score: number;
  domain_alignment: number;
  off_topic: boolean;
  confidence: 'low' | 'medium' | 'high' | string;
  highlights: SmartHighlight[];
  metadata?: Record<string, any>;
}

export interface SearchResponse {
  query: string;
  results: SearchResult[];
  total: number;
  took_ms: number;
  cached?: boolean;
  degraded?: boolean;
  search_log_id?: string | null;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: {
    id: string;
    email: string;
    full_name?: string;
  };
  workspaces?: Array<{
    id: string;
    name: string;
    description?: string;
    role: 'owner' | 'admin' | 'member' | 'viewer';
    member_count?: number;
  }>;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

// Request/Response Logging
class RequestLogger {
  private logs: Array<{
    timestamp: number;
    method: string;
    endpoint: string;
    status?: number;
    duration: number;
    error?: string;
  }> = [];

  private maxLogs = 100;

  log(
    method: string,
    endpoint: string,
    status: number | undefined,
    duration: number,
    error?: string
  ) {
    this.logs.push({
      timestamp: Date.now(),
      method,
      endpoint,
      status,
      duration,
      error,
    });

    // Keep only recent logs
    if (this.logs.length > this.maxLogs) {
      this.logs = this.logs.slice(-this.maxLogs);
    }

    // Log to console in development
    if (import.meta.env.DEV) {
      const statusColor = status && status >= 400 ? 'color: red' : 'color: green';
      console.log(
        `%c${method} ${endpoint} ${status || '?'}`,
        statusColor,
        `${duration}ms`,
        error ? error : ''
      );
    }
  }

  getLogs() {
    return this.logs;
  }

  clear() {
    this.logs = [];
  }
}

// Main API Client
class ApiClient {
  private baseUrl: string;
  private token: string | null;
  private logger: RequestLogger;
  private abortControllers: Map<string, AbortController> = new Map();
  private authRevision = 0;
  private inFlightGets: Map<string, Promise<unknown>> = new Map();
  private responseCache: Map<string, { value: unknown; expiresAt: number }> = new Map();

  constructor(baseUrl: string = API_BASE_URL) {
    this.baseUrl = normalizeApiBaseUrl(baseUrl);
    this.token = localStorage.getItem('token');
    this.logger = new RequestLogger();
  }

  async createRealtimeTicket(room: string): Promise<{ ticket: string }> {
    return this.request("/realtime/ticket", { method: "POST", body: JSON.stringify({ room }), timeout: 5000, retries: false });
  }

  /**
   * Set authentication token
   */
  setToken(token: string): void {
    this.token = token;
    localStorage.setItem('token', token);
    this.clearRequestCache();
  }

  /**
   * Clear authentication token
   */
  clearToken(): void {
    this.token = null;
    localStorage.removeItem('token');
    this.clearRequestCache();
  }

  /**
   * Get current token
   */
  getToken(): string | null {
    return this.token;
  }

  /**
   * Stream a protected API endpoint while reusing the same base URL and auth
   * headers as normal JSON requests. The caller owns response body parsing.
   */
  async stream(endpoint: string, options: RequestInit = {}): Promise<Response> {
    const headers: Record<string, string> = {};

    if (!(options.body instanceof FormData)) {
      headers['Content-Type'] = 'application/json';
    }

    Object.assign(headers, options.headers as Record<string, string>);

    if (this.token) {
      headers.Authorization = `Bearer ${this.token}`;
    }

    return fetch(`${this.baseUrl}${endpoint}`, {
      ...options,
      headers,
    });
  }

  async errorFromResponse(response: Response): Promise<ApiError> {
    const contentType = response.headers.get('content-type');
    const body = contentType?.includes('application/json')
      ? await response.json().catch(() => ({}))
      : await response.text().catch(() => '');

    return this.buildApiError(response.status, body);
  }

  /**
   * Check if user is authenticated
   */
  isAuthenticated(): boolean {
    return this.token !== null;
  }

  /**
   * Get request logs
   */
  getLogs() {
    return this.logger.getLogs();
  }

  private clearRequestCache(): void {
    this.authRevision++;
    this.inFlightGets.clear();
    this.responseCache.clear();
  }

  private mergeAbortSignals(
    timeoutController: AbortController,
    externalSignal?: AbortSignal | null
  ): { signal: AbortSignal; cleanup: () => void } {
    if (!externalSignal) {
      return {
        signal: timeoutController.signal,
        cleanup: () => {},
      };
    }

    if (externalSignal.aborted) {
      timeoutController.abort();
      return {
        signal: timeoutController.signal,
        cleanup: () => {},
      };
    }

    const mergedController = new AbortController();
    const cleanup = () => {
      externalSignal.removeEventListener('abort', onExternalAbort);
      timeoutController.signal.removeEventListener('abort', onTimeoutAbort);
    };
    const forwardAbort = () => {
      if (!mergedController.signal.aborted) {
        mergedController.abort();
      }
      timeoutController.abort();
      cleanup();
    };
    const onExternalAbort = () => forwardAbort();
    const onTimeoutAbort = () => forwardAbort();

    externalSignal.addEventListener('abort', onExternalAbort, { once: true });
    timeoutController.signal.addEventListener('abort', onTimeoutAbort, { once: true });

    return {
      signal: mergedController.signal,
      cleanup,
    };
  }

  /**
   * Retry logic with exponential backoff
   */
  private async retryRequest<T>(
    fetcher: () => Promise<T>,
    endpoint: string,
    maxRetries: number = MAX_RETRIES
  ): Promise<T> {
    let lastError: any;

    for (let attempt = 1; attempt <= maxRetries; attempt++) {
      try {
        return await fetcher();
      } catch (error) {
        lastError = error;

        // Don't retry on client errors (4xx) except 408, 429, and 503
        if (error instanceof ApiError) {
          if (
            error.status < 500 &&
            error.status !== 408
          ) {
            throw error;
          }
        }

        if (error instanceof Error && error.name === 'AbortError') {
          throw error;
        }

        // Don't retry on last attempt
        if (attempt === maxRetries) break;

        // Exponential backoff
        const delay = RETRY_DELAY * Math.pow(2, attempt - 1);
        await new Promise((resolve) => setTimeout(resolve, delay));
      }
    }

    throw lastError;
  }

  /**
   * Core request method with timeout and error handling
   */
  private async request<T>(
    endpoint: string,
    options: RequestInit & { timeout?: number; retries?: boolean; cacheTtl?: number } = {}
  ): Promise<T> {
    const startTime = performance.now();
    const {
      timeout = API_TIMEOUT,
      retries = true,
      cacheTtl,
      signal: externalSignal,
      ...fetchOptions
    } = options;

    const method = fetchOptions.method || 'GET';
    const requestKey = `${method} ${endpoint}`;
    const canShareGet = method === 'GET' && !externalSignal && !fetchOptions.body;
    const resolvedCacheTtl = cacheTtl ?? (canShareGet ? DEFAULT_GET_CACHE_TTL : 0);

    if (canShareGet) {
      const cached = this.responseCache.get(requestKey);
      if (cached && cached.expiresAt > Date.now()) {
        return cached.value as T;
      }

      const inFlight = this.inFlightGets.get(requestKey);
      if (inFlight) {
        return inFlight as Promise<T>;
      }
    }

    const abortController = new AbortController();
    const timeoutId = setTimeout(() => abortController.abort(), timeout);
    const { signal: requestSignal, cleanup: cleanupRequestSignal } = this.mergeAbortSignals(abortController, externalSignal);

    const revision = this.authRevision;
    const ensureCurrent = () => {
      if (revision !== this.authRevision || requestSignal.aborted) {
        throw Object.assign(new Error('Request cancelled'), { name: 'AbortError' });
      }
    };
    const executeRequest = async (): Promise<T> => {
      this.abortControllers.set(requestKey, abortController);

      const headers: Record<string, string> = {};
      
      // Only set Content-Type for non-FormData requests
      // FormData should not have Content-Type set - browser will set multipart/form-data
      if (!(fetchOptions.body instanceof FormData)) {
        headers['Content-Type'] = 'application/json';
      }
      
      // Merge with any provided headers
      Object.assign(headers, fetchOptions.headers as Record<string, string>);

      if (this.token) {
        headers['Authorization'] = `Bearer ${this.token}`;
      }

      const fetcher = async () => {
        ensureCurrent();
        const url = `${this.baseUrl}${endpoint}`;
        const response = await fetch(url, {
          ...fetchOptions,
          headers,
          signal: requestSignal,
        });

        return this.handleResponse<T>(response, ensureCurrent);
      };

      const result = retries ? await this.retryRequest(fetcher, endpoint) : await fetcher();
      ensureCurrent();
      const duration = performance.now() - startTime;
      this.logger.log(method, endpoint, 200, duration);

      if (canShareGet && resolvedCacheTtl > 0 && this.inFlightGets.get(requestKey) === promise) {
        this.responseCache.set(requestKey, {
          value: result,
          expiresAt: Date.now() + resolvedCacheTtl,
        });
      } else if (method !== 'GET') {
        this.responseCache.clear();
      }

      return result;
    };

    const promise: Promise<T> = executeRequest().catch((error) => {
      clearTimeout(timeoutId);
      const duration = performance.now() - startTime;

      if (error instanceof Error && error.name === 'AbortError') {
        if (externalSignal?.aborted || revision !== this.authRevision) throw error;
        const timeoutError = new ServerError(`Request timeout after ${timeout}ms`);
        this.logger.log(method, endpoint, undefined, duration, timeoutError.message);
        throw timeoutError;
      }

      if (error instanceof ApiError) {
        this.logger.log(method, endpoint, error.status, duration, error.message);
        throw error;
      }

      const genericError = new ServerError(
        error instanceof Error ? error.message : 'Unknown error'
      );
      this.logger.log(method, endpoint, 500, duration, genericError.message);
      throw genericError;
    }).finally(() => {
      cleanupRequestSignal();
      clearTimeout(timeoutId);
      if (this.abortControllers.get(requestKey) === abortController) {
        this.abortControllers.delete(requestKey);
      }
      if (canShareGet && this.inFlightGets.get(requestKey) === promise) {
        this.inFlightGets.delete(requestKey);
      }
    });

    if (canShareGet) {
      this.inFlightGets.set(requestKey, promise);
    }

    return promise;
  }

  /**
   * Handle API responses
   */
  private async handleResponse<T>(response: Response, ensureCurrent: () => void): Promise<T> {
    const contentType = response.headers.get('content-type');
    let body: any;

    if (contentType?.includes('application/json')) {
      body = await response.json().catch(() => ({}));
    } else {
      body = await response.text();
    }

    // A delayed 401 from an earlier session must not clear the current one.
    ensureCurrent();
    if (!response.ok) {
      throw this.buildApiError(response.status, body);
    }

    return body.items ? body : body;
  }

  private buildApiError(status: number, body: any): ApiError {
    const error = body?.error || {};
    const message = error.message || body?.detail || (typeof body === 'string' && body ? body : `HTTP ${status}`);
    const metadata = error.metadata || body?.metadata;

    switch (status) {
      case 400:
        return new ValidationError(message, metadata);
      case 401:
        this.clearToken();
        return new AuthenticationError(message);
      case 403:
        return new AuthorizationError(message);
      case 402:
        return new EntitlementError(message, metadata);
      case 404:
        return new NotFoundError(message);
      case 422:
        return new ValidationError(message, metadata);
      case 429:
        return new RateLimitError(message || 'Rate limited - please try again later');
      case 500:
      case 502:
      case 503:
      case 504:
        return new ServerError(message);
      default:
        return new ApiError(status, error.code || 'UNKNOWN', message, metadata);
    }
  }

  /**
   * Cancel an ongoing request
   */
  cancelRequest(endpoint: string, method: string = 'GET'): void {
    const key = `${method} ${endpoint}`;
    const controller = this.abortControllers.get(key);
    if (controller) {
      controller.abort();
      this.abortControllers.delete(key);
    }
  }

  // ==================== Auth Endpoints ====================

  async register(credentials: {
    email: string;
    password: string;
    full_name?: string;
  }): Promise<TokenResponse> {
    return this.request('/auth/register', {
      method: 'POST',
      body: JSON.stringify(credentials),
    });
  }

  async login(credentials: {
    email: string;
    password: string;
  }): Promise<TokenResponse> {
    return this.request('/auth/login', {
      method: 'POST',
      body: JSON.stringify(credentials),
    });
  }

  async requestPasswordReset(email: string): Promise<{ message: string }> {
    return this.request('/auth/forgot-password', {
      method: 'POST',
      body: JSON.stringify({ email }),
      retries: false,
    });
  }

  async resetPassword(token: string, newPassword: string): Promise<{ message: string }> {
    return this.request('/auth/reset-password', {
      method: 'POST',
      body: JSON.stringify({ token, new_password: newPassword }),
      retries: false,
    });
  }

  async getGoogleAuthUrl(redirectPath?: string): Promise<{ authorization_url: string }> {
    const queryParams = new URLSearchParams();
    if (redirectPath) {
      queryParams.append('redirect_path', redirectPath);
    }
    const suffix = queryParams.toString();
    return this.request(`/auth/google/authorize${suffix ? `?${suffix}` : ''}`, {
      retries: false,
    });
  }

  async logout(): Promise<void> {
    this.clearToken();
  }

  async refresh(): Promise<TokenResponse> {
    return this.request('/auth/refresh', { method: 'POST' });
  }

  // ==================== Health Check ====================

  async health(): Promise<{ status: string; version: string; environment: string }> {
    return this.request('/health', { retries: false });
  }

  // ==================== Billing Endpoints ====================

  async getBillingPlans(): Promise<BillingPlanDefinition[]> {
    const response = await this.request<{ plans: BillingPlanDefinition[] }>('/billing/plans', {
      retries: false,
    });
    return response?.plans || [];
  }

  async getWorkspaceBillingSubscription(workspaceId: string): Promise<{
    workspace_id: string;
    subscription: BillingSubscription;
    plan: BillingPlanDefinition;
  }> {
    return this.request(`/billing/subscription?workspace_id=${encodeURIComponent(workspaceId)}`);
  }

  async getBillingUsage(workspaceId: string): Promise<BillingUsageResponse> {
    return this.request(`/billing/usage?workspace_id=${encodeURIComponent(workspaceId)}`);
  }

  async createBillingPortalSession(workspaceId: string, returnUrl?: string): Promise<{ url: string }> {
    return this.request('/billing/portal-session', {
      method: 'POST',
      body: JSON.stringify({
        workspace_id: workspaceId,
        return_url: returnUrl,
      }),
    });
  }

  // ==================== Documents Endpoints ====================

  async uploadDocument(
    file: File,
    workspaceId: string,
    options?: { signal?: AbortSignal }
  ): Promise<Document> {
    const formData = new FormData();
    formData.append('file', file);

    // workspace_id as query parameter (backend expects Query parameter)
    return this.request(`/documents/upload?workspace_id=${encodeURIComponent(workspaceId)}`, {
      method: 'POST',
      body: formData,
      signal: options?.signal,
    });
  }

  async listDocuments(
    workspaceId: string,
    params?: {
      status?: string;
      page?: number;
      page_size?: number;
      sort_by?: string;
      sort_order?: string;
    }
  ): Promise<ReturnType<typeof transformPaginatedDocuments>> {
    const queryParams = new URLSearchParams({ workspace_id: workspaceId });
    if (params?.status) queryParams.append('status', params.status);
    if (params?.page) queryParams.append('page', params.page.toString());
    if (params?.page_size) queryParams.append('page_size', params.page_size.toString());
    if (params?.sort_by) queryParams.append('sort_by', params.sort_by);
    if (params?.sort_order) queryParams.append('sort_order', params.sort_order);

    const response = await this.request(`/documents?${queryParams}`);
    return transformPaginatedDocuments(response);
  }

  async getDocument(documentId: string): Promise<Document> {
    return this.request(`/documents/${documentId}`);
  }

  /**
   * Get detailed ingestion status for a document.
   * CRITICAL FIX: Provides a fallback to fetch actual status from backend
   * when event streaming misses updates.
   */
  async getIngestionStatus(
    documentId: string
  ): Promise<{
    document_id: string;
    title: string;
    source_type: string;
    status: 'pending' | 'processing' | 'indexed' | 'failed';
    progress: {
      chunks_created: number;
      embeddings_created: number;
      total_tokens: number;
    };
    logs: Array<{
      stage: string;
      status: string;
      duration_ms: number;
      timestamp: string;
    }>;
    created_at: string;
    updated_at: string | null;
    error?: string;
  }> {
    return this.request(`/ingestion/status/${documentId}`);
  }

  /**
   * Get workspace-level ingestion statistics.
   * CRITICAL FIX: Provides accurate chunk/embedding counts from database
   * when event streaming is out of sync.
   */
  async getWorkspaceIngestionStatus(
    workspaceId: string,
    statusFilter?: string
  ): Promise<{
    workspace_id: string;
    total_documents: number;
    status_breakdown: Record<string, number>;
    aggregated_stats: {
      total_chunks: number;
      total_tokens: number;
      recent_activities_24h: number;
    };
    document_statuses: Array<{
      document_id: string;
      title: string;
      source_type: string;
      status: string;
      progress: {
        chunks_created: number;
        embeddings_created: number;
        total_tokens: number;
      };
      created_at: string;
      updated_at: string | null;
    }>;
  }> {
    const queryParams = new URLSearchParams();
    if (statusFilter) queryParams.append('status_filter', statusFilter);
    return this.request(
      `/ingestion/workspace/${workspaceId}/status${queryParams.toString() ? `?${queryParams}` : ''}`
    );
  }

  async deleteDocument(documentId: string): Promise<void> {
    await this.request(`/documents/${documentId}`, { method: 'DELETE' });
  }

  // ==================== Notes Endpoints ====================

  async createNote(note: {
    title: string;
    content: string;
    workspace_id?: string;
    tags?: string[];
    source_url?: string;
    note_type?: string;
  }): Promise<AppNote> {
    const response = await this.request('/notes', {
      method: 'POST',
      body: JSON.stringify(note),
    });
    return transformNoteFromAPI(response);
  }

  async listNotes(params?: {
    workspace_id?: string;
    search?: string;
    tags?: string[];
    page?: number;
    page_size?: number;
  }): Promise<PaginatedResponse<AppNote>> {
    const queryParams = new URLSearchParams();
    if (params?.workspace_id) queryParams.append('workspace_id', params.workspace_id);
    if (params?.search) queryParams.append('search', params.search);
    if (params?.tags) params.tags.forEach((tag) => queryParams.append('tags', tag));
    if (params?.page) queryParams.append('page', params.page.toString());
    if (params?.page_size) queryParams.append('page_size', params.page_size.toString());

    const response = await this.request(`/notes?${queryParams}`);
    return transformPaginatedNotes(response);
  }

  async getNote(noteId: string): Promise<AppNote> {
    const response = await this.request(`/notes/${noteId}`);
    return transformNoteFromAPI(response);
  }

  async getNoteComments(noteId: string): Promise<NoteComment[]> {
    const response = await this.request<any[]>(`/notes/${noteId}/comments`);
    return (response || []).map(transformNoteCommentFromAPI);
  }

  async createNoteComment(noteId: string, body: string): Promise<NoteComment> {
    const response = await this.request<any>(`/notes/${noteId}/comments`, {
      method: 'POST',
      body: JSON.stringify({ body }),
    });
    return transformNoteCommentFromAPI(response);
  }

  async createNoteReply(noteId: string, commentId: string, body: string): Promise<NoteComment> {
    const response = await this.request<any>(`/notes/${noteId}/comments/${commentId}/replies`, {
      method: 'POST',
      body: JSON.stringify({ body }),
    });
    return transformNoteCommentFromAPI(response);
  }

  async toggleNoteCommentReaction(noteId: string, commentId: string, emoji: string): Promise<NoteComment> {
    const response = await this.request<any>(`/notes/${noteId}/comments/${commentId}/reactions/${encodeURIComponent(emoji)}`, {
      method: 'POST',
    });
    return transformNoteCommentFromAPI(response);
  }

  async resolveNoteComment(noteId: string, commentId: string): Promise<NoteComment> {
    const response = await this.request<any>(`/notes/${noteId}/comments/${commentId}/resolve`, {
      method: 'POST',
    });
    return transformNoteCommentFromAPI(response);
  }

  async unresolveNoteComment(noteId: string, commentId: string): Promise<NoteComment> {
    const response = await this.request<any>(`/notes/${noteId}/comments/${commentId}/unresolve`, {
      method: 'POST',
    });
    return transformNoteCommentFromAPI(response);
  }

  async getNoteContributions(noteId: string): Promise<NoteContribution[]> {
    const response = await this.request<any[]>(`/notes/${noteId}/contributions`);
    return (response || []).map(transformNoteContributionFromAPI);
  }

  async getNoteAccess(noteId: string): Promise<NoteAccess> {
    const response: any = await this.request(`/notes/${noteId}/access`);
    return {
      noteId: response.note_id || response.noteId || noteId,
      accessSource: response.access_source || response.accessSource || 'workspace',
      canView: Boolean(response.can_view ?? response.canView),
      canUpdate: Boolean(response.can_update ?? response.canUpdate),
      canDelete: Boolean(response.can_delete ?? response.canDelete),
      canManage: Boolean(response.can_manage ?? response.canManage),
      collaboratorRole: response.collaborator_role || response.collaboratorRole || undefined,
    };
  }

  async createNoteInvite(
    noteId: string,
    payload: {
      invitee_email?: string;
      invitee_user_id?: string;
      role: 'viewer' | 'editor';
      expires_in_days?: number;
      message?: string;
    }
  ): Promise<{
    invite?: NoteInvite;
    inviteToken?: string;
    created: boolean;
    collaboratorUpdated: boolean;
    collaboratorRole?: 'viewer' | 'editor';
  }> {
    const response: any = await this.request(`/notes/${noteId}/invites`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });

    return {
      invite: response.invite ? transformNoteInviteFromAPI(response.invite) : undefined,
      inviteToken: response.invite_token || response.inviteToken || undefined,
      created: Boolean(response.created),
      collaboratorUpdated: Boolean(response.collaborator_updated ?? response.collaboratorUpdated),
      collaboratorRole: response.collaborator_role || response.collaboratorRole || undefined,
    };
  }

  async listNoteInvites(noteId: string): Promise<NoteInvite[]> {
    const response = await this.request<any[]>(`/notes/${noteId}/invites`);
    return (response || []).map(transformNoteInviteFromAPI);
  }

  async revokeNoteInvite(noteId: string, inviteId: string): Promise<NoteInvite> {
    const response = await this.request<any>(`/notes/${noteId}/invites/${inviteId}/revoke`, {
      method: 'POST',
    });
    return transformNoteInviteFromAPI(response);
  }

  async resolveNoteInvite(token: string): Promise<{
    invite: NoteInvite;
    noteTitle: string;
    canAccept: boolean;
  }> {
    const response: any = await this.request(`/notes/invites/resolve?token=${encodeURIComponent(token)}`);
    return {
      invite: transformNoteInviteFromAPI(response.invite),
      noteTitle: response.note_title || response.noteTitle || 'Untitled note',
      canAccept: Boolean(response.can_accept ?? response.canAccept),
    };
  }

  async acceptNoteInvite(token: string): Promise<{
    invite: NoteInvite;
    note: AppNote;
    canUpdate: boolean;
  }> {
    const response: any = await this.request(`/notes/invites/accept`, {
      method: 'POST',
      body: JSON.stringify({ token }),
    });
    return {
      invite: transformNoteInviteFromAPI(response.invite),
      note: transformNoteFromAPI(response.note),
      canUpdate: Boolean(response.can_update ?? response.canUpdate),
    };
  }

  async updateNote(
    noteId: string,
    updates: Partial<{
      title: string;
      content: string;
      tags: string[];
      connections: string[];
      note_type: string;
    }>
  ): Promise<AppNote> {
    const response = await this.request(`/notes/${noteId}`, {
      method: 'PATCH',
      body: JSON.stringify(updates),
    });
    return transformNoteFromAPI(response);
  }

  async syncCollaborativeNoteContent(
    noteId: string,
    content: string,
    options?: { signal?: AbortSignal; baseContent?: string }
  ): Promise<AppNote> {
    const response = await this.request(`/notes/${noteId}/collaboration`, {
      method: 'PATCH',
      body: JSON.stringify({
        content,
        ...(options?.baseContent !== undefined ? { base_content: options.baseContent } : {}),
      }),
      signal: options?.signal,
    });
    return transformNoteFromAPI(response);
  }

  async deleteNote(noteId: string): Promise<void> {
    await this.request(`/notes/${noteId}`, { method: 'DELETE' });
  }

  async getNoteVersions(noteId: string): Promise<NoteVersion[]> {
    const response = await this.request<any[]>(`/notes/${noteId}/versions`);
    return (response || []).map((version) => ({
      id: version.id,
      noteId: version.note_id,
      workspaceId: version.workspace_id || undefined,
      userId: version.user_id,
      versionNumber: version.version_number || 0,
      changeReason: version.change_reason || 'updated',
      restoredFromVersionId: version.restored_from_version_id || undefined,
      title: version.title || '',
      content: version.content || '',
      summary: version.summary || undefined,
      tags: Array.isArray(version.tags) ? version.tags : [],
      connections: Array.isArray(version.connections) ? version.connections : [],
      noteType: version.note_type || 'note',
      sourceUrl: version.source_url || undefined,
      wordCount: version.word_count || 0,
      diffSegments: Array.isArray(version.diff_segments)
        ? version.diff_segments.map((segment: any) => ({
            type: segment.type || 'unchanged',
            text: segment.text || '',
            wordCount: segment.word_count || 0,
          }))
        : [],
      metadata: version.metadata || {},
      createdAt: version.created_at ? new Date(version.created_at) : new Date(),
    }));
  }

  async restoreNoteVersion(noteId: string, versionId: string): Promise<{ note: AppNote; restoredVersion: NoteVersion }> {
    const response = await this.request<any>(`/notes/${noteId}/versions/${versionId}/restore`, {
      method: 'POST',
    });

    const restoredVersion: NoteVersion = {
      id: response.restored_version.id,
      noteId: response.restored_version.note_id,
      workspaceId: response.restored_version.workspace_id || undefined,
      userId: response.restored_version.user_id,
      versionNumber: response.restored_version.version_number || 0,
      changeReason: response.restored_version.change_reason || 'restored',
      restoredFromVersionId: response.restored_version.restored_from_version_id || undefined,
      title: response.restored_version.title || '',
      content: response.restored_version.content || '',
      summary: response.restored_version.summary || undefined,
      tags: Array.isArray(response.restored_version.tags) ? response.restored_version.tags : [],
      connections: Array.isArray(response.restored_version.connections) ? response.restored_version.connections : [],
      noteType: response.restored_version.note_type || 'note',
      sourceUrl: response.restored_version.source_url || undefined,
      wordCount: response.restored_version.word_count || 0,
      diffSegments: Array.isArray(response.restored_version.diff_segments)
        ? response.restored_version.diff_segments.map((segment: any) => ({
            type: segment.type || 'unchanged',
            text: segment.text || '',
            wordCount: segment.word_count || 0,
          }))
        : [],
      metadata: response.restored_version.metadata || {},
      createdAt: response.restored_version.created_at ? new Date(response.restored_version.created_at) : new Date(),
    };

    return {
      note: transformNoteFromAPI(response.note),
      restoredVersion,
    };
  }

  async getWorkspaceNotes(
    workspaceId: string,
    params?: {
      search?: string;
      tags?: string[];
      page?: number;
      page_size?: number;
    }
  ): Promise<PaginatedResponse<AppNote>> {
    const queryParams = new URLSearchParams();
    if (params?.search) queryParams.append('search', params.search);
    if (params?.tags) params.tags.forEach((tag) => queryParams.append('tags', tag));
    if (params?.page) queryParams.append('page', params.page.toString());
    if (params?.page_size) queryParams.append('page_size', params.page_size.toString());

    const response = await this.request(
      `/notes/workspace/${workspaceId}${queryParams.toString() ? `?${queryParams}` : ''}`
    );
    return transformPaginatedNotes(response);
  }

  async getNoteConnectionSuggestions(
    noteId: string,
    status: 'pending' | 'confirmed' | 'dismissed' = 'pending'
  ): Promise<NoteConnectionSuggestion[]> {
    const response = await this.request<any[]>(`/notes/${noteId}/connection-suggestions?status=${encodeURIComponent(status)}`);
    return (response || []).map((suggestion) => ({
      id: suggestion.id,
      workspaceId: suggestion.workspace_id,
      noteId: suggestion.note_id,
      suggestedNote: {
        id: suggestion.suggested_note.id,
        title: suggestion.suggested_note.title,
        contentPreview: suggestion.suggested_note.content_preview,
        tags: suggestion.suggested_note.tags || [],
        createdAt: suggestion.suggested_note.created_at ? new Date(suggestion.suggested_note.created_at) : new Date(),
      },
      similarityScore: suggestion.similarity_score || 0,
      reason: suggestion.reason || '',
      status: suggestion.status || 'pending',
      metadata: suggestion.metadata || {},
      respondedAt: suggestion.responded_at ? new Date(suggestion.responded_at) : undefined,
      createdAt: suggestion.created_at ? new Date(suggestion.created_at) : new Date(),
    }));
  }

  async confirmNoteConnectionSuggestion(
    noteId: string,
    suggestionId: string
  ): Promise<{ success: boolean; suggestion_id: string; note_id: string; status: string; connections: string[] }> {
    return this.request(`/notes/${noteId}/connection-suggestions/${suggestionId}/confirm`, {
      method: 'POST',
    });
  }

  async dismissNoteConnectionSuggestion(
    noteId: string,
    suggestionId: string
  ): Promise<{ success: boolean; suggestion_id: string; note_id: string; status: string; connections: string[] }> {
    return this.request(`/notes/${noteId}/connection-suggestions/${suggestionId}/dismiss`, {
      method: 'POST',
    });
  }

  // ==================== Live Thinking Sessions ====================

  async createThinkingSession(payload: {
    workspaceId: string;
    title: string;
    promptContext?: string;
    noteId?: string | null;
  }): Promise<ThinkingSession> {
    const response = await this.request('/thinking-sessions', {
      method: 'POST',
      body: JSON.stringify({
        workspace_id: payload.workspaceId,
        title: payload.title,
        prompt_context: payload.promptContext,
        note_id: payload.noteId ?? undefined,
      }),
    });

    return transformThinkingSessionFromAPI(response);
  }

  async listThinkingSessions(workspaceId: string): Promise<ThinkingSessionSummary[]> {
    const response = await this.request<any[]>(`/thinking-sessions/workspace/${workspaceId}`);
    return (response || []).map(transformThinkingSessionSummaryFromAPI);
  }

  async getThinkingSession(sessionId: string): Promise<ThinkingSession> {
    const response = await this.request(`/thinking-sessions/${sessionId}`);
    return transformThinkingSessionFromAPI(response);
  }

  async getThinkingSessionAccess(sessionId: string): Promise<ThinkingSessionAccess> {
    const response = await this.request(`/thinking-sessions/${sessionId}/access`);
    return transformThinkingSessionAccessFromAPI(response);
  }

  async transitionThinkingSession(
    sessionId: string,
    targetPhase: ThinkingSessionPhase,
  ): Promise<{ session: ThinkingSession; synthesisRunId?: string | null }> {
    const response: any = await this.request(`/thinking-sessions/${sessionId}/transitions`, {
      method: 'POST',
      body: JSON.stringify({ target_phase: targetPhase }),
    });

    return {
      session: transformThinkingSessionFromAPI(response.session),
      synthesisRunId: response.synthesis_run_id || response.synthesisRunId || null,
    };
  }

  // ==================== Workspaces Endpoints ====================

  async createWorkspace(workspace: {
    name: string;
    description?: string;
  }): Promise<Workspace> {
    return this.request('/workspaces', {
      method: 'POST',
      body: JSON.stringify(workspace),
    });
  }

  async listWorkspaces(): Promise<Workspace[]> {
    const response: any = await this.request('/workspaces');
    return Array.isArray(response) ? response : response.items || [];
  }

  async getWorkspace(workspaceId: string): Promise<Workspace> {
    return this.request(`/workspaces/${workspaceId}`);
  }

  async getUserPermissions(): Promise<Record<string, WorkspacePermissions>> {
    return this.request('/workspaces/permissions/bulk');
  }

  async getWorkspacePermissions(workspaceId: string): Promise<WorkspacePermissions> {
    return this.request(`/workspaces/${workspaceId}/permissions`);
  }

  async updateWorkspacePermissionOverride(
    workspaceId: string,
    userId: string,
    payload: {
      section: WorkspacePermissionSection;
      can_view?: boolean | null;
      can_create?: boolean | null;
      can_update?: boolean | null;
      can_delete?: boolean | null;
      can_manage?: boolean | null;
    }
  ): Promise<{
    workspace_id: string;
    user_id: string;
    section: WorkspacePermissionSection;
    can_view?: boolean | null;
    can_create?: boolean | null;
    can_update?: boolean | null;
    can_delete?: boolean | null;
    can_manage?: boolean | null;
  }> {
    return this.request(`/workspaces/${workspaceId}/permissions/${userId}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
  }

  async updateWorkspace(
    workspaceId: string,
    updates: Partial<{
      name: string;
      description: string;
      settings: Record<string, any>;
    }>
  ): Promise<Workspace> {
    return this.request(`/workspaces/${workspaceId}`, {
      method: 'PATCH',
      body: JSON.stringify(updates),
    });
  }

  async getWorkspaceStats(workspaceId: string): Promise<WorkspaceStatsResponse> {
    return this.request(`/workspaces/${workspaceId}/stats`);
  }

  // ==================== Settings Endpoints ====================

  async getMySettings(signal?: AbortSignal): Promise<UserSettingsResponse> {
    return this.request('/settings/me', { signal, retries: false });
  }

  async updateMySettings(settings: DeepPartial<ProductUserSettings>): Promise<UserSettingsResponse> {
    return this.request('/settings/me', {
      method: 'PATCH',
      retries: false,
      body: JSON.stringify({ settings }),
    });
  }

  async resetMySettings(): Promise<UserSettingsResponse> {
    return this.request('/settings/me/reset', {
      method: 'POST',
      retries: false,
    });
  }

  async getWorkspaceSettings(workspaceId: string, signal?: AbortSignal): Promise<WorkspaceSettingsResponse> {
    return this.request(`/settings/workspaces/${workspaceId}`, { signal, retries: false });
  }

  async updateWorkspaceSettings(
    workspaceId: string,
    settings: DeepPartial<ProductWorkspaceSettings>
  ): Promise<WorkspaceSettingsResponse> {
    return this.request(`/settings/workspaces/${workspaceId}`, {
      method: 'PATCH',
      retries: false,
      body: JSON.stringify({ settings }),
    });
  }

  async resetWorkspaceSettings(workspaceId: string): Promise<WorkspaceSettingsResponse> {
    return this.request(`/settings/workspaces/${workspaceId}/reset`, {
      method: 'POST',
      retries: false,
    });
  }

  // ==================== Search Endpoints ====================

  async search(
    query: string,
    workspaceId: string,
    options?: {
      limit?: number;
      signal?: AbortSignal;
      filters?: {
        tags?: string[];
        date_from?: string;
        date_to?: string;
        source_type?: string;
      };
    }
  ): Promise<SearchResponse> {
    const queryParams = new URLSearchParams({
      workspace_id: workspaceId,
      q: query,
      limit: String(options?.limit || 10),
    });

    if (options?.filters?.tags?.length) {
      queryParams.append('tags', options.filters.tags.join(','));
    }
    if (options?.filters?.date_from) {
      queryParams.append('date_from', options.filters.date_from);
    }
    if (options?.filters?.date_to) {
      queryParams.append('date_to', options.filters.date_to);
    }
    if (options?.filters?.source_type) {
      queryParams.append('source_type', options.filters.source_type);
    }

    return this.request(`/search/semantic?${queryParams.toString()}`, {
      signal: options?.signal,
      cacheTtl: 0, // Each execution needs a fresh search log ID, even for a server cache hit.
    });
  }

  async logSearchClick(
    workspaceId: string,
    searchLogId: string,
    chunkId: string
  ): Promise<{ status: string; clicked_count: number }> {
    const queryParams = new URLSearchParams({
      workspace_id: workspaceId,
      search_log_id: searchLogId,
      chunk_id: chunkId,
    });

    return this.request(`/search/log-click?${queryParams.toString()}`, {
      method: 'POST',
    });
  }

  // ==================== Audit Endpoints ====================

  async getAuditLogs(
    workspaceId: string,
    filters?: {
      action?: string;
      entity_type?: string;
      limit?: number;
      offset?: number;
    }
  ): Promise<PaginatedResponse<any>> {
    const queryParams = new URLSearchParams();
    if (filters?.action) queryParams.append('action', filters.action);
    if (filters?.entity_type) queryParams.append('entity_type', filters.entity_type);
    if (filters?.limit) queryParams.append('limit', filters.limit.toString());
    if (filters?.offset) queryParams.append('offset', filters.offset.toString());

    return this.request(`/audit/workspace/${workspaceId}?${queryParams}`);
  }

  // ==================== Knowledge Graph Endpoints ====================

  async getKnowledgeGraph(
    workspaceId: string,
    filters?: Partial<KnowledgeGraphFilters>,
    options?: { signal?: AbortSignal; retries?: boolean }
  ): Promise<KnowledgeGraph> {
    const queryParams = new URLSearchParams();
    for (const nodeType of filters?.nodeTypes || []) {
      queryParams.append('node_types', nodeType);
    }
    for (const edgeType of filters?.edgeTypes || []) {
      queryParams.append('edge_types', edgeType);
    }
    if (filters?.search) {
      queryParams.append('search', filters.search);
    }
    if (typeof filters?.minWeight === 'number') {
      queryParams.append('min_weight', String(filters.minWeight));
    }
    if (typeof filters?.includeIsolated === 'boolean') {
      queryParams.append('include_isolated', String(filters.includeIsolated));
    }
    if (typeof filters?.nodeLimit === 'number') {
      queryParams.append('node_limit', String(filters.nodeLimit));
    }
    if (typeof filters?.edgeLimit === 'number') {
      queryParams.append('edge_limit', String(filters.edgeLimit));
    }

    return this.request(
      `/knowledge-graph/${workspaceId}${queryParams.toString() ? `?${queryParams.toString()}` : ''}`,
      {
        signal: options?.signal,
        retries: options?.retries,
        timeout: 120000,
      }
    );
  }

  // ==================== Auth Additional Endpoints ====================

  async getCurrentUser(): Promise<{ id: string; email: string; full_name?: string; is_active: boolean }> {
    return this.request('/auth/me');
  }

  async changePassword(oldPassword: string, newPassword: string): Promise<void> {
    await this.request('/auth/change-password', {
      method: 'POST',
      body: JSON.stringify({ old_password: oldPassword, new_password: newPassword }),
    });
  }

  async inviteToWorkspace(workspaceId: string, email: string, role: 'admin' | 'member' | 'viewer'): Promise<any> {
    return this.request(`/workspaces/${workspaceId}/invite`, {
      method: 'POST',
      body: JSON.stringify({ email, role }),
    });
  }

  // ==================== Document Additional Endpoints ====================

  async getDocumentChunks(documentId: string): Promise<Array<{
    id: string;
    document_id: string;
    text: string;
    token_count: number;
    index: number;
    context_before?: string;
    context_after?: string;
  }>> {
    return this.request(`/documents/${documentId}/chunks`);
  }

  // ==================== Ingestion Endpoints ====================

  async retryIngestion(documentId: string): Promise<{ status: string; new_status: string }> {
    return this.request(`/ingestion/documents/${documentId}/retry`, {
      method: 'POST',
    });
  }

  async getIngestionLogs(documentId: string): Promise<Array<{
    stage: string;
    status: string;
    duration_ms: number;
    error?: string;
    timestamp: string;
  }>> {
    return this.request(`/ingestion/logs/${documentId}`);
  }

  // ==================== Enhanced Query/Search Endpoints ====================

  async query(
    query: string,
    workspaceId: string,
    options?: {
      limit?: number;
      model?: string;
      signal?: AbortSignal;
    }
  ): Promise<{
    query_id: string;
    answer_id: string;
    answer: string;
    sources: Array<{
      chunk_id: string;
      document_id: string;
      document_title: string;
      text: string;
      similarity: number;
    }>;
    confidence: number;
    confidence_factors: Record<string, number>;
    model_used: string;
    tokens_used: number;
    response_time_ms: number;
  }> {
    // RAG queries can take longer due to embedding generation + vector search + LLM generation
    // Timeout: 120 seconds (2 minutes) to allow for:
    // - Query embedding: ~5-10s
    // - Vector search: ~2-5s
    // - LLM generation with context: ~30-90s (depending on provider)
    // - Network/retry overhead: ~5-10s
    // - Cold start (if Ollama preload failed): ~60-80s additional
    const payload: Record<string, any> = {
      workspace_id: workspaceId,
      query,
      top_k: options?.limit || 5,
      include_sources: true,
    };

    if (options?.model) {
      payload.model = options.model;
    }

    return this.request(`/query`, {
      method: 'POST',
      body: JSON.stringify(payload),
      signal: options?.signal,
      retries: false, // The server can persist a query before the response fails.
      timeout: 300000, // 300s for RAG queries (180s backend LLM + 30s retrieval + 90s buffer for slow Ollama)
    });
  }

  async generateOnboardingCurriculum(
    workspaceId: string,
    role: string
  ): Promise<OnboardingCurriculum> {
    const response = await this.request<any>('/onboarding/curriculum', {
      method: 'POST',
      body: JSON.stringify({
        workspace_id: workspaceId,
        role,
      }),
      timeout: 120000,
    });
    return transformOnboardingCurriculumFromAPI(response);
  }

  // ==================== STEP 7 & 8: Answer Feedback & Verification ====================

  async getAnswerStep7Format(answerId: string): Promise<{ answer: string; confidence: number; sources: Array<{ document_id: string; chunk_index: number; similarity: number }> }> {
    return this.request(`/answers/${answerId}/step7`);
  }

  async submitAnswerFeedback(
    answerId: string,
    payload: {
      feedback_type: 'correct' | 'partially_correct' | 'irrelevant' | 'missing_expected_result' | 'wrong_result' | 'bad_highlight' | 'low_quality_answer' | 'hallucinated_or_unsupported' | 'other';
      target_kind: 'answer' | 'result';
      target_result_id?: string;
      search_log_id?: string;
      query_id?: string;
      query_text?: string;
      rating_value?: -1 | 0 | 1;
      reason_code?: 'result_unrelated' | 'expected_note_missing' | 'highlight_wrong' | 'wrong_source_used' | 'answer_unsupported' | 'similarity_misleading' | 'result_outdated' | 'duplicate_result' | 'other';
      comment?: string;
      result_ids?: string[];
      result_snapshot?: Array<Record<string, any>>;
      answer_snapshot?: Record<string, any>;
      retrieval_diagnostics?: Record<string, any>;
      metadata?: Record<string, any>;
    }
  ): Promise<{
    feedback_id: string;
    answer_id: string;
    feedback_type: string;
    target_kind: 'answer' | 'result';
    target_result_id?: string;
    reason_code?: string;
    comment?: string;
    updated_existing: boolean;
    feedback_status: string;
    search_log_id?: string;
    context_key: string;
    scope_key: string;
    chunks_updated: Array<{ chunk_id: string; document_id: string; old_weight: number; new_weight: number; accuracy: number; positive_count: number; negative_count: number; total_uses: number }>;
    confidence_change: number;
  }> {
    return this.request(`/answers/${answerId}/feedback`, {
      method: 'POST',
      body: JSON.stringify({ answer_id: answerId, ...payload }),
    });
  }

  async getCurrentAnswerFeedback(
    answerId: string,
    params?: {
      search_log_id?: string;
      query_id?: string;
      target_kind?: 'answer' | 'result';
      target_result_id?: string;
    }
  ): Promise<{
    exists: boolean;
    feedback_id?: string;
    feedback_type?: string;
    target_kind?: 'answer' | 'result';
    target_result_id?: string;
    reason_code?: string;
    comment?: string;
    rating_value?: number;
    search_log_id?: string;
    context_key?: string;
    scope_key?: string;
  }> {
    const queryParams = new URLSearchParams();
    if (params?.search_log_id) queryParams.append('search_log_id', params.search_log_id);
    if (params?.query_id) queryParams.append('query_id', params.query_id);
    if (params?.target_kind) queryParams.append('target_kind', params.target_kind);
    if (params?.target_result_id) queryParams.append('target_result_id', params.target_result_id);
    const suffix = queryParams.toString();
    return this.request(`/answers/${answerId}/feedback${suffix ? `?${suffix}` : ''}`);
  }

  async listCurrentAnswerFeedback(
    answerId: string,
    params?: {
      search_log_id?: string;
      query_id?: string;
    }
  ): Promise<Array<{
    feedback_id: string;
    feedback_type: string;
    target_kind: 'answer' | 'result';
    target_result_id?: string;
    reason_code?: string;
    comment?: string;
    rating_value?: number;
    search_log_id?: string;
    context_key: string;
    scope_key: string;
  }>> {
    const queryParams = new URLSearchParams();
    if (params?.search_log_id) queryParams.append('search_log_id', params.search_log_id);
    if (params?.query_id) queryParams.append('query_id', params.query_id);
    const suffix = queryParams.toString();
    return this.request(`/answers/${answerId}/feedback-list${suffix ? `?${suffix}` : ''}`);
  }

  async getChunkCredibilityScores(workspaceId: string, limit: number = 50): Promise<Array<{
    chunk_id: string;
    document_id: string;
    credibility_score: number;
    accuracy_rate: number;
    positive_feedback: number;
    negative_feedback: number;
    total_uses: number;
    updated_at?: string;
  }>> {
    return this.request(`/answers/${workspaceId}/credibility?limit=${limit}`);
  }

  async getModelEvaluationMetrics(workspaceId: string): Promise<{
    total_feedback: number;
    approved_count: number;
    rejected_count: number;
    approval_rate: number;
    rejection_rate: number;
    average_rating: number;
  }> {
    return this.request(`/answers/${workspaceId}/evaluation-metrics`);
  }

  async getNotifications(limit: number = 50): Promise<UserNotification[]> {
    const response = await this.request<any[]>(`/notifications?limit=${encodeURIComponent(String(limit))}`);
    return (response || []).map(transformUserNotificationFromAPI);
  }

  async markNotificationRead(notificationId: string): Promise<UserNotification> {
    const response = await this.request<any>(`/notifications/${notificationId}/read`, {
      method: 'POST',
    });
    return transformUserNotificationFromAPI(response);
  }

  async listApprovalWorkflows(
    workspaceId: string,
    params?: {
      status?: ApprovalWorkflowStatus;
      limit?: number;
    }
  ): Promise<ApprovalWorkflowItem[]> {
    const queryParams = new URLSearchParams({ workspace_id: workspaceId });
    if (params?.status) queryParams.append('status', params.status);
    if (params?.limit) queryParams.append('limit', String(params.limit));
    const response = await this.request<any[]>(`/approval-workflows?${queryParams.toString()}`);
    return (response || []).map(transformApprovalWorkflowItemFromAPI);
  }

  async getApprovalWorkflowSummary(workspaceId: string): Promise<ApprovalWorkflowSummary> {
    const response = await this.request<any>(`/approval-workflows/summary?workspace_id=${encodeURIComponent(workspaceId)}`);
    return transformApprovalWorkflowSummaryFromAPI(response);
  }

  async getApprovalWorkflowHistory(noteId: string): Promise<ApprovalWorkflowTransition[]> {
    const response = await this.request<any[]>(`/approval-workflows/notes/${noteId}/history`);
    return (response || []).map(transformApprovalWorkflowTransitionFromAPI);
  }

  async submitApprovalWorkflow(
    noteId: string,
    payload: {
      currentStatus: ApprovalWorkflowStatus;
      priority?: ApprovalWorkflowPriority;
      dueAt?: Date | null;
      comment?: string;
    }
  ): Promise<ApprovalWorkflowItem> {
    const response = await this.request<any>(`/approval-workflows/notes/${noteId}/submit`, {
      method: 'POST',
      body: JSON.stringify({
        current_status: payload.currentStatus,
        priority: payload.priority,
        due_at: payload.dueAt ? payload.dueAt.toISOString() : null,
        comment: payload.comment,
      }),
    });
    return transformApprovalWorkflowItemFromAPI(response);
  }

  async resubmitApprovalWorkflow(
    noteId: string,
    payload: {
      currentStatus: ApprovalWorkflowStatus;
      priority?: ApprovalWorkflowPriority;
      dueAt?: Date | null;
      comment?: string;
    }
  ): Promise<ApprovalWorkflowItem> {
    const response = await this.request<any>(`/approval-workflows/notes/${noteId}/resubmit`, {
      method: 'POST',
      body: JSON.stringify({
        current_status: payload.currentStatus,
        priority: payload.priority,
        due_at: payload.dueAt ? payload.dueAt.toISOString() : null,
        comment: payload.comment,
      }),
    });
    return transformApprovalWorkflowItemFromAPI(response);
  }

  async approveApprovalWorkflow(
    noteId: string,
    payload: {
      currentStatus: ApprovalWorkflowStatus;
      comment?: string;
    }
  ): Promise<ApprovalWorkflowItem> {
    const response = await this.request<any>(`/approval-workflows/notes/${noteId}/approve`, {
      method: 'POST',
      body: JSON.stringify({
        current_status: payload.currentStatus,
        comment: payload.comment,
      }),
    });
    return transformApprovalWorkflowItemFromAPI(response);
  }

  async rejectApprovalWorkflow(
    noteId: string,
    payload: {
      currentStatus: ApprovalWorkflowStatus;
      comment: string;
    }
  ): Promise<ApprovalWorkflowItem> {
    const response = await this.request<any>(`/approval-workflows/notes/${noteId}/reject`, {
      method: 'POST',
      body: JSON.stringify({
        current_status: payload.currentStatus,
        comment: payload.comment,
      }),
    });
    return transformApprovalWorkflowItemFromAPI(response);
  }

  async requestChangesApprovalWorkflow(
    noteId: string,
    payload: {
      currentStatus: ApprovalWorkflowStatus;
      comment: string;
    }
  ): Promise<ApprovalWorkflowItem> {
    const response = await this.request<any>(`/approval-workflows/notes/${noteId}/request-changes`, {
      method: 'POST',
      body: JSON.stringify({
        current_status: payload.currentStatus,
        comment: payload.comment,
      }),
    });
    return transformApprovalWorkflowItemFromAPI(response);
  }

  async cancelApprovalWorkflow(
    noteId: string,
    payload: {
      currentStatus: ApprovalWorkflowStatus;
      comment?: string;
    }
  ): Promise<ApprovalWorkflowItem> {
    const response = await this.request<any>(`/approval-workflows/notes/${noteId}/cancel`, {
      method: 'POST',
      body: JSON.stringify({
        current_status: payload.currentStatus,
        comment: payload.comment,
      }),
    });
    return transformApprovalWorkflowItemFromAPI(response);
  }

  // ==================== Trigger/Action Automations ====================

  async listAutomations(workspaceId: string): Promise<Workflow[]> {
    const response = await this.request<any[]>(`/automations?workspace_id=${encodeURIComponent(workspaceId)}`);
    return (response || []).map(transformAutomationFromAPI);
  }

  async createAutomation(payload: {
    workspaceId: string;
    name: string;
    triggerType: WorkflowTriggerType;
    conditions?: WorkflowCondition[];
    actions: WorkflowAction[];
    enabled?: boolean;
  }): Promise<Workflow> {
    const response = await this.request<any>('/automations', {
      method: 'POST',
      body: JSON.stringify({
        workspace_id: payload.workspaceId,
        name: payload.name,
        trigger_type: payload.triggerType,
        conditions: payload.conditions || [],
        actions: payload.actions,
        enabled: payload.enabled ?? true,
      }),
    });
    return transformAutomationFromAPI(response);
  }

  async updateAutomation(
    automationId: string,
    payload: Partial<{
      name: string;
      triggerType: WorkflowTriggerType;
      conditions: WorkflowCondition[];
      actions: WorkflowAction[];
      enabled: boolean;
    }>
  ): Promise<Workflow> {
    const body: Record<string, unknown> = {};
    if (payload.name !== undefined) body.name = payload.name;
    if (payload.triggerType !== undefined) body.trigger_type = payload.triggerType;
    if (payload.conditions !== undefined) body.conditions = payload.conditions;
    if (payload.actions !== undefined) body.actions = payload.actions;
    if (payload.enabled !== undefined) body.enabled = payload.enabled;

    const response = await this.request<any>(`/automations/${automationId}`, {
      method: 'PATCH',
      body: JSON.stringify(body),
    });
    return transformAutomationFromAPI(response);
  }

  async deleteAutomation(automationId: string): Promise<void> {
    await this.request(`/automations/${automationId}`, { method: 'DELETE' });
  }

  // ==================== Workspace Member Endpoints ====================

  async getWorkspaceMembers(workspaceId: string): Promise<Array<{
    user_id: string;
    email: string;
    full_name?: string;
    role: string;
    joined_at: string;
  }>> {
    return this.request(`/workspaces/${workspaceId}/members`);
  }

  async removeMember(workspaceId: string, userId: string): Promise<void> {
    await this.request(`/workspaces/${workspaceId}/members/${userId}`, {
      method: 'DELETE',
    });
  }

  async deleteWorkspace(workspaceId: string): Promise<void> {
    await this.request(`/workspaces/${workspaceId}`, { method: 'DELETE' });
  }

  // ==================== Connector Endpoints ====================

  async createConnector(connector: {
    workspace_id: string;
    connector_type: string;
    access_token: string;
    refresh_token?: string;
    config?: Record<string, any>;
  }): Promise<any> {
    return this.request('/connectors', {
      method: 'POST',
      body: JSON.stringify(connector),
    });
  }

  async listIntegrationProviders(): Promise<Array<{
    provider: string;
    label: string;
    required_scopes: string[];
    capabilities: string[];
  }>> {
    return this.request('/connectors/providers');
  }

  async getIntegrationOAuthUrl(provider: string, workspaceId: string): Promise<{ authorization_url: string }> {
    return this.request(
      `/connectors/oauth/${encodeURIComponent(provider)}/authorize?workspace_id=${encodeURIComponent(workspaceId)}`
    );
  }

  async listConnectors(workspaceId: string): Promise<{ connectors: any[] }> {
    return this.request(`/connectors/workspace/${encodeURIComponent(workspaceId)}`);
  }

  async syncConnector(connectorId: string, workspaceId: string): Promise<any> {
    return this.request(
      `/connectors/${encodeURIComponent(connectorId)}/sync?workspace_id=${encodeURIComponent(workspaceId)}`,
      { method: 'POST' }
    );
  }

  async syncConnectorInline(connectorId: string, workspaceId: string): Promise<any> {
    return this.request(
      `/connectors/${encodeURIComponent(connectorId)}/sync?workspace_id=${encodeURIComponent(workspaceId)}&run_inline=true`,
      { method: 'POST', timeout: 120000 }
    );
  }

  async updateConnector(
    connectorId: string,
    workspaceId: string,
    payload: {
      config?: Record<string, any>;
      is_active?: boolean;
    }
  ): Promise<any> {
    return this.request(
      `/connectors/${encodeURIComponent(connectorId)}?workspace_id=${encodeURIComponent(workspaceId)}`,
      {
        method: 'PATCH',
        body: JSON.stringify(payload),
      }
    );
  }

  async deleteConnector(connectorId: string, workspaceId: string): Promise<void> {
    await this.request(
      `/connectors/${encodeURIComponent(connectorId)}?workspace_id=${encodeURIComponent(workspaceId)}`,
      { method: 'DELETE' }
    );
  }

  async listConnectorSyncItems(
    connectorId: string,
    workspaceId: string,
    limit: number = 20
  ): Promise<{ items: any[] }> {
    return this.request(
      `/connectors/${encodeURIComponent(connectorId)}/sync-items?workspace_id=${encodeURIComponent(workspaceId)}&limit=${encodeURIComponent(String(limit))}`
    );
  }

  async postSlackMessage(
    connectorId: string,
    workspaceId: string,
    payload: {
      channel_id?: string;
      channel?: string;
      title: string;
      body?: string;
      message?: string;
      context?: string[];
      buttons?: Array<Record<string, any>>;
      unfurl_links?: boolean;
    }
  ): Promise<any> {
    return this.request(
      `/connectors/${encodeURIComponent(connectorId)}/slack/post?workspace_id=${encodeURIComponent(workspaceId)}`,
      {
        method: 'POST',
        body: JSON.stringify(payload),
      }
    );
  }
}

// Export singleton instance
export const api = new ApiClient();

// React hook for API
export function useApi() {
  return api;
}

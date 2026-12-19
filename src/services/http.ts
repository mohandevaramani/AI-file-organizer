// SortWise HTTP client connecting directly to the local FastAPI service

function getBaseUrl(): string {
  return window.sortwiseDesktop?.apiBaseUrl || import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000';
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${getBaseUrl()}${path}`, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers || {})
    }
  });

  if (!response.ok) {
    let errorMsg = 'API request failed';
    try {
      const body = await response.json();
      errorMsg = body.detail || body.message || errorMsg;
    } catch {
      errorMsg = response.statusText || errorMsg;
    }
    throw new Error(errorMsg);
  }
  
  return response.json() as Promise<T>;
}

export interface OllamaStatus {
  installed: boolean;
  running: boolean;
  endpoint: string;
  target_model: string;
  model_ready: boolean;
  available_models: string[];
  status_message: string;
  error_detail?: string;
  is_local?: boolean;
  warning?: string;
}

export interface SubjectItem {
  id: string;
  name: string;
  subcategories: string[];
  is_active: boolean;
  created_at?: string;
}

export interface PreviewFileItem {
  relative_path: string;
  old_name: string;
  new_name: string;
  category: string;
  subcategory: string;
  subject: string;
  target_folder: string;
  size: number;
  confidence: number;
  method: string;
  classification_method?: string;
  extraction_status?: string;
  duplicate: boolean;
  duplicate_group?: string | null;
  duplicate_of?: string;
  content_hash?: string;
  excluded?: boolean;
}

export interface PreviewResponse {
  preview_id: string;
  source: string;
  destination: string;
  file_count: number;
  folder_count: number;
  duplicate_count: number;
  duplicate_groups?: Record<string, string[]>;
  files: PreviewFileItem[];
}

export interface HistorySession {
  session_id: string;
  source: string;
  destination: string;
  mode: string;
  created_at: string;
  moved_count: number;
  status: string;
  error_detail?: string;
  undone_at?: string;
}

export interface HistoryMove {
  id: number;
  session_id: string;
  original_path: string;
  new_path: string;
  filename: string;
  file_type: string;
  category: string;
  subcategory: string;
  status: string;
  timestamp: string;
  error?: string;
  restored_path?: string;
  restored_at?: string;
  error_detail?: string;
}

export interface FileOverride {
  relative_path: string;
  target_folder?: string;
  new_name?: string;
  category?: string;
  subcategory?: string;
  excluded?: boolean;
}

export const httpApi = {
  health: () => request<{ ok: boolean; allowed_root: string; ollama: OllamaStatus }>('/api/health'),
  ollamaStatus: () => request<OllamaStatus>('/api/ollama/status'),
  getSettings: () => request<Record<string, any>>('/api/settings'),
  saveSettings: (settings: Record<string, any>) => request<{ ok: boolean; settings: Record<string, any> }>('/api/settings', {
    method: 'POST',
    body: JSON.stringify(settings)
  }),
  getSubjects: () => request<SubjectItem[]>('/api/subjects'),
  createSubject: (name: string, subcategories: string[]) => request<SubjectItem>('/api/subjects', {
    method: 'POST',
    body: JSON.stringify({ name, subcategories })
  }),
  updateSubject: (id: string, name: string, subcategories: string[], is_active: boolean) => request<{ ok: boolean }>('/api/subjects/' + id, {
    method: 'PUT',
    body: JSON.stringify({ name, subcategories, is_active })
  }),
  deleteSubject: (id: string) => request<{ ok: boolean }>('/api/subjects/' + id, {
    method: 'DELETE'
  }),
  addSubcategory: (subjId: string, subcategory: string) => request<{ ok: boolean }>('/api/subjects/' + subjId + '/subcategories', {
    method: 'POST',
    body: JSON.stringify({ subcategory })
  }),
  renameSubcategory: (subjId: string, old_name: string, new_name: string) => request<{ ok: boolean }>('/api/subjects/' + subjId + '/subcategories', {
    method: 'PUT',
    body: JSON.stringify({ old_name, new_name })
  }),
  deleteSubcategory: (subjId: string, subcat: string) => request<{ ok: boolean }>('/api/subjects/' + subjId + '/subcategories/' + encodeURIComponent(subcat), {
    method: 'DELETE'
  }),
  listFiles: (source: string) => request<{ source: string; count: number; files: any[] }>(`/api/files?source=${encodeURIComponent(source)}`),
  preview: (payload: {
    source: string;
    destination?: string;
    mode: string;
    selected_subjects?: string[];
    smart_rename?: boolean;
    detect_duplicates?: boolean;
    excluded_extensions?: string[];
  }) => request<PreviewResponse>('/api/organize/preview', {
    method: 'POST',
    body: JSON.stringify(payload)
  }),
  apply: (preview_id: string, overrides?: FileOverride[]) => request<{ session_id: string; moved: number; moves: any[] }>('/api/organize/apply', {
    method: 'POST',
    body: JSON.stringify({ preview_id, confirm: true, overrides })
  }),
  getHistory: () => request<HistorySession[]>('/api/history'),
  getHistoryDetail: (session_id: string) => request<{ session_id: string; moves: HistoryMove[] }>(`/api/history/${encodeURIComponent(session_id)}`),
  undo: (session_id: string) => request<{ restored: number; failed: number; conflicts: number; removed_dirs?: number; errors: string[]; status: string }>('/api/history/undo', {
    method: 'POST',
    body: JSON.stringify({ session_id })
  }),
  search: (q: string, source: string) => request<{ results: any[] }>(`/api/search?q=${encodeURIComponent(q)}&source=${encodeURIComponent(source)}`)
};

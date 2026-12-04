export interface FileItem {
  id?: string;
  name: string;
  relative_path?: string;
  size: number | string;
  type?: string;
  extension?: string;
  folder?: string;
  newName?: string;
  confidence?: 'High' | 'Medium' | 'Low' | number;
  subject?: string;
  snippet?: string;
  duplicate?: boolean;
  excluded?: boolean;
  modified?: string;
  category?: string;
  subcategory?: string;
}

export interface Session {
  id: string;
  date: string;
  folder: string;
  count: number;
  mode: string;
  changes: { from: string; to: string }[];
}

export interface PreviewRow {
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
  duplicate: boolean;
  excluded?: boolean;
}

export interface HistorySessionItem {
  session_id: string;
  source: string;
  destination: string;
  mode: string;
  created_at: string;
  moved_count: number;
  status: string;
}

export interface Subject {
  id: string;
  name: string;
  subcategories: string[];
  is_active: boolean;
  created_at?: string;
}

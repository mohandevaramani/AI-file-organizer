import React, { useState, useEffect, useCallback, useMemo } from 'react';
import {
  LayoutDashboard,
  FolderTree,
  Tags,
  Compass,
  History,
  Settings,
  FolderOpen,
  RefreshCw,
  Sun,
  Moon,
  Play,
  Check,
  X,
  AlertCircle,
  FileText,
  FileImage,
  Film,
  FileCode,
  FileArchive,
  File,
  Undo2,
  Trash2,
  Plus,
  Edit2,
  ExternalLink,
  ShieldCheck,
  Search,
  ChevronRight,
  Info
} from 'lucide-react';
import {
  httpApi,
  OllamaStatus,
  SubjectItem,
  PreviewFileItem,
  HistorySession,
  HistoryMove
} from './services/http';

type ActivePage = 'dashboard' | 'organize' | 'subjects' | 'autodiscover' | 'history' | 'settings';

function formatBytes(bytes: number): string {
  if (bytes === 0) return '0 B';
  const k = 1024;
  const sizes = ['B', 'KB', 'MB', 'GB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return parseFloat((bytes / Math.pow(k, i)).toFixed(1)) + ' ' + sizes[i];
}

function getFileIcon(ext: string) {
  const e = ext.toLowerCase();
  if (['.jpg', '.jpeg', '.png', '.gif', '.webp', '.svg'].includes(e)) return FileImage;
  if (['.mp4', '.mov', '.mkv', '.avi', '.webm'].includes(e)) return Film;
  if (['.py', '.js', '.ts', '.html', '.css', '.json', '.java', '.cpp'].includes(e)) return FileCode;
  if (['.zip', '.rar', '.7z', '.tar', '.gz'].includes(e)) return FileArchive;
  if (['.pdf', '.docx', '.doc', '.txt', '.rtf', '.xlsx', '.pptx'].includes(e)) return FileText;
  return File;
}

export default function App() {
  const [page, setPage] = useState<ActivePage>('dashboard');
  const [theme, setTheme] = useState<'light' | 'dark' | 'system'>(() => {
    return (localStorage.getItem('sortwise_theme') as any) || 'light';
  });
  const [isDark, setIsDark] = useState(false);

  // System status
  const [backendConnected, setBackendConnected] = useState(false);
  const [ollamaStatus, setOllamaStatus] = useState<OllamaStatus | null>(null);
  const [statusNotice, setStatusNotice] = useState<{ message: string; type: 'info' | 'success' | 'error' } | null>(null);

  // Settings
  const [settings, setSettings] = useState<Record<string, any>>({});
  const [sourceDir, setSourceDir] = useState<string>('');
  const [destDir, setDestDir] = useState<string>('');
  const [useCustomDest, setUseCustomDest] = useState(false);
  const [organizeMode, setOrganizeMode] = useState<'subject' | 'autodiscover' | 'type'>('subject');
  const [detectDupes, setDetectDupes] = useState(true);
  const [smartRename, setSmartRename] = useState(false);
  const [excludedExts, setExcludedExts] = useState('tmp, log, bak');

  // Subjects
  const [subjects, setSubjects] = useState<SubjectItem[]>([]);
  const [newSubjName, setNewSubjName] = useState('');
  const [newSubjCats, setNewSubjCats] = useState('');
  const [showAddSubjModal, setShowAddSubjModal] = useState(false);

  // History
  const [historyList, setHistoryList] = useState<HistorySession[]>([]);
  const [selectedSessionMoves, setSelectedSessionMoves] = useState<{ id: string; moves: HistoryMove[] } | null>(null);

  // Organize Preview
  const [isScanning, setIsScanning] = useState(false);
  const [previewData, setPreviewData] = useState<{
    preview_id: string;
    source: string;
    destination: string;
    files: PreviewFileItem[];
  } | null>(null);
  const [previewFilter, setPreviewFilter] = useState('');
  const [previewTab, setPreviewTab] = useState<'all' | 'duplicates' | 'selected'>('all');
  const [editingFilePath, setEditingFilePath] = useState<string | null>(null);
  const [editTargetFolder, setEditTargetFolder] = useState('');
  const [editNewName, setEditNewName] = useState('');
  const [editCategory, setEditCategory] = useState('');
  const [editSubcategory, setEditSubcategory] = useState('');
  const [showConfirmModal, setShowConfirmModal] = useState(false);
  const [isApplying, setIsApplying] = useState(false);

  // Auto-discover state
  const [discoverFolder, setDiscoverFolder] = useState('');
  const [isDiscovering, setIsDiscovering] = useState(false);
  const [discoveredClusters, setDiscoveredClusters] = useState<any[]>([]);

  const notify = (message: string, type: 'info' | 'success' | 'error' = 'info') => {
    setStatusNotice({ message, type });
    setTimeout(() => setStatusNotice(null), 4000);
  };

  // Sync dark theme
  useEffect(() => {
    const isDarkTheme = theme === 'dark' || (theme === 'system' && window.matchMedia('(prefers-color-scheme: dark)').matches);
    setIsDark(isDarkTheme);
    document.documentElement.classList.toggle('dark', isDarkTheme);
    localStorage.setItem('sortwise_theme', theme);
  }, [theme]);

  // Initial load & refresh
  const refreshAll = useCallback(async () => {
    try {
      const health = await httpApi.health();
      setBackendConnected(true);
      setOllamaStatus(health.ollama);

      const s = await httpApi.getSettings();
      setSettings(s);
      if (!sourceDir && s.default_source) setSourceDir(s.default_source);
      if (!destDir && s.default_destination) setDestDir(s.default_destination);
      if (!discoverFolder && s.default_source) setDiscoverFolder(s.default_source);

      const subjs = await httpApi.getSubjects();
      setSubjects(subjs);

      const hist = await httpApi.getHistory();
      setHistoryList(hist);
    } catch {
      setBackendConnected(false);
    }
  }, [sourceDir, destDir, discoverFolder]);

  useEffect(() => {
    void refreshAll();
  }, [refreshAll]);

  // Desktop folder picker bridge
  const pickFolder = async (target: 'source' | 'dest' | 'discover') => {
    if (window.sortwiseDesktop) {
      try {
        const path = await window.sortwiseDesktop.chooseFolder();
        if (path) {
          if (target === 'source') setSourceDir(path);
          else if (target === 'dest') setDestDir(path);
          else if (target === 'discover') setDiscoverFolder(path);
          notify(`Selected folder: ${path}`, 'success');
        }
      } catch (err) {
        notify('Folder picker error', 'error');
      }
    } else {
      notify('Folder selection: In browser mode, type the full local path into the text box.', 'info');
    }
  };

  // Create preview
  const handleScanPreview = async (
    overrideMode?: 'subject' | 'autodiscover' | 'type',
    sourceOverride?: string,
    customClusters?: Array<{ category: string; subcategory?: string; keywords?: string[] }>
  ) => {
    const targetSource = (sourceOverride !== undefined ? sourceOverride : sourceDir).trim();
    if (!targetSource) {
      notify('Please select or specify a source folder.', 'error');
      return;
    }
    setIsScanning(true);
    setPreviewData(null);
    try {
      const mode = overrideMode || organizeMode;
      const resp = await httpApi.preview({
        source: targetSource,
        destination: useCustomDest && destDir.trim() ? destDir.trim() : undefined,
        mode,
        smart_rename: smartRename,
        detect_duplicates: detectDupes,
        excluded_extensions: excludedExts.split(',').map(x => x.trim()).filter(Boolean),
        custom_clusters: customClusters
      });
      if (resp.file_count === 0) {
        notify('No eligible files found in selected folder.', 'info');
      } else {
        setPreviewData({
          preview_id: resp.preview_id,
          source: resp.source,
          destination: resp.destination,
          files: resp.files
        });
        notify(`Scan complete: ${resp.file_count} files analyzed`, 'success');
      }
    } catch (err: any) {
      notify(err.message || 'Error scanning folder', 'error');
    } finally {
      setIsScanning(false);
    }
  };

  // Exclude duplicate copies while retaining the first occurrence
  const handleExcludeDuplicates = () => {
    if (!previewData) return;
    const seenHashes = new Set<string>();
    let excludedCount = 0;
    const updated = previewData.files.map(f => {
      const hashKey = f.content_hash || f.duplicate_of;
      if (f.duplicate && hashKey) {
        if (seenHashes.has(hashKey)) {
          excludedCount++;
          return { ...f, excluded: true };
        } else {
          seenHashes.add(hashKey);
          return f;
        }
      }
      return f;
    });
    setPreviewData({ ...previewData, files: updated });
    notify(`Excluded ${excludedCount} duplicate copies. Primary files retained for organizing.`, 'info');
  };

  // Apply preview moves
  const handleApplyMoves = async () => {
    if (!previewData) return;
    setIsApplying(true);
    try {
      const overrides = previewData.files.map(f => ({
        relative_path: f.relative_path,
        target_folder: f.target_folder,
        new_name: f.new_name,
        excluded: f.excluded || false
      }));

      const res = await httpApi.apply(previewData.preview_id, overrides);
      setShowConfirmModal(false);
      setPreviewData(null);
      notify(`Successfully organized ${res.moved} files.`, 'success');
      await refreshAll();
      setPage('history');
    } catch (err: any) {
      notify(err.message || 'Failed to move files', 'error');
    } finally {
      setIsApplying(false);
    }
  };

  // Undo session
  const handleUndoSession = async (sessionId: string) => {
    try {
      const res = await httpApi.undo(sessionId);
      if (res.failed > 0) {
        notify(`Restored ${res.restored} files (${res.failed} files could not be restored).`, 'error');
      } else {
        notify(`Restored ${res.restored} files back to their original locations.`, 'success');
      }
      await refreshAll();
    } catch (err: any) {
      notify(err.message || 'Undo operation failed', 'error');
    }
  };

  // Subject management
  const handleCreateSubject = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newSubjName.trim()) return;
    try {
      const subcats = newSubjCats.split(',').map(s => s.trim()).filter(Boolean);
      await httpApi.createSubject(newSubjName.trim(), subcats);
      setNewSubjName('');
      setNewSubjCats('');
      setShowAddSubjModal(false);
      notify('Subject created successfully', 'success');
      await refreshAll();
    } catch (err: any) {
      notify(err.message || 'Failed to create subject', 'error');
    }
  };

  const handleToggleSubject = async (subj: SubjectItem) => {
    try {
      await httpApi.updateSubject(subj.id, subj.name, subj.subcategories, !subj.is_active);
      await refreshAll();
    } catch (err: any) {
      notify(err.message || 'Failed to update subject', 'error');
    }
  };

  const handleDeleteSubject = async (id: string) => {
    if (!confirm('Are you sure you want to remove this subject?')) return;
    try {
      await httpApi.deleteSubject(id);
      notify('Subject removed', 'info');
      await refreshAll();
    } catch (err: any) {
      notify(err.message || 'Failed to delete subject', 'error');
    }
  };

  const handleRenameSubject = async (subj: SubjectItem) => {
    const newName = prompt('Enter new name for subject:', subj.name);
    if (!newName || !newName.trim() || newName.trim() === subj.name) return;
    try {
      await httpApi.updateSubject(subj.id, newName.trim(), subj.subcategories, subj.is_active);
      notify('Subject renamed', 'success');
      await refreshAll();
    } catch (err: any) {
      notify(err.message || 'Failed to rename subject', 'error');
    }
  };

  const handleAddSubcat = async (subj: SubjectItem, subcat: string) => {
    const clean = subcat.trim();
    if (!clean || subj.subcategories.includes(clean)) return;
    try {
      await httpApi.addSubcategory(subj.id, clean);
      await refreshAll();
    } catch (err: any) {
      notify(err.message || 'Failed to add subcategory', 'error');
    }
  };

  const handleRenameSubcat = async (subj: SubjectItem, oldName: string) => {
    const newName = prompt(`Rename subcategory "${oldName}" to:`, oldName);
    if (!newName || !newName.trim() || newName.trim() === oldName) return;
    try {
      await httpApi.renameSubcategory(subj.id, oldName, newName.trim());
      notify('Subcategory renamed', 'success');
      await refreshAll();
    } catch (err: any) {
      notify(err.message || 'Failed to rename subcategory', 'error');
    }
  };

  const handleRemoveSubcat = async (subj: SubjectItem, subcat: string) => {
    try {
      await httpApi.deleteSubcategory(subj.id, subcat);
      await refreshAll();
    } catch (err: any) {
      notify(err.message || 'Failed to remove subcategory', 'error');
    }
  };

  // Auto-discover analysis
  const handleRunAutoDiscover = async () => {
    if (!discoverFolder.trim()) {
      notify('Please choose a folder to analyze.', 'error');
      return;
    }
    setIsDiscovering(true);
    setDiscoveredClusters([]);
    try {
      const resp = await httpApi.preview({
        source: discoverFolder.trim(),
        mode: 'autodiscover',
        detect_duplicates: true
      });

      // Group preview files into discovered clusters
      const groups: Record<string, any> = {};
      resp.files.forEach(f => {
        const key = f.category + ' / ' + f.subcategory;
        if (!groups[key]) {
          groups[key] = {
            category: f.category,
            subcategory: f.subcategory,
            confidence: f.confidence,
            files: []
          };
        }
        groups[key].files.push(f);
      });

      setDiscoveredClusters(Object.values(groups));
      notify(`Discovered ${Object.keys(groups).length} categories across ${resp.file_count} documents.`, 'success');
    } catch (err: any) {
      notify(err.message || 'Auto-discovery analysis failed', 'error');
    } finally {
      setIsDiscovering(false);
    }
  };

  // Save Settings
  const handleSaveSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await httpApi.saveSettings(settings);
      notify('Settings saved successfully.', 'success');
      await refreshAll();
    } catch (err: any) {
      notify(err.message || 'Failed to save settings', 'error');
    }
  };

  // Filtered preview files
  const filteredFiles = useMemo(() => {
    if (!previewData) return [];
    let list = previewData.files;
    if (previewTab === 'duplicates') {
      list = list.filter(f => f.duplicate);
    } else if (previewTab === 'selected') {
      list = list.filter(f => !f.excluded);
    }
    if (!previewFilter.trim()) return list;
    const q = previewFilter.toLowerCase();
    return list.filter(f =>
      f.old_name.toLowerCase().includes(q) ||
      f.target_folder.toLowerCase().includes(q) ||
      f.category.toLowerCase().includes(q) ||
      (f.subcategory && f.subcategory.toLowerCase().includes(q))
    );
  }, [previewData, previewFilter, previewTab]);

  // Total stats for dashboard
  const totalOrganized = useMemo(() => {
    return historyList.reduce((sum, h) => sum + (h.moved_count || 0), 0);
  }, [historyList]);

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-zinc-100 text-zinc-900 dark:bg-zinc-950 dark:text-zinc-100 font-sans">
      {/* Toast Notification */}
      {statusNotice && (
        <div
          className={`fixed bottom-5 right-5 z-50 flex items-center gap-2 rounded border px-4 py-2.5 text-xs font-medium shadow-md ${
            statusNotice.type === 'error'
              ? 'border-red-300 bg-red-50 text-red-900 dark:border-red-800 dark:bg-red-950 dark:text-red-200'
              : statusNotice.type === 'success'
              ? 'border-emerald-300 bg-emerald-50 text-emerald-900 dark:border-emerald-800 dark:bg-emerald-950 dark:text-emerald-200'
              : 'border-zinc-300 bg-white text-zinc-900 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-100'
          }`}
        >
          {statusNotice.type === 'error' ? (
            <AlertCircle size={15} className="text-red-600 dark:text-red-400" />
          ) : (
            <Check size={15} className="text-emerald-600 dark:text-emerald-400" />
          )}
          <span>{statusNotice.message}</span>
          <button onClick={() => setStatusNotice(null)} className="ml-2 text-zinc-400 hover:text-zinc-600">
            <X size={13} />
          </button>
        </div>
      )}

      {/* Main Sidebar */}
      <aside className="flex w-60 flex-col border-r border-zinc-200 bg-white dark:border-zinc-800 dark:bg-zinc-900 select-none">
        {/* Brand / App Title */}
        <div className="flex h-14 items-center gap-2.5 border-b border-zinc-200 px-4 dark:border-zinc-800">
          <div className="flex h-7 w-7 items-center justify-center rounded bg-zinc-900 text-white dark:bg-zinc-100 dark:text-zinc-900">
            <FolderTree size={16} />
          </div>
          <div>
            <div className="text-sm font-semibold tracking-tight text-zinc-900 dark:text-zinc-100">SortWise</div>
            <div className="text-[10px] text-zinc-500 dark:text-zinc-400">Offline File Organizer</div>
          </div>
        </div>

        {/* Navigation Items */}
        <nav className="flex-1 space-y-0.5 p-2 overflow-y-auto">
          {[
            { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
            { id: 'organize', label: 'Organize Files', icon: FolderTree },
            { id: 'subjects', label: 'Subject Mode', icon: Tags },
            { id: 'autodiscover', label: 'Auto-Discover', icon: Compass },
            { id: 'history', label: 'History & Undo', icon: History },
            { id: 'settings', label: 'Settings', icon: Settings }
          ].map(item => {
            const Icon = item.icon;
            const active = page === item.id;
            return (
              <button
                key={item.id}
                onClick={() => setPage(item.id as ActivePage)}
                className={`flex w-full items-center gap-2.5 rounded px-2.5 py-2 text-xs font-medium text-left transition-colors ${
                  active
                    ? 'bg-zinc-100 text-zinc-950 font-semibold dark:bg-zinc-800 dark:text-white'
                    : 'text-zinc-600 hover:bg-zinc-50 hover:text-zinc-900 dark:text-zinc-400 dark:hover:bg-zinc-800/50 dark:hover:text-zinc-200'
                }`}
              >
                <Icon size={16} className={active ? 'text-zinc-950 dark:text-white' : 'text-zinc-400 dark:text-zinc-500'} />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>

        {/* Local AI Engine Status in Sidebar */}
        <div className="border-t border-zinc-200 p-3 dark:border-zinc-800">
          <div className="rounded border border-zinc-200 bg-zinc-50 p-2.5 dark:border-zinc-800 dark:bg-zinc-900/60">
            <div className="flex items-center justify-between text-[11px] font-medium text-zinc-700 dark:text-zinc-300">
              <span className="flex items-center gap-1.5">
                <span
                  className={`inline-block h-2 w-2 rounded-full ${
                    ollamaStatus?.model_ready
                      ? 'bg-emerald-500'
                      : ollamaStatus?.running
                      ? 'bg-amber-500'
                      : 'bg-zinc-400'
                  }`}
                />
                Ollama Engine
              </span>
              <button
                onClick={() => setPage('settings')}
                className="text-[10px] text-zinc-400 hover:text-zinc-700 dark:hover:text-zinc-200"
                title="Configure"
              >
                Config
              </button>
            </div>
            <div className="mt-1 text-[11px] font-semibold text-zinc-900 dark:text-zinc-100 truncate">
              {ollamaStatus?.target_model || 'llama3.2:3b'}
            </div>
            <div className="mt-0.5 text-[10px] text-zinc-500 dark:text-zinc-400">
              {ollamaStatus?.model_ready
                ? 'Ready (Offline)'
                : ollamaStatus?.running
                ? 'Model not loaded'
                : 'Offline'}
            </div>
          </div>

          <div className="mt-2 flex items-center justify-between px-1 text-[10px] text-zinc-400">
            <span className="flex items-center gap-1">
              <ShieldCheck size={12} className="text-emerald-600" />
              100% Local Privacy
            </span>
            <span>v2.0</span>
          </div>
        </div>
      </aside>

      {/* Main Workspace Area */}
      <div className="flex flex-1 flex-col overflow-hidden">
        {/* Top Header Bar */}
        <header className="flex h-14 items-center justify-between border-b border-zinc-200 bg-white px-6 dark:border-zinc-800 dark:bg-zinc-900 select-none">
          <div className="flex items-center gap-3">
            <h1 className="text-sm font-semibold capitalize text-zinc-900 dark:text-zinc-100">
              {page === 'dashboard' && 'Application Dashboard'}
              {page === 'organize' && 'Organize Files'}
              {page === 'subjects' && 'Subject Mode Manager'}
              {page === 'autodiscover' && 'Auto-Discover Categories'}
              {page === 'history' && 'Sorting History & Undo'}
              {page === 'settings' && 'System Settings'}
            </h1>
          </div>

          {/* Header Action Items */}
          <div className="flex items-center gap-2 text-xs">
            {/* Backend connectivity indicator */}
            <div
              className={`flex items-center gap-1.5 rounded border px-2 py-1 text-[11px] font-medium ${
                backendConnected
                  ? 'border-zinc-200 bg-zinc-50 text-zinc-700 dark:border-zinc-800 dark:bg-zinc-800 dark:text-zinc-300'
                  : 'border-red-200 bg-red-50 text-red-700 dark:border-red-900 dark:bg-red-950 dark:text-red-300'
              }`}
            >
              <span
                className={`h-1.5 w-1.5 rounded-full ${backendConnected ? 'bg-emerald-500' : 'bg-red-500'}`}
              />
              {backendConnected ? 'Backend Connected' : 'Backend Disconnected'}
            </div>

            {/* Refresh button */}
            <button
              onClick={() => void refreshAll()}
              className="btn btn-ghost !p-1.5 text-zinc-500 hover:text-zinc-900 dark:hover:text-zinc-100"
              title="Refresh status"
            >
              <RefreshCw size={14} />
            </button>

            {/* Dark / Light Toggle */}
            <button
              onClick={() => setTheme(isDark ? 'light' : 'dark')}
              className="btn btn-ghost !p-1.5 text-zinc-500 hover:text-zinc-900 dark:hover:text-zinc-100"
              title="Toggle Theme"
            >
              {isDark ? <Sun size={14} /> : <Moon size={14} />}
            </button>
          </div>
        </header>

        {/* View Content Body */}
        <main className="flex-1 overflow-y-auto p-6">
          {/* Non-local Ollama warning banner for privacy */}
          {ollamaStatus && ollamaStatus.is_local === false && (
            <div className="mx-auto max-w-5xl mb-4 rounded border border-rose-300 bg-rose-50 p-3.5 text-rose-950 dark:border-rose-900 dark:bg-rose-950/60 dark:text-rose-200">
              <div className="flex items-start gap-2.5">
                <AlertCircle size={16} className="mt-0.5 text-rose-600 dark:text-rose-400 shrink-0" />
                <div>
                  <div className="text-xs font-bold">Privacy Warning: Non-Local Ollama Endpoint Configured</div>
                  <div className="mt-0.5 text-[11px] text-rose-800 dark:text-rose-300">
                    SortWise is currently directed to a non-local endpoint (<span className="font-mono font-semibold">{ollamaStatus.endpoint}</span>).
                    For complete document privacy and offline isolation, use a local loopback address like <span className="font-mono font-semibold">http://127.0.0.1:11434</span> in System Settings so no document contents ever leave this computer.
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* ===================== DASHBOARD VIEW ===================== */}
          {page === 'dashboard' && (
            <div className="mx-auto max-w-5xl space-y-6">
              {/* Ollama Alert if not ready */}
              {!ollamaStatus?.model_ready && (
                <div className="rounded border border-amber-300 bg-amber-50 p-4 text-amber-900 dark:border-amber-800 dark:bg-amber-950/50 dark:text-amber-200">
                  <div className="flex items-start gap-3">
                    <Info size={17} className="mt-0.5 text-amber-700 dark:text-amber-400 shrink-0" />
                    <div>
                      <div className="text-xs font-semibold">Local AI Engine Status Notice</div>
                      <div className="mt-0.5 text-xs text-amber-800 dark:text-amber-300">
                        {ollamaStatus?.status_message ||
                          "Ollama is offline. SortWise will use fast heuristic content matching until Ollama is started."}
                      </div>
                      <div className="mt-2 flex gap-2">
                        <button
                          onClick={() => setPage('settings')}
                          className="btn btn-soft !py-1 !px-2.5 !text-[11px]"
                        >
                          View Setup Instructions
                        </button>
                      </div>
                    </div>
                  </div>
                </div>
              )}

              {/* Stat Metric Cards */}
              <div className="grid grid-cols-4 gap-4">
                <div className="card p-4">
                  <div className="text-[11px] font-medium text-zinc-500 dark:text-zinc-400">Total Files Organized</div>
                  <div className="mt-2 text-2xl font-bold tracking-tight text-zinc-900 dark:text-zinc-100">{totalOrganized}</div>
                  <div className="mt-1 text-[11px] text-zinc-400">Across {historyList.length} completed sessions</div>
                </div>

                <div className="card p-4">
                  <div className="text-[11px] font-medium text-zinc-500 dark:text-zinc-400">Active Subjects</div>
                  <div className="mt-2 text-2xl font-bold tracking-tight text-zinc-900 dark:text-zinc-100">
                    {subjects.filter(s => s.is_active).length}
                  </div>
                  <div className="mt-1 text-[11px] text-zinc-400">{subjects.length} total defined subjects</div>
                </div>

                <div className="card p-4">
                  <div className="text-[11px] font-medium text-zinc-500 dark:text-zinc-400">AI Engine Status</div>
                  <div className="mt-2 flex items-center gap-2">
                    <span
                      className={`h-2.5 w-2.5 rounded-full ${
                        ollamaStatus?.model_ready ? 'bg-emerald-500' : 'bg-amber-500'
                      }`}
                    />
                    <span className="text-sm font-bold text-zinc-900 dark:text-zinc-100">
                      {ollamaStatus?.model_ready ? 'Ready (Local)' : 'Offline / Heuristics'}
                    </span>
                  </div>
                  <div className="mt-1 text-[11px] text-zinc-400 truncate">{ollamaStatus?.target_model || 'llama3.2:3b'}</div>
                </div>

                <div className="card p-4">
                  <div className="text-[11px] font-medium text-zinc-500 dark:text-zinc-400">Privacy Guarantee</div>
                  <div className="mt-2 text-sm font-bold text-emerald-600 dark:text-emerald-400 flex items-center gap-1.5">
                    <ShieldCheck size={16} /> 100% Offline
                  </div>
                  <div className="mt-1 text-[11px] text-zinc-400">Zero data sent to cloud APIs</div>
                </div>
              </div>

              {/* Quick Action Banner */}
              <div className="card flex items-center justify-between p-5 border-l-4 border-l-zinc-800 dark:border-l-zinc-200">
                <div>
                  <h2 className="text-sm font-bold text-zinc-900 dark:text-zinc-100">Ready to organize your files?</h2>
                  <p className="mt-0.5 text-xs text-zinc-500 dark:text-zinc-400">
                    Select a folder, scan contents, review the interactive preview, and safely organize into nested categories.
                  </p>
                </div>
                <button onClick={() => setPage('organize')} className="btn btn-primary">
                  <Play size={14} /> Start Organizing
                </button>
              </div>

              {/* Two Column Section: Recent Sessions & Subjects Overview */}
              <div className="grid grid-cols-2 gap-6">
                {/* Recent History */}
                <div className="card p-5">
                  <div className="flex items-center justify-between border-b border-zinc-200 pb-3 dark:border-zinc-800">
                    <div className="text-xs font-bold text-zinc-900 dark:text-zinc-100">Recent Sorting Activity</div>
                    <button
                      onClick={() => setPage('history')}
                      className="text-[11px] text-zinc-500 hover:text-zinc-900 dark:hover:text-zinc-200 flex items-center gap-1"
                    >
                      View all <ChevronRight size={12} />
                    </button>
                  </div>
                  <div className="mt-3 divide-y divide-zinc-100 dark:divide-zinc-800/60">
                    {historyList.slice(0, 5).map(item => (
                      <div key={item.session_id} className="py-2.5 flex items-center justify-between text-xs">
                        <div className="min-w-0 pr-3">
                          <div className="font-medium text-zinc-900 dark:text-zinc-100 truncate max-w-[260px]">
                            {item.source}
                          </div>
                          <div className="text-[10px] text-zinc-400">
                            {new Date(item.created_at).toLocaleString()} · {item.moved_count} files moved
                          </div>
                        </div>
                        <div className="flex items-center gap-2 shrink-0">
                          <span
                            className={`badge ${
                              item.status === 'completed'
                                ? 'bg-zinc-100 text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300'
                                : 'bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300'
                            }`}
                          >
                            {item.status}
                          </span>
                          {item.status === 'completed' && (
                            <button
                              onClick={() => void handleUndoSession(item.session_id)}
                              className="btn btn-ghost !py-1 !px-2 !text-[11px]"
                              title="Restore files to previous locations"
                            >
                              <Undo2 size={12} /> Undo
                            </button>
                          )}
                        </div>
                      </div>
                    ))}
                    {historyList.length === 0 && (
                      <div className="py-8 text-center text-xs text-zinc-400">No sorting sessions yet.</div>
                    )}
                  </div>
                </div>

                {/* Subjects Overview */}
                <div className="card p-5">
                  <div className="flex items-center justify-between border-b border-zinc-200 pb-3 dark:border-zinc-800">
                    <div className="text-xs font-bold text-zinc-900 dark:text-zinc-100">Classification Subjects</div>
                    <button
                      onClick={() => setPage('subjects')}
                      className="text-[11px] text-zinc-500 hover:text-zinc-900 dark:hover:text-zinc-200 flex items-center gap-1"
                    >
                      Manage <ChevronRight size={12} />
                    </button>
                  </div>
                  <div className="mt-3 space-y-3">
                    {subjects.slice(0, 5).map(s => (
                      <div key={s.id} className="rounded border border-zinc-200 p-2.5 dark:border-zinc-800">
                        <div className="flex items-center justify-between">
                          <span className="text-xs font-semibold text-zinc-900 dark:text-zinc-100">{s.name}</span>
                          <span className="text-[10px] text-zinc-400">{s.subcategories.length} subcategories</span>
                        </div>
                        <div className="mt-1.5 flex flex-wrap gap-1">
                          {s.subcategories.slice(0, 4).map(sub => (
                            <span
                              key={sub}
                              className="rounded bg-zinc-100 px-1.5 py-0.5 text-[10px] text-zinc-600 dark:bg-zinc-800 dark:text-zinc-400"
                            >
                              {sub}
                            </span>
                          ))}
                          {s.subcategories.length > 4 && (
                            <span className="text-[10px] text-zinc-400">+{s.subcategories.length - 4} more</span>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* ===================== ORGANIZE FILES VIEW ===================== */}
          {page === 'organize' && (
            <div className="mx-auto max-w-5xl space-y-6">
              {/* Configuration Panel */}
              <div className="card p-5 space-y-4">
                <div className="text-xs font-bold text-zinc-900 dark:text-zinc-100">Folder & Method Settings</div>

                {/* Source Folder Input */}
                <div className="grid grid-cols-[1fr_auto] gap-2">
                  <div>
                    <label className="block text-[11px] font-semibold text-zinc-700 dark:text-zinc-300 mb-1">
                      Source Folder (to organize)
                    </label>
                    <input
                      type="text"
                      className="field"
                      placeholder="e.g. C:\Users\YourName\Downloads"
                      value={sourceDir}
                      onChange={e => setSourceDir(e.target.value)}
                    />
                  </div>
                  <div className="flex items-end">
                    <button onClick={() => void pickFolder('source')} className="btn btn-soft">
                      <FolderOpen size={14} /> Browse
                    </button>
                  </div>
                </div>

                {/* Destination Option */}
                <div>
                  <label className="flex items-center gap-2 text-xs font-medium text-zinc-700 dark:text-zinc-300 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={useCustomDest}
                      onChange={e => setUseCustomDest(e.target.checked)}
                      className="h-3.5 w-3.5 rounded border-zinc-300"
                    />
                    Organize into a separate destination folder (leave unchecked to organize in-place)
                  </label>
                  {useCustomDest && (
                    <div className="mt-2 grid grid-cols-[1fr_auto] gap-2">
                      <input
                        type="text"
                        className="field"
                        placeholder="e.g. C:\Users\YourName\Documents\Organized Files"
                        value={destDir}
                        onChange={e => setDestDir(e.target.value)}
                      />
                      <button onClick={() => void pickFolder('dest')} className="btn btn-soft">
                        <FolderOpen size={14} /> Browse
                      </button>
                    </div>
                  )}
                </div>

                {/* Classification Mode Selector */}
                <div>
                  <label className="block text-[11px] font-semibold text-zinc-700 dark:text-zinc-300 mb-1.5">
                    Organization Mode
                  </label>
                  <div className="grid grid-cols-3 gap-3">
                    {[
                      {
                        id: 'subject',
                        title: 'Subject Mode',
                        desc: 'AI document understanding using configured subjects'
                      },
                      {
                        id: 'autodiscover',
                        title: 'Auto-Discover Mode',
                        desc: 'TF-IDF clustering and automatic category discovery'
                      },
                      {
                        id: 'type',
                        title: 'By File Type',
                        desc: 'Organize by document format (PDF, Word, Code, Images)'
                      }
                    ].map(m => (
                      <button
                        key={m.id}
                        type="button"
                        onClick={() => setOrganizeMode(m.id as any)}
                        className={`rounded border p-3 text-left transition-colors ${
                          organizeMode === m.id
                            ? 'border-zinc-900 bg-zinc-50 dark:border-zinc-100 dark:bg-zinc-800/80 font-semibold text-zinc-900 dark:text-white'
                            : 'border-zinc-200 bg-white hover:bg-zinc-50 dark:border-zinc-800 dark:bg-zinc-900 dark:hover:bg-zinc-800/40 text-zinc-600 dark:text-zinc-400'
                        }`}
                      >
                        <div className="text-xs font-semibold">{m.title}</div>
                        <div className="mt-1 text-[11px] text-zinc-500 dark:text-zinc-400">{m.desc}</div>
                      </button>
                    ))}
                  </div>
                </div>

                {/* Secondary Toggles */}
                <div className="grid grid-cols-2 gap-4 pt-1">
                  <div>
                    <label className="block text-[11px] font-semibold text-zinc-700 dark:text-zinc-300 mb-1">
                      Exclude File Extensions (comma separated)
                    </label>
                    <input
                      type="text"
                      className="field"
                      value={excludedExts}
                      onChange={e => setExcludedExts(e.target.value)}
                      placeholder="tmp, log, bak"
                    />
                  </div>
                  <div className="flex flex-col justify-center space-y-2 pt-3">
                    <label className="flex items-center gap-2 text-xs text-zinc-700 dark:text-zinc-300 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={detectDupes}
                        onChange={e => setDetectDupes(e.target.checked)}
                        className="h-3.5 w-3.5 rounded border-zinc-300"
                      />
                      Detect exact duplicate files (SHA-256)
                    </label>
                  </div>
                </div>

                {/* Scan Button */}
                <div className="flex justify-end pt-2">
                  <button
                    disabled={isScanning || !sourceDir.trim()}
                    onClick={() => void handleScanPreview()}
                    className="btn btn-primary"
                  >
                    {isScanning ? (
                      <>
                        <RefreshCw size={14} className="animate-spin" /> Scanning & Classifying Documents...
                      </>
                    ) : (
                      <>
                        <FolderTree size={14} /> Scan & Generate Preview
                      </>
                    )}
                  </button>
                </div>
              </div>

              {/* Preview Table */}
              {previewData && (
                <div className="card overflow-hidden">
                  {/* Preview Metrics Header */}
                  <div className="flex flex-col gap-3 border-b border-zinc-200 bg-zinc-50 px-5 py-3.5 dark:border-zinc-800 dark:bg-zinc-900/60">
                    <div className="flex items-center justify-between">
                      <div>
                        <div className="text-xs font-bold text-zinc-900 dark:text-zinc-100">
                          Proposed Organization Preview
                        </div>
                        <div className="text-[11px] text-zinc-500 dark:text-zinc-400">
                          {previewData.files.filter(f => !f.excluded).length} of {previewData.files.length} files selected ·{' '}
                          {new Set(previewData.files.filter(f => !f.excluded).map(f => f.target_folder)).size} destination folders
                          {previewData.files.filter(f => f.duplicate).length > 0 && (
                            <span className="ml-2 font-medium text-amber-600 dark:text-amber-400">
                              · {previewData.files.filter(f => f.duplicate).length} duplicate copies detected
                            </span>
                          )}
                        </div>
                      </div>

                      <div className="flex items-center gap-3">
                        {previewData.files.some(f => f.duplicate) && (
                          <button
                            type="button"
                            onClick={handleExcludeDuplicates}
                            className="btn btn-soft !py-1 !px-2.5 !text-xs text-amber-700 dark:text-amber-300 border-amber-300 dark:border-amber-800 hover:bg-amber-100/50"
                            title="Keep only the first copy of each duplicate and exclude all others"
                          >
                            Exclude Duplicate Copies
                          </button>
                        )}

                        <div className="relative">
                          <Search size={13} className="absolute left-2.5 top-2.5 text-zinc-400" />
                          <input
                            type="text"
                            className="field !py-1 !pl-8 !text-xs !w-44"
                            placeholder="Filter files..."
                            value={previewFilter}
                            onChange={e => setPreviewFilter(e.target.value)}
                          />
                        </div>

                        <button
                          onClick={() => setShowConfirmModal(true)}
                          disabled={previewData.files.filter(f => !f.excluded).length === 0}
                          className="btn btn-primary !py-1.5"
                        >
                          <Check size={14} /> Confirm & Apply Changes
                        </button>
                      </div>
                    </div>

                    {/* Filter Tabs */}
                    <div className="flex items-center gap-2 border-t border-zinc-200/60 pt-2 dark:border-zinc-800/60 text-xs">
                      {(
                        [
                          { id: 'all', label: `All Files (${previewData.files.length})` },
                          { id: 'selected', label: `Selected (${previewData.files.filter(f => !f.excluded).length})` },
                          { id: 'duplicates', label: `Duplicates (${previewData.files.filter(f => f.duplicate).length})` }
                        ] as const
                      ).map(t => (
                        <button
                          key={t.id}
                          type="button"
                          onClick={() => setPreviewTab(t.id)}
                          className={`rounded px-2.5 py-1 text-[11px] font-medium transition-colors ${
                            previewTab === t.id
                              ? 'bg-zinc-900 text-white dark:bg-zinc-100 dark:text-zinc-900 font-semibold'
                              : 'bg-zinc-200/60 text-zinc-600 hover:bg-zinc-200 dark:bg-zinc-800 dark:text-zinc-400 dark:hover:bg-zinc-700'
                          }`}
                        >
                          {t.label}
                        </button>
                      ))}
                    </div>
                  </div>

                  {/* Preview File Table */}
                  <div className="max-h-[500px] overflow-auto">
                    <table className="w-full text-left text-xs border-collapse">
                      <thead className="sticky top-0 bg-zinc-100 dark:bg-zinc-800 text-[10px] font-bold uppercase tracking-wider text-zinc-500 dark:text-zinc-400 z-10">
                        <tr>
                          <th className="p-3 w-11 text-center">
                            <input
                              type="checkbox"
                              checked={previewData.files.length > 0 && previewData.files.every(f => !f.excluded)}
                              onChange={e => {
                                const checked = e.target.checked;
                                setPreviewData({
                                  ...previewData,
                                  files: previewData.files.map(f => ({ ...f, excluded: !checked }))
                                });
                              }}
                            />
                          </th>
                          <th className="p-3 w-[28%]">File Name</th>
                          <th className="p-3 w-[20%]">Category / Subject</th>
                          <th className="p-3 w-[28%]">Target Folder</th>
                          <th className="p-3 w-[13%]">Duplicate Status</th>
                          <th className="p-3 w-24 text-right">Actions</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-zinc-100 dark:divide-zinc-800/60 font-mono text-[12px]">
                        {filteredFiles.map(file => {
                          const Icon = getFileIcon(file.old_name.slice(file.old_name.lastIndexOf('.')));
                          const isEditing = editingFilePath === file.relative_path;
                          return (
                            <tr
                              key={file.relative_path}
                              className={`hover:bg-zinc-50/70 dark:hover:bg-zinc-800/40 transition-colors ${
                                file.excluded ? 'opacity-40 line-through' : ''
                              } ${file.duplicate ? 'bg-amber-50/30 dark:bg-amber-950/20' : ''}`}
                            >
                              <td className="p-3 w-11 text-center align-middle">
                                <input
                                  type="checkbox"
                                  checked={!file.excluded}
                                  onChange={e => {
                                    const updated = previewData.files.map(f =>
                                      f.relative_path === file.relative_path
                                        ? { ...f, excluded: !e.target.checked }
                                        : f
                                    );
                                    setPreviewData({ ...previewData, files: updated });
                                  }}
                                />
                              </td>

                              <td className="p-3 font-sans align-middle">
                                <div className="flex items-center gap-2">
                                  <Icon size={16} className="text-zinc-500 shrink-0" />
                                  <div className="min-w-0 max-w-[260px] truncate font-medium text-zinc-900 dark:text-zinc-100">
                                    {file.new_name && file.new_name !== file.old_name ? (
                                      <div>
                                        <div className="text-zinc-900 dark:text-zinc-100 truncate">{file.new_name}</div>
                                        <div className="text-[10px] text-zinc-400 truncate">Orig: {file.old_name}</div>
                                      </div>
                                    ) : (
                                      file.old_name
                                    )}
                                  </div>
                                </div>
                                <div className="text-[10px] text-zinc-400 font-sans mt-0.5">
                                  {formatBytes(file.size)}
                                </div>
                              </td>

                              <td className="p-3 font-sans align-middle">
                                {isEditing ? (
                                  <div className="space-y-1">
                                    <input
                                      type="text"
                                      className="field !py-0.5 !text-xs !w-32"
                                      value={editCategory}
                                      onChange={e => setEditCategory(e.target.value)}
                                      placeholder="Category"
                                    />
                                    <input
                                      type="text"
                                      className="field !py-0.5 !text-xs !w-32"
                                      value={editSubcategory}
                                      onChange={e => setEditSubcategory(e.target.value)}
                                      placeholder="Subcategory"
                                    />
                                  </div>
                                ) : (
                                  <div>
                                    <div className="font-medium text-zinc-800 dark:text-zinc-200">{file.category}</div>
                                    {file.subcategory && file.subcategory !== 'General' && (
                                      <div className="text-[10px] text-zinc-400">{file.subcategory}</div>
                                    )}
                                  </div>
                                )}
                              </td>

                              <td className="p-3 align-middle">
                                {isEditing ? (
                                  <div className="space-y-1">
                                    <input
                                      type="text"
                                      className="field !py-1 !text-xs !w-52"
                                      value={editTargetFolder}
                                      onChange={e => setEditTargetFolder(e.target.value)}
                                      placeholder="Target folder path"
                                    />
                                    <input
                                      type="text"
                                      className="field !py-0.5 !text-xs !w-52"
                                      value={editNewName}
                                      onChange={e => setEditNewName(e.target.value)}
                                      placeholder="New filename (optional)"
                                    />
                                  </div>
                                ) : (
                                  <div className="flex items-center gap-1 text-zinc-700 dark:text-zinc-300">
                                    <span className="truncate max-w-[280px]" title={file.target_folder}>{file.target_folder}</span>
                                  </div>
                                )}
                              </td>

                              <td className="p-3 font-sans align-middle">
                                {file.duplicate ? (
                                  <div>
                                    <span className="badge bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300">
                                      Duplicate
                                    </span>
                                    {file.duplicate_of && (
                                      <div className="text-[9px] text-amber-700 dark:text-amber-400 truncate max-w-[140px]" title={file.duplicate_of}>
                                        Match: {file.duplicate_of.split('/').pop()}
                                      </div>
                                    )}
                                  </div>
                                ) : (
                                  <span className="text-zinc-400 text-[11px]">Ready</span>
                                )}
                              </td>

                              <td className="p-3 w-24 text-right font-sans align-middle">
                                {isEditing ? (
                                  <div className="flex items-center justify-end gap-1">
                                    <button
                                      type="button"
                                      onClick={() => {
                                        const updated = previewData.files.map(f => {
                                          if (f.relative_path === editingFilePath) {
                                            return {
                                              ...f,
                                              target_folder: editTargetFolder.trim() || f.target_folder,
                                              new_name: editNewName.trim() || f.new_name,
                                              category: editCategory.trim() || f.category,
                                              subcategory: editSubcategory.trim() || f.subcategory
                                            };
                                          }
                                          return f;
                                        });
                                        setPreviewData({ ...previewData, files: updated });
                                        setEditingFilePath(null);
                                      }}
                                      className="btn btn-primary !py-0.5 !px-1.5"
                                      title="Save edits"
                                    >
                                      <Check size={12} />
                                    </button>
                                    <button
                                      type="button"
                                      onClick={() => setEditingFilePath(null)}
                                      className="btn btn-ghost !py-0.5 !px-1.5"
                                      title="Cancel"
                                    >
                                      <X size={12} />
                                    </button>
                                  </div>
                                ) : (
                                  <div className="flex items-center justify-end gap-2">
                                    <button
                                      type="button"
                                      onClick={() => {
                                        setEditingFilePath(file.relative_path);
                                        setEditTargetFolder(file.target_folder);
                                        setEditNewName(file.new_name || file.old_name);
                                        setEditCategory(file.category);
                                        setEditSubcategory(file.subcategory || '');
                                      }}
                                      className="text-zinc-400 hover:text-zinc-700 dark:hover:text-zinc-200"
                                      title="Edit classification & target"
                                    >
                                      <Edit2 size={12} />
                                    </button>
                                    <button
                                      type="button"
                                      onClick={() => {
                                        const updated = previewData.files.map(f =>
                                          f.relative_path === file.relative_path
                                            ? { ...f, excluded: !f.excluded }
                                            : f
                                        );
                                        setPreviewData({ ...previewData, files: updated });
                                      }}
                                      className="text-[11px] text-zinc-500 hover:text-zinc-800 dark:hover:text-zinc-200"
                                    >
                                      {file.excluded ? 'Include' : 'Exclude'}
                                    </button>
                                  </div>
                                )}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>

                  {/* Preview Footer */}
                  <div className="flex items-center justify-between border-t border-zinc-200 bg-zinc-50 px-5 py-3 dark:border-zinc-800 dark:bg-zinc-900/60 text-xs text-zinc-500">
                    <div>Destination base: <span className="font-mono text-zinc-800 dark:text-zinc-200">{previewData.destination}</span></div>
                    <div>Safe movement: No existing files will be overwritten or deleted.</div>
                  </div>
                </div>
              )}

              {/* Confirmation Modal */}
              {showConfirmModal && previewData && (
                <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-sm p-4">
                  <div className="card w-full max-w-md p-6 space-y-4 shadow-xl">
                    <div className="flex items-center gap-3">
                      <div className="flex h-10 w-10 items-center justify-center rounded bg-zinc-100 dark:bg-zinc-800">
                        <FolderTree size={20} className="text-zinc-800 dark:text-zinc-200" />
                      </div>
                      <div>
                        <h3 className="text-sm font-bold text-zinc-900 dark:text-zinc-100">
                          Confirm File Organization
                        </h3>
                        <p className="text-xs text-zinc-500">
                          Review details before moving files on disk
                        </p>
                      </div>
                    </div>

                    <div className="rounded border border-zinc-200 bg-zinc-50 p-3 text-xs space-y-2 dark:border-zinc-800 dark:bg-zinc-900">
                      <div className="flex justify-between">
                        <span className="text-zinc-500">Files to organize:</span>
                        <span className="font-semibold">{previewData.files.filter(f => !f.excluded).length}</span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-zinc-500">Target directories:</span>
                        <span className="font-semibold">
                          {new Set(previewData.files.filter(f => !f.excluded).map(f => f.target_folder)).size}
                        </span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-zinc-500">Destination base:</span>
                        <span className="font-semibold truncate max-w-[200px]">{previewData.destination}</span>
                      </div>
                    </div>

                    <p className="text-[11px] text-zinc-500 leading-relaxed">
                      Files will be safely moved into categorized folders. All movements are recorded in SQLite and can be reverted from the History screen at any time.
                    </p>

                    <div className="flex justify-end gap-2 pt-2">
                      <button
                        onClick={() => setShowConfirmModal(false)}
                        className="btn btn-ghost"
                        disabled={isApplying}
                      >
                        Cancel
                      </button>
                      <button
                        onClick={() => void handleApplyMoves()}
                        className="btn btn-primary"
                        disabled={isApplying}
                      >
                        {isApplying ? (
                          <>
                            <RefreshCw size={13} className="animate-spin" /> Moving Files...
                          </>
                        ) : (
                          'Execute & Organize'
                        )}
                      </button>
                    </div>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* ===================== SUBJECT MODE VIEW ===================== */}
          {page === 'subjects' && (
            <div className="mx-auto max-w-5xl space-y-6">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-sm font-bold text-zinc-900 dark:text-zinc-100">Custom Subjects & Categories</h2>
                  <p className="mt-0.5 text-xs text-zinc-500 dark:text-zinc-400">
                    Configure the categories and subcategories used by the local AI engine to classify your documents.
                  </p>
                </div>
                <button onClick={() => setShowAddSubjModal(true)} className="btn btn-primary">
                  <Plus size={14} /> Add Subject
                </button>
              </div>

              {/* Subject Cards Grid */}
              <div className="grid grid-cols-2 gap-4">
                {subjects.map(subj => (
                  <div key={subj.id} className="card p-4 space-y-3">
                    <div className="flex items-center justify-between border-b border-zinc-200 pb-2.5 dark:border-zinc-800">
                      <div className="flex items-center gap-2">
                        <input
                          type="checkbox"
                          checked={subj.is_active}
                          onChange={() => void handleToggleSubject(subj)}
                          className="h-3.5 w-3.5 rounded border-zinc-300"
                          title="Enable/disable for AI classification"
                        />
                        <span className="text-xs font-bold text-zinc-900 dark:text-zinc-100">{subj.name}</span>
                        <button
                          type="button"
                          onClick={() => void handleRenameSubject(subj)}
                          className="text-zinc-400 hover:text-zinc-700 dark:hover:text-zinc-200"
                          title="Rename subject"
                        >
                          <Edit2 size={11} />
                        </button>
                      </div>
                      <button
                        onClick={() => void handleDeleteSubject(subj.id)}
                        className="btn btn-ghost !p-1 text-zinc-400 hover:text-red-600 dark:hover:text-red-400"
                        title="Delete subject"
                      >
                        <Trash2 size={13} />
                      </button>
                    </div>

                    {/* Subcategories */}
                    <div>
                      <div className="text-[10px] font-semibold uppercase tracking-wider text-zinc-400 mb-1.5">
                        Subcategories ({subj.subcategories.length})
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        {subj.subcategories.map(subcat => (
                          <span
                            key={subcat}
                            className="inline-flex items-center gap-1.5 rounded bg-zinc-100 px-2 py-0.5 text-xs text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300"
                          >
                            <span>{subcat}</span>
                            <button
                              type="button"
                              onClick={() => void handleRenameSubcat(subj, subcat)}
                              className="text-zinc-400 hover:text-zinc-600 dark:hover:text-zinc-200"
                              title="Rename subcategory"
                            >
                              <Edit2 size={9} />
                            </button>
                            <button
                              onClick={() => void handleRemoveSubcat(subj, subcat)}
                              className="text-zinc-400 hover:text-zinc-600 dark:hover:text-zinc-200"
                              title="Remove subcategory"
                            >
                              <X size={10} />
                            </button>
                          </span>
                        ))}
                      </div>
                    </div>

                    {/* Add subcategory input */}
                    <div className="pt-1">
                      <input
                        type="text"
                        className="field !py-1 !text-xs"
                        placeholder="Add subcategory and press Enter..."
                        onKeyDown={e => {
                          if (e.key === 'Enter') {
                            const val = (e.target as HTMLInputElement).value;
                            if (val) {
                              void handleAddSubcat(subj, val);
                              (e.target as HTMLInputElement).value = '';
                            }
                          }
                        }}
                      />
                    </div>
                  </div>
                ))}
              </div>

              {/* Add Subject Modal */}
              {showAddSubjModal && (
                <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-sm p-4">
                  <form onSubmit={handleCreateSubject} className="card w-full max-w-md p-6 space-y-4 shadow-xl">
                    <div className="flex items-center justify-between">
                      <h3 className="text-sm font-bold text-zinc-900 dark:text-zinc-100">Add New Subject</h3>
                      <button
                        type="button"
                        onClick={() => setShowAddSubjModal(false)}
                        className="text-zinc-400 hover:text-zinc-600"
                      >
                        <X size={15} />
                      </button>
                    </div>

                    <div>
                      <label className="block text-xs font-semibold text-zinc-700 dark:text-zinc-300 mb-1">
                        Subject Name
                      </label>
                      <input
                        type="text"
                        className="field"
                        placeholder="e.g. Mechanical Engineering"
                        value={newSubjName}
                        onChange={e => setNewSubjName(e.target.value)}
                        required
                        autoFocus
                      />
                    </div>

                    <div>
                      <label className="block text-xs font-semibold text-zinc-700 dark:text-zinc-300 mb-1">
                        Initial Subcategories (comma-separated)
                      </label>
                      <input
                        type="text"
                        className="field"
                        placeholder="e.g. Thermodynamics, CAD Designs, Materials"
                        value={newSubjCats}
                        onChange={e => setNewSubjCats(e.target.value)}
                      />
                    </div>

                    <div className="flex justify-end gap-2 pt-2">
                      <button type="button" onClick={() => setShowAddSubjModal(false)} className="btn btn-ghost">
                        Cancel
                      </button>
                      <button type="submit" className="btn btn-primary">
                        Save Subject
                      </button>
                    </div>
                  </form>
                </div>
              )}
            </div>
          )}

          {/* ===================== AUTO-DISCOVER VIEW ===================== */}
          {page === 'autodiscover' && (
            <div className="mx-auto max-w-5xl space-y-6">
              <div className="card p-5 space-y-4">
                <div>
                  <h2 className="text-sm font-bold text-zinc-900 dark:text-zinc-100">Automatic Category Discovery</h2>
                  <p className="mt-0.5 text-xs text-zinc-500 dark:text-zinc-400">
                    Analyze unstructured folders without forcing them into predefined subjects. SortWise clusters related documents using TF-IDF and uses Ollama to synthesize meaningful category names.
                  </p>
                </div>

                <div className="grid grid-cols-[1fr_auto] gap-2">
                  <input
                    type="text"
                    className="field"
                    placeholder="Folder path to analyze..."
                    value={discoverFolder}
                    onChange={e => setDiscoverFolder(e.target.value)}
                  />
                  <button onClick={() => void pickFolder('discover')} className="btn btn-soft">
                    <FolderOpen size={14} /> Browse
                  </button>
                </div>

                <div className="flex justify-end">
                  <button
                    onClick={() => void handleRunAutoDiscover()}
                    disabled={isDiscovering || !discoverFolder.trim()}
                    className="btn btn-primary"
                  >
                    {isDiscovering ? (
                      <>
                        <RefreshCw size={14} className="animate-spin" /> Analyzing Documents & Clusters...
                      </>
                    ) : (
                      <>
                        <Compass size={14} /> Analyze & Discover Categories
                      </>
                    )}
                  </button>
                </div>
              </div>

              {/* Discovered Clusters Grid */}
              {discoveredClusters.length > 0 && (
                <div className="space-y-4">
                  <div className="flex items-center justify-between">
                    <div className="text-xs font-bold text-zinc-900 dark:text-zinc-100">
                      Discovered Categories ({discoveredClusters.length})
                    </div>
                    <button
                      onClick={() => {
                        setSourceDir(discoverFolder);
                        setOrganizeMode('autodiscover');
                        setPage('organize');
                        const clusters = discoveredClusters.map(c => ({
                          category: c.category,
                          subcategory: c.subcategory || '',
                          keywords: []
                        }));
                        void handleScanPreview('autodiscover', discoverFolder, clusters);
                      }}
                      className="btn btn-primary !py-1 !text-xs"
                    >
                      Organize with this structure <ChevronRight size={13} />
                    </button>
                  </div>

                  <div className="grid grid-cols-2 gap-4">
                    {discoveredClusters.map((cluster, idx) => (
                      <div key={idx} className="card p-4 space-y-2">
                        <div className="flex items-center justify-between border-b border-zinc-200 pb-2 dark:border-zinc-800">
                          <div className="text-xs font-bold text-zinc-900 dark:text-zinc-100">
                            {cluster.category} {cluster.subcategory && `› ${cluster.subcategory}`}
                          </div>
                          <span className="badge bg-zinc-100 text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300">
                            {cluster.files.length} documents
                          </span>
                        </div>

                        <div className="text-[11px] text-zinc-400">Sample Documents:</div>
                        <ul className="text-xs space-y-1 font-mono text-zinc-700 dark:text-zinc-300">
                          {cluster.files.slice(0, 4).map((f: any, fIdx: number) => (
                            <li key={fIdx} className="truncate max-w-[360px]">
                              • {f.old_name}
                            </li>
                          ))}
                          {cluster.files.length > 4 && (
                            <li className="text-[11px] text-zinc-400 font-sans">
                              +{cluster.files.length - 4} more files
                            </li>
                          )}
                        </ul>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          {/* ===================== HISTORY VIEW ===================== */}
          {page === 'history' && (
            <div className="mx-auto max-w-5xl space-y-6">
              <div>
                <h2 className="text-sm font-bold text-zinc-900 dark:text-zinc-100">Sorting History & Undo</h2>
                <p className="mt-0.5 text-xs text-zinc-500 dark:text-zinc-400">
                  All file organization sessions are recorded in a local SQLite database. Revert any past operation safely without data loss.
                </p>
              </div>

              <div className="card overflow-hidden">
                <table className="w-full text-left text-xs">
                  <thead className="bg-zinc-100 dark:bg-zinc-800 text-[10px] font-bold uppercase tracking-wider text-zinc-500 dark:text-zinc-400">
                    <tr>
                      <th className="p-3">Session Date</th>
                      <th className="p-3">Source Directory</th>
                      <th className="p-3">Files Moved</th>
                      <th className="p-3">Mode</th>
                      <th className="p-3">Status</th>
                      <th className="p-3 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-zinc-100 dark:divide-zinc-800/60">
                    {historyList.map(h => (
                      <tr key={h.session_id} className="hover:bg-zinc-50 dark:hover:bg-zinc-800/40">
                        <td className="p-3 text-zinc-900 dark:text-zinc-100 font-medium">
                          {new Date(h.created_at).toLocaleString()}
                        </td>
                        <td className="p-3 font-mono text-zinc-600 dark:text-zinc-400 max-w-[240px] truncate">
                          {h.source}
                        </td>
                        <td className="p-3 font-semibold">{h.moved_count}</td>
                        <td className="p-3 uppercase text-[10px] text-zinc-500">{h.mode}</td>
                        <td className="p-3">
                          <span
                            className={`badge ${
                              h.status === 'completed'
                                ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300'
                                : 'bg-zinc-100 text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300'
                            }`}
                          >
                            {h.status}
                          </span>
                        </td>
                        <td className="p-3 text-right space-x-2">
                          <button
                            onClick={async () => {
                              try {
                                const details = await httpApi.getHistoryDetail(h.session_id);
                                setSelectedSessionMoves({ id: h.session_id, moves: details.moves });
                              } catch {
                                notify('Could not load session details', 'error');
                              }
                            }}
                            className="btn btn-ghost !py-1 !px-2 !text-[11px]"
                          >
                            View Moves
                          </button>
                          {h.status === 'completed' && (
                            <button
                              onClick={() => void handleUndoSession(h.session_id)}
                              className="btn btn-soft !py-1 !px-2 !text-[11px]"
                            >
                              <Undo2 size={12} /> Undo
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                    {historyList.length === 0 && (
                      <tr>
                        <td colSpan={6} className="p-8 text-center text-xs text-zinc-400">
                          No sorting history recorded yet.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>

              {/* View Moves Drawer / Modal */}
              {selectedSessionMoves && (
                <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-sm p-4">
                  <div className="card w-full max-w-2xl p-6 space-y-4 shadow-xl max-h-[80vh] flex flex-col">
                    <div className="flex items-center justify-between border-b border-zinc-200 pb-3 dark:border-zinc-800">
                      <div>
                        <h3 className="text-sm font-bold text-zinc-900 dark:text-zinc-100">
                          Session Move Log ({selectedSessionMoves.moves.length} files)
                        </h3>
                        <div className="text-[10px] font-mono text-zinc-400">
                          {selectedSessionMoves.id}
                        </div>
                      </div>
                      <button
                        onClick={() => setSelectedSessionMoves(null)}
                        className="text-zinc-400 hover:text-zinc-600"
                      >
                        <X size={15} />
                      </button>
                    </div>

                    <div className="flex-1 overflow-auto divide-y divide-zinc-100 dark:divide-zinc-800/60 font-mono text-xs">
                      {selectedSessionMoves.moves.map(m => (
                        <div key={m.id} className="py-2 space-y-1">
                          <div className="text-zinc-400 text-[10px] truncate">From: {m.original_path}</div>
                          <div className="text-zinc-900 dark:text-zinc-100 font-medium truncate">To: {m.new_path}</div>
                        </div>
                      ))}
                    </div>

                    <div className="flex justify-end pt-2 border-t border-zinc-200 dark:border-zinc-800">
                      <button onClick={() => setSelectedSessionMoves(null)} className="btn btn-ghost">
                        Close
                      </button>
                    </div>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* ===================== SETTINGS VIEW ===================== */}
          {page === 'settings' && (
            <div className="mx-auto max-w-4xl space-y-6">
              <div>
                <h2 className="text-sm font-bold text-zinc-900 dark:text-zinc-100">System Configuration</h2>
                <p className="mt-0.5 text-xs text-zinc-500 dark:text-zinc-400">
                  Manage local AI settings, endpoint configurations, and folder defaults.
                </p>
              </div>

              {/* Ollama Diagnostics Card */}
              <div className="card p-5 space-y-4">
                <div className="flex items-center justify-between border-b border-zinc-200 pb-3 dark:border-zinc-800">
                  <div className="text-xs font-bold text-zinc-900 dark:text-zinc-100">Local Ollama AI Engine</div>
                  <span
                    className={`badge ${
                      ollamaStatus?.model_ready
                        ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300'
                        : ollamaStatus?.running
                        ? 'bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300'
                        : 'bg-zinc-100 text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300'
                    }`}
                  >
                    {ollamaStatus?.model_ready
                      ? 'Ready'
                      : ollamaStatus?.running
                      ? 'Model missing'
                      : 'Not running'}
                  </span>
                </div>

                <div className="text-xs text-zinc-600 dark:text-zinc-400">
                  {ollamaStatus?.status_message}
                </div>

                <div className="grid grid-cols-2 gap-4">
                  <div>
                    <label className="block text-[11px] font-semibold text-zinc-700 dark:text-zinc-300 mb-1">
                      Ollama API Endpoint URL
                    </label>
                    <input
                      type="text"
                      className="field"
                      value={settings.ollama_url || 'http://127.0.0.1:11434'}
                      onChange={e => setSettings({ ...settings, ollama_url: e.target.value })}
                    />
                  </div>

                  <div>
                    <label className="block text-[11px] font-semibold text-zinc-700 dark:text-zinc-300 mb-1">
                      Configured Model Name
                    </label>
                    <input
                      type="text"
                      className="field"
                      value={settings.ollama_model || 'llama3.2:3b'}
                      onChange={e => setSettings({ ...settings, ollama_model: e.target.value })}
                    />
                  </div>
                </div>

                {/* Available models list if detected */}
                {ollamaStatus?.available_models && ollamaStatus.available_models.length > 0 && (
                  <div>
                    <div className="text-[11px] font-semibold text-zinc-500 mb-1">Available Local Models:</div>
                    <div className="flex flex-wrap gap-1.5">
                      {ollamaStatus.available_models.map(m => (
                        <button
                          key={m}
                          type="button"
                          onClick={() => setSettings({ ...settings, ollama_model: m })}
                          className={`rounded px-2 py-0.5 text-xs font-mono border ${
                            settings.ollama_model === m
                              ? 'border-zinc-900 bg-zinc-900 text-white dark:border-zinc-100 dark:bg-zinc-100 dark:text-zinc-900'
                              : 'border-zinc-200 bg-zinc-50 text-zinc-700 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-300 hover:bg-zinc-100'
                          }`}
                        >
                          {m}
                        </button>
                      ))}
                    </div>
                  </div>
                )}

                {/* Quick Setup Instructions */}
                <div className="rounded border border-zinc-200 bg-zinc-50 p-3 text-xs dark:border-zinc-800 dark:bg-zinc-900/60 font-mono text-[11px] space-y-1">
                  <div className="font-sans font-semibold text-zinc-700 dark:text-zinc-300 mb-1">
                    How to setup Ollama for offline use:
                  </div>
                  <div>1. Download & install Ollama: https://ollama.com</div>
                  <div>2. Open terminal and run: <span className="font-bold text-zinc-900 dark:text-zinc-100">ollama pull llama3.2:3b</span></div>
                  <div>3. Start Ollama service: <span className="font-bold text-zinc-900 dark:text-zinc-100">ollama serve</span></div>
                </div>
              </div>

              {/* Default Directories Card */}
              <div className="card p-5 space-y-4">
                <div className="text-xs font-bold text-zinc-900 dark:text-zinc-100">Default Directories</div>

                <div>
                  <label className="block text-[11px] font-semibold text-zinc-700 dark:text-zinc-300 mb-1">
                    Default Source Directory
                  </label>
                  <input
                    type="text"
                    className="field"
                    value={settings.default_source || ''}
                    onChange={e => setSettings({ ...settings, default_source: e.target.value })}
                  />
                </div>

                <div>
                  <label className="block text-[11px] font-semibold text-zinc-700 dark:text-zinc-300 mb-1">
                    Default Destination Directory
                  </label>
                  <input
                    type="text"
                    className="field"
                    value={settings.default_destination || ''}
                    onChange={e => setSettings({ ...settings, default_destination: e.target.value })}
                  />
                </div>
              </div>

              {/* Appearance & Save */}
              <div className="card p-5 space-y-4">
                <div className="text-xs font-bold text-zinc-900 dark:text-zinc-100">Appearance Theme</div>

                <div className="flex gap-3">
                  {(['light', 'dark', 'system'] as const).map(t => (
                    <button
                      key={t}
                      type="button"
                      onClick={() => setTheme(t)}
                      className={`btn ${theme === t ? 'btn-primary' : 'btn-soft'} capitalize`}
                    >
                      {t}
                    </button>
                  ))}
                </div>

                <div className="pt-3 border-t border-zinc-200 dark:border-zinc-800 flex justify-end">
                  <button onClick={handleSaveSettings} className="btn btn-primary">
                    Save System Settings
                  </button>
                </div>
              </div>
            </div>
          )}
        </main>
      </div>
    </div>
  );
}

import { useCallback, useEffect, useState } from 'react';
import {
  AlertCircle,
  AlertTriangle,
  Bell,
  CalendarClock,
  CheckCheck,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  Database,
  DatabaseBackup,
  Download,
  Eye,
  FolderOpen,
  HardDrive,
  Laptop,
  Lock,
  Play,
  RefreshCw,
  RotateCcw,
  Save,
  ScrollText,
  Search,
  Server,
  ShieldCheck,
  Trash2,
  Usb,
  X,
  XCircle,
} from 'lucide-react';
import backupApi from '../services/backupApi';
import windowsAgentApi from '../services/windowsAgentApi';
import DeleteConfirmationModal from '../components/DeleteConfirmationModal.jsx';
import { getApiErrorMessage } from '../services/api';

const RETENTION_PRESETS = [7, 15, 30, 60, 90];

const ACTIVE_JOB_STATUSES = new Set(['queued', 'running']);

const STATUS_LABELS = {
  queued: 'Queued',
  running: 'Running',
  preparing: 'Preparing',
  backing_up_postgres: 'Backing up PostgreSQL',
  backing_up_mongodb: 'Backing up MongoDB',
  backing_up_media: 'Backing up media',
  encrypting: 'Encrypting',
  verifying: 'Verifying',
  syncing_vps: 'Syncing to VPS',
  syncing_local: 'Syncing to local computer',
  syncing_usb: 'Syncing to USB',
  restoring: 'Restoring',
  completed: 'Success',
  success: 'Success',
  partial_success: 'Partial Success',
  partially_completed: 'Partial Success',
  failed: 'Failed',
  unavailable: 'Unavailable',
  verified: 'Verified',
  pending: 'Pending',
  retrying: 'Retrying',
  cancelled: 'Cancelled',
  not_applicable: 'Not Applicable',
  in_progress: 'Running',
  disconnected: 'Disconnected',
  skipped: 'Skipped',
  not_configured: 'Not Configured – VPS Not Deployed',
  ready: 'READY',
  configured: 'CONFIGURED',
  missing: 'MISSING',
  unreadable: 'UNREADABLE',
  invalid: 'INVALID',
};

function formatBytes(bytes) {
  const num = Number(bytes || 0);
  if (!Number.isFinite(num) || num <= 0) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  const idx = Math.min(units.length - 1, Math.floor(Math.log(num) / Math.log(1024)));
  const val = num / (1024 ** idx);
  return `${val >= 10 || idx === 0 ? val.toFixed(0) : val.toFixed(1)} ${units[idx]}`;
}

function formatDate(value) {
  if (!value) return '—';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleString('en-IN', {
    timeZone: 'Asia/Kolkata',
    dateStyle: 'medium',
    timeStyle: 'short',
  });
}

function formatSnapshotSize(row) {
  const num = Number(row?.size_bytes || 0);
  if (num > 0) return formatBytes(num);
  return 'Not generated';
}

function StatusBadge({ value }) {
  const key = String(value || 'pending').toLowerCase();
  const label = STATUS_LABELS[key] || key.replace(/_/g, ' ');
  let cls = 'bg-sand text-muted border-line';
  if (key === 'completed' || key === 'verified' || key === 'success' || key === 'ready') {
    cls = 'bg-emerald-50 text-emerald-700 border-emerald-200';
  } else if (key === 'failed' || key === 'failure' || key === 'unavailable' || key === 'missing' || key === 'unreadable' || key === 'invalid') {
    cls = 'bg-red-50 text-danger border-red-200';
  } else if (key === 'partially_completed' || key === 'partial_success' || key === 'disconnected' || key === 'pending' || key === 'configured') {
    cls = 'bg-amber-50 text-amber-800 border-amber-200';
  } else if (ACTIVE_JOB_STATUSES.has(key) || key === 'in_progress' || key === 'retrying') {
    cls = 'bg-terracotta-tint text-terracotta-dark border-terracotta/30';
  } else if (key === 'skipped' || key === 'not_applicable' || key === 'cancelled' || key === 'not_configured') {
    cls = 'bg-sand text-muted border-line';
  }
  return (
    <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-semibold whitespace-nowrap ${cls}`}>
      {label}
    </span>
  );
}

function ModalShell({ title, subtitle, onClose, children, maxWidth = 'max-w-lg' }) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/45 p-4" role="dialog" aria-modal="true">
      <div className={`card w-full ${maxWidth} max-h-[90vh] overflow-y-auto p-6 shadow-float`}>
        <div className="flex items-start justify-between gap-4 border-b border-line pb-4">
          <div>
            <h3 className="font-serif text-2xl text-ink">{title}</h3>
            {subtitle && <p className="mt-1 text-xs text-muted">{subtitle}</p>}
          </div>
          <button type="button" onClick={onClose} className="rounded p-1 text-muted hover:bg-sand hover:text-ink" aria-label="Close modal">
            <X size={18} />
          </button>
        </div>
        <div className="mt-5">{children}</div>
      </div>
    </div>
  );
}

export default function BackupRecoveryManager() {
  const [activeTab, setActiveTab] = useState('overview');
  const [overview, setOverview] = useState(null);
  const [history, setHistory] = useState([]);
  const [historyCount, setHistoryCount] = useState(0);
  const [historyPage, setHistoryPage] = useState(1);
  const [historyTotalPages, setHistoryTotalPages] = useState(1);
  const [filters, setFilters] = useState({
    search: '',
    status: 'all',
    backup_type: 'all',
    destination: 'all',
    date_from: '',
    date_to: '',
  });

  // Destination selections
  const [selectedDest, setSelectedDest] = useState({ vps: true, local: false, usb: false });
  const [destConfig, setDestConfig] = useState({
    vps_path_display: '/var/backups/peekpage/',
    local_folder_path: '',
    local_available_bytes: null,
    local_last_success_at: null,
    local_retention_days: 30,
    local_min_snapshots: 3,
    usb_drive_label: '',
    usb_drive_letter: '',
    usb_drive_id: '',
    usb_folder_path: '',
    usb_available_bytes: null,
    usb_last_success_at: null,
    usb_retention_days: 60,
    usb_min_snapshots: 3,
    agent_url: 'http://127.0.0.1:8765',
  });

  // Windows 11 Agent temporary 6-digit pairing state (NO session credential stored in browser)
  const [pairingInput, setPairingInput] = useState('');
  const [agentOnline, setAgentOnline] = useState(false);
  const [agentConnected, setAgentConnected] = useState(false);
  const [agentConnectionStatus, setAgentConnectionStatus] = useState('DISCONNECTED');
  const [agentAddress, setAgentAddress] = useState('127.0.0.1:8765');
  const [agentStatusMsg, setAgentStatusMsg] = useState('');
  const [pairingError, setPairingError] = useState('');
  const [usbDrives, setUsbDrives] = useState([]);
  const [usbMessage, setUsbMessage] = useState('');
  const [usbFolderName, setUsbFolderName] = useState('PeekPage_Backups');
  const [selectedUsbChoice, setSelectedUsbChoice] = useState('');
  const [registerMarker, setRegisterMarker] = useState(true);

  // Logs tab state
  const [opLogs, setOpLogs] = useState([]);
  const [opLogsCount, setOpLogsCount] = useState(0);
  const [opLogsPage, setOpLogsPage] = useState(1);
  const [opLogsTotalPages, setOpLogsTotalPages] = useState(1);
  const [logFilters, setLogFilters] = useState({
    search: '',
    backup_id: '',
    destination: 'all',
    result: 'all',
    date_from: '',
    date_to: '',
  });
  const [logsLoading, setLogsLoading] = useState(false);

  const [scheduleForm, setScheduleForm] = useState({
    enabled: true,
    daily_time: '02:00',
    timezone_name: 'Asia/Kolkata',
    auto_verify: true,
    include_source_code: true,
    include_config: true,
  });
  const [retentionForm, setRetentionForm] = useState({
    keep_daily_days: 30,
    keep_weekly_count: 12,
    keep_monthly_count: 12,
    min_verified_snapshots: 3,
    auto_cleanup_enabled: false,
    prune_local_sync: false,
    prune_usb_sync: false,
  });

  const [loading, setLoading] = useState(true);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [expandedBackupId, setExpandedBackupId] = useState('');
  const [notice, setNotice] = useState(null);
  const [busyAction, setBusyAction] = useState('');

  // Modals
  const [createModalOpen, setCreateModalOpen] = useState(false);
  const [createConfirmed, setCreateConfirmed] = useState(false);
  const [detailModal, setDetailModal] = useState(null);
  const [restoreTarget, setRestoreTarget] = useState(null);
  const [restoreForm, setRestoreForm] = useState({
    mode: 'isolated',
    target_pg_db: 'peekpage_restore_test',
    target_mongo_db: 'admin_portal_restore_test',
    target_media_dir: '/tmp/peekpage-restore-media',
    confirm_phrase: '',
    confirm_password: '',
    confirmed: false,
  });
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [deleteForm, setDeleteForm] = useState({ confirm_password: '', confirmed: false });
  const [cleanupPreview, setCleanupPreview] = useState(null);
  const [cleanupPassword, setCleanupPassword] = useState('');
  const [cleanupConfirmed, setCleanupConfirmed] = useState(false);

  const showNotice = useCallback((type, message) => {
    setNotice({ type, message });
  }, []);

  const loadOverview = useCallback(async ({ silent = false } = {}) => {
    if (!silent) setLoading(true);
    try {
      const data = await backupApi.getOverview();
      setOverview(data);
      if (data?.destinations) {
        setDestConfig((prev) => ({ ...prev, ...data.destinations }));
      }
      if (data?.schedule) {
        setScheduleForm({
          enabled: Boolean(data.schedule.enabled),
          daily_time: data.schedule.daily_time || '02:00',
          timezone_name: data.schedule.timezone_name || 'Asia/Kolkata',
          auto_verify: Boolean(data.schedule.auto_verify),
          include_source_code: Boolean(data.schedule.include_source_code),
          include_config: Boolean(data.schedule.include_config),
        });
      }
      if (data?.retention) {
        setRetentionForm({
          keep_daily_days: Number(data.retention.keep_daily_days ?? 30),
          keep_weekly_count: Number(data.retention.keep_weekly_count ?? 12),
          keep_monthly_count: Number(data.retention.keep_monthly_count ?? 12),
          min_verified_snapshots: Number(data.retention.min_verified_snapshots ?? 3),
          auto_cleanup_enabled: Boolean(data.retention.auto_cleanup_enabled),
          prune_local_sync: Boolean(data.retention.prune_local_sync),
          prune_usb_sync: Boolean(data.retention.prune_usb_sync),
        });
      }
    } catch (err) {
      if (!silent) showNotice('error', getApiErrorMessage(err, 'Failed to load backup overview.'));
    } finally {
      if (!silent) setLoading(false);
    }
  }, [showNotice]);

  const loadHistory = useCallback(async (page = historyPage, currentFilters = filters) => {
    setHistoryLoading(true);
    try {
      const params = { page, page_size: 15 };
      if (currentFilters.search.trim()) params.search = currentFilters.search.trim();
      if (currentFilters.status !== 'all') params.status = currentFilters.status;
      if (currentFilters.backup_type !== 'all') params.backup_type = currentFilters.backup_type;
      if (currentFilters.destination !== 'all') params.destination = currentFilters.destination;
      if (currentFilters.date_from) params.date_from = currentFilters.date_from;
      if (currentFilters.date_to) params.date_to = currentFilters.date_to;
      const data = await backupApi.getHistory(params);
      setHistory(Array.isArray(data?.results) ? data.results : []);
      setHistoryCount(Number(data?.count ?? 0));
      setHistoryTotalPages(Math.max(1, Number(data?.total_pages ?? 1)));
    } catch (err) {
      showNotice('error', getApiErrorMessage(err, 'Failed to load backup history.'));
    } finally {
      setHistoryLoading(false);
    }
  }, [filters, historyPage, showNotice]);

  const loadOpLogs = useCallback(async (page = opLogsPage, currentFilters = logFilters) => {
    setLogsLoading(true);
    try {
      const params = { page, page_size: 25 };
      if (currentFilters.search.trim()) params.search = currentFilters.search.trim();
      if (currentFilters.backup_id.trim()) params.backup_id = currentFilters.backup_id.trim();
      if (currentFilters.destination !== 'all') params.destination = currentFilters.destination;
      if (currentFilters.result !== 'all') params.result = currentFilters.result;
      if (currentFilters.date_from) params.date_from = currentFilters.date_from;
      if (currentFilters.date_to) params.date_to = currentFilters.date_to;
      const data = await backupApi.getOperationLogs(params);
      setOpLogs(Array.isArray(data?.results) ? data.results : []);
      setOpLogsCount(Number(data?.count ?? 0));
      setOpLogsTotalPages(Math.max(1, Number(data?.total_pages ?? 1)));
    } catch (err) {
      showNotice('error', getApiErrorMessage(err, 'Failed to load backup activity logs.'));
    } finally {
      setLogsLoading(false);
    }
  }, [logFilters, opLogsPage, showNotice]);

  const probeAgentHealth = useCallback(async () => {
    try {
      const data = await windowsAgentApi.getStatus();
      setAgentOnline(Boolean(data?.online));
      setAgentConnected(Boolean(data?.connected));
      setAgentConnectionStatus(String(data?.connection_status || 'DISCONNECTED'));
      setAgentAddress(data?.agent_address || '127.0.0.1:8765');
      setAgentStatusMsg(data?.message || '');
      if (data?.local_folder) {
        setDestConfig((prev) => ({
          ...prev,
          local_folder_path: data.local_folder,
          local_available_bytes: data.local_access?.free_bytes ?? prev.local_available_bytes,
        }));
      }
      if (data?.selected_usb?.drive_letter) {
        setDestConfig((prev) => ({
          ...prev,
          usb_drive_letter: data.selected_usb.drive_letter,
          usb_drive_id: data.selected_usb.drive_id,
          usb_drive_label: data.selected_usb.label,
          usb_folder_path: data.selected_usb.folder,
        }));
      }
      return Boolean(data?.online);
    } catch {
      setAgentOnline(false);
      setAgentConnected(false);
      setAgentConnectionStatus('DISCONNECTED');
      setAgentStatusMsg('Windows Backup Agent is not running. Please double-click install_and_start.bat and keep its terminal window open.');
      return false;
    }
  }, []);

  useEffect(() => {
    loadOverview();
    loadHistory(1);
    probeAgentHealth();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (activeTab === 'logs') loadOpLogs(1);
  }, [activeTab]); // eslint-disable-line react-hooks/exhaustive-deps

  // Live poll while any job is running
  useEffect(() => {
    const hasRunning = (overview?.recent_jobs || []).some((j) => ACTIVE_JOB_STATUSES.has(j.status));
    if (!overview?.active_job && !hasRunning) return undefined;
    const timer = setInterval(() => {
      loadOverview({ silent: true });
      loadHistory(historyPage, filters);
    }, 3000);
    return () => clearInterval(timer);
  }, [overview?.active_job, overview?.recent_jobs, historyPage, filters, loadOverview, loadHistory]);

  // Windows 11 Agent helpers (Django-proxied, NO browser-stored secrets)
  const handleConnectAgent = async (e) => {
    if (e?.preventDefault) e.preventDefault();
    const code = pairingInput.trim();
    if (!/^[0-9]{6}$/.test(code)) {
      setPairingError('Enter exactly 6 numeric digits from the Windows Backup Agent terminal.');
      return;
    }
    setBusyAction('agent_connect');
    setPairingError('');
    try {
      const res = await windowsAgentApi.pair(code);
      setPairingInput('');
      setAgentOnline(true);
      setAgentConnected(Boolean(res?.connected));
      setAgentConnectionStatus('CONNECTED');
      setAgentAddress(res?.agent_address || '127.0.0.1:8765');
      setAgentStatusMsg('You can now start your backup.');
      await probeAgentHealth();
      showNotice('success', 'Windows Backup Agent paired and authenticated.');
    } catch (err) {
      const msg = err.response?.data?.detail || getApiErrorMessage(err, 'Could not pair with Windows Backup Agent.');
      const errCode = err.response?.data?.error_code || '';
      if (errCode === 'PAIRING_TOKEN_EXPIRED') setAgentConnectionStatus('PAIRING_EXPIRED');
      else if (errCode === 'PAIRING_LOCKED') setAgentConnectionStatus('LOCKED');
      setPairingError(msg);
      showNotice('error', msg);
    } finally {
      setBusyAction('');
    }
  };

  const handleDisconnectAgent = async () => {
    setBusyAction('agent_disconnect');
    setPairingError('');
    try {
      await windowsAgentApi.disconnect();
      setAgentConnected(false);
      setAgentConnectionStatus('DISCONNECTED');
      setPairingInput('');
      await probeAgentHealth();
      showNotice('success', 'Windows Backup Agent disconnected and session invalidated.');
    } catch (err) {
      showNotice('error', getApiErrorMessage(err, 'Could not disconnect agent cleanly.'));
    } finally {
      setBusyAction('');
    }
  };

  const handleChooseLocalFolder = async () => {
    setBusyAction('choose_local');
    try {
      const res = await windowsAgentApi.selectLocalFolder();
      if (res?.selected) {
        setDestConfig((prev) => ({
          ...prev,
          local_folder_path: res.path,
          local_available_bytes: res.free_bytes ?? null,
          local_enabled: true,
        }));
        showNotice('success', `Local backup folder saved: ${res.path} (${res.free_gb} GB free).`);
      }
    } catch (err) {
      if (err.response?.status === 403) setAgentConnected(false);
      showNotice('error', getApiErrorMessage(err, 'Could not open Windows folder dialog.'));
    } finally {
      setBusyAction('');
    }
  };

  const handleTestLocalFolder = async () => {
    setBusyAction('test_local');
    try {
      const res = await windowsAgentApi.testLocalFolder(destConfig.local_folder_path, true);
      if (res?.accessible) {
        setDestConfig((prev) => ({ ...prev, local_folder_path: res.path, local_available_bytes: res.free_bytes ?? null }));
        showNotice('success', res.message || 'Local folder is writable.');
      } else {
        showNotice('error', res?.message || 'Local folder is not accessible.');
      }
    } catch (err) {
      if (err.response?.status === 403) setAgentConnected(false);
      showNotice('error', getApiErrorMessage(err, 'Connect the Windows Backup Agent first.'));
    } finally {
      setBusyAction('');
    }
  };

  const handleDetectUsb = async () => {
    setBusyAction('detect_usb');
    setUsbMessage('');
    try {
      const res = await windowsAgentApi.detectUsbDrives();
      const list = Array.isArray(res?.drives) ? res.drives : [];
      setUsbDrives(list);
      if (list.length === 0) {
        setUsbMessage('No USB backup drive detected. Connect your pendrive and try again.');
      } else {
        setSelectedUsbChoice(list[0].drive_letter);
      }
    } catch (err) {
      if (err.response?.status === 403) setAgentConnected(false);
      setUsbMessage(getApiErrorMessage(err, 'Connect the Windows Backup Agent first.'));
    } finally {
      setBusyAction('');
    }
  };

  const handleSaveUsbSelection = async () => {
    const drive = usbDrives.find((d) => d.drive_letter === selectedUsbChoice);
    if (!drive) {
      showNotice('error', 'Select a connected USB drive first.');
      return;
    }
    setBusyAction('select_usb');
    try {
      const res = await windowsAgentApi.selectUsbDrive({
        drive_letter: drive.drive_letter,
        drive_id: drive.drive_id,
        label: drive.label,
        folder_name: usbFolderName || 'PeekPage_Backups',
        register_marker: registerMarker,
      });
      setDestConfig((prev) => ({
        ...prev,
        usb_drive_letter: drive.drive_letter,
        usb_drive_id: drive.drive_id,
        usb_drive_label: drive.label,
        usb_folder_path: res?.access?.path || '',
        usb_available_bytes: res?.access?.free_bytes ?? drive.free_bytes,
        usb_enabled: true,
      }));
      showNotice('success', `USB drive ${drive.drive_letter} (${drive.label}) configured safely.`);
    } catch (err) {
      if (err.response?.status === 403) setAgentConnected(false);
      showNotice('error', getApiErrorMessage(err, 'Could not select USB drive.'));
    } finally {
      setBusyAction('');
    }
  };

  const handleTestUsbAccess = async () => {
    setBusyAction('test_usb');
    try {
      const res = await windowsAgentApi.testUsbDrive();
      if (res?.accessible) {
        setDestConfig((prev) => ({ ...prev, usb_available_bytes: res.free_bytes ?? null }));
        showNotice('success', res.message || 'USB drive is connected and writable.');
      } else {
        showNotice('error', res?.message || 'USB drive is disconnected or inaccessible.');
      }
    } catch (err) {
      if (err.response?.status === 403) setAgentConnected(false);
      showNotice('error', getApiErrorMessage(err, 'Connect the Windows Backup Agent first.'));
    } finally {
      setBusyAction('');
    }
  };

  const handleStartSelectedBackups = async (e) => {
    e.preventDefault();
    if (!createConfirmed) return;
    setBusyAction('create');
    try {
      const data = await backupApi.createBackup({
        confirmed: true,
        backup_type: 'manual',
        destinations: selectedDest,
        local_folder_path: destConfig.local_folder_path || undefined,
        usb_folder_path: destConfig.usb_folder_path || undefined,
      });
      setCreateModalOpen(false);
      setCreateConfirmed(false);
      showNotice('success', `Backup ${data?.backup?.backup_id || ''} started independently for selected destinations.`);
      await loadOverview({ silent: true });
      await loadHistory(1, filters);
    } catch (err) {
      showNotice('error', getApiErrorMessage(err, 'Could not start backup jobs.'));
    } finally {
      setBusyAction('');
    }
  };

  const handleRetryDestination = async (backupId, destination) => {
    setBusyAction(`retry:${backupId}:${destination}`);
    try {
      const res = await backupApi.retryDestination(backupId, destination);
      showNotice('success', res?.message || `Retry queued for ${destination.toUpperCase()}.`);
      await loadOverview({ silent: true });
      await loadHistory(historyPage, filters);
    } catch (err) {
      showNotice('error', getApiErrorMessage(err, `Could not retry ${destination.toUpperCase()} backup.`));
    } finally {
      setBusyAction('');
    }
  };

  const handleVerify = async (backupId) => {
    setBusyAction(`verify:${backupId}`);
    try {
      const data = await backupApi.verifyBackup(backupId);
      if (data?.status === 'queued' || data?.status === 'running') {
        showNotice('success', data.message || `Verification job ${data.job_id} accepted and running.`);
      } else if (data?.verified) {
        showNotice('success', data.message || `Backup ${backupId} verified.`);
      } else {
        showNotice('error', data?.message || `Verification failed for ${backupId}.`);
      }
      await loadOverview({ silent: true });
      await loadHistory(historyPage, filters);
    } catch (err) {
      const code = err.response?.data?.error_code;
      const msg = err.response?.data?.message || getApiErrorMessage(err, 'Verification could not be completed.');
      showNotice('error', code ? `[${code}] ${msg}` : msg);
      await loadOverview({ silent: true });
    } finally {
      setBusyAction('');
    }
  };

  const handleViewDetails = async (backupId) => {
    setBusyAction(`detail:${backupId}`);
    try {
      const data = await backupApi.getDetail(backupId);
      setDetailModal(data);
    } catch (err) {
      showNotice('error', getApiErrorMessage(err, 'Could not load backup details.'));
    } finally {
      setBusyAction('');
    }
  };

  const handleRestoreSubmit = async (e) => {
    e.preventDefault();
    if (!restoreTarget) return;
    setBusyAction('restore');
    try {
      const data = await backupApi.restoreBackup({
        backup_id: restoreTarget.backup_id,
        mode: restoreForm.mode,
        target_pg_db: restoreForm.target_pg_db,
        target_mongo_db: restoreForm.target_mongo_db,
        target_media_dir: restoreForm.target_media_dir,
        confirm_phrase: restoreForm.confirm_phrase,
        confirm_password: restoreForm.confirm_password,
        confirmed: restoreForm.confirmed,
      });
      setRestoreTarget(null);
      setRestoreForm((prev) => ({ ...prev, confirm_password: '', confirm_phrase: '', confirmed: false }));
      if (data?.restored) showNotice('success', `Restore completed cleanly (${restoreForm.mode} mode).`);
      else showNotice('error', data?.result?.error || 'Restore did not complete.');
      await loadOverview({ silent: true });
      await loadHistory(historyPage, filters);
    } catch (err) {
      showNotice('error', getApiErrorMessage(err, 'Restore failed. Pre-restore safety snapshot preserved.'));
    } finally {
      setBusyAction('');
    }
  };

  useEffect(() => {
    const refreshAfterUndo = () => {
      loadOverview({ silent: true });
      loadHistory(historyPage, filters);
    };
    window.addEventListener('admin:undo-completed', refreshAfterUndo);
    return () => window.removeEventListener('admin:undo-completed', refreshAfterUndo);
  }, [loadOverview, loadHistory, historyPage, filters]);

  const handleDeleteSubmit = async () => {
    if (!deleteTarget) return;
    setBusyAction('delete');
    try {
      await backupApi.deleteBackup(deleteTarget.backup_id, {
        confirmed: true,
      });
      showNotice('success', `Backup log ${deleteTarget.backup_id} deleted. Actual backup files and Restic snapshots remain untouched.`);
      setDeleteTarget(null);
      setDeleteForm({ confirm_password: '', confirmed: false });
      await loadOverview({ silent: true });
      await loadHistory(historyPage, filters);
    } catch (err) {
      showNotice('error', getApiErrorMessage(err, 'Could not delete backup log.'));
    } finally {
      setBusyAction('');
    }
  };

  const handleSaveSchedule = async (e) => {
    e.preventDefault();
    setBusyAction('schedule');
    try {
      await backupApi.updateSchedule(scheduleForm);
      showNotice('success', 'Automatic backup schedule saved.');
      await loadOverview({ silent: true });
    } catch (err) {
      showNotice('error', getApiErrorMessage(err, 'Could not save backup schedule.'));
    } finally {
      setBusyAction('');
    }
  };

  const handleSaveRetention = async (e) => {
    e.preventDefault();
    setBusyAction('retention');
    try {
      await backupApi.updateRetention(retentionForm);
      await backupApi.saveDestinations({
        local_retention_days: destConfig.local_retention_days,
        local_min_snapshots: destConfig.local_min_snapshots,
        usb_retention_days: destConfig.usb_retention_days,
        usb_min_snapshots: destConfig.usb_min_snapshots,
      });
      showNotice('success', 'Retention policies saved for VPS, Local Computer, and USB.');
      await loadOverview({ silent: true });
    } catch (err) {
      showNotice('error', getApiErrorMessage(err, 'Could not save retention policy.'));
    } finally {
      setBusyAction('');
    }
  };

  const handlePreviewCleanup = async () => {
    setBusyAction('cleanup_preview');
    try {
      const data = await backupApi.previewCleanup();
      setCleanupPreview(data);
      setCleanupPassword('');
      setCleanupConfirmed(false);
    } catch (err) {
      showNotice('error', getApiErrorMessage(err, 'Could not generate retention preview.'));
    } finally {
      setBusyAction('');
    }
  };

  const handleExecuteCleanup = async (e) => {
    e.preventDefault();
    setBusyAction('cleanup_exec');
    try {
      const data = await backupApi.executeCleanup(cleanupPassword);
      setCleanupPreview(null);
      setCleanupPassword('');
      setCleanupConfirmed(false);
      showNotice('success', `Retention cleanup removed ${data?.deleted_count ?? 0} snapshot(s).`);
      await loadOverview({ silent: true });
      await loadHistory(1, filters);
    } catch (err) {
      showNotice('error', getApiErrorMessage(err, 'Retention cleanup could not be completed.'));
    } finally {
      setBusyAction('');
    }
  };

  const handleExportLogs = async (format) => {
    try {
      const params = {};
      if (logFilters.backup_id.trim()) params.backup_id = logFilters.backup_id.trim();
      if (logFilters.destination !== 'all') params.destination = logFilters.destination;
      if (logFilters.result !== 'all') params.result = logFilters.result;
      if (logFilters.date_from) params.date_from = logFilters.date_from;
      if (logFilters.date_to) params.date_to = logFilters.date_to;
      const blob = await backupApi.exportOperationLogs(params, format);
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `peekpage_backup_logs.${format}`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      showNotice('error', getApiErrorMessage(err, `Could not export ${format.toUpperCase()} logs.`));
    }
  };

  const handleMarkAllRead = async () => {
    try {
      await backupApi.markNotificationsRead();
      await loadOverview({ silent: true });
    } catch {
      // Ignore
    }
  };

  const summary = overview?.summary || {};
  const storage = overview?.storage || {};
  const diagnostics = overview?.diagnostics || null;
  const recentJobs = overview?.recent_jobs || [];
  const notifications = overview?.notifications || [];
  const selectedCount = Object.values(selectedDest).filter(Boolean).length;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-terracotta">System Management</p>
          <h1 className="mt-1 font-serif text-3xl font-medium text-ink">Backup &amp; Recovery</h1>
          <p className="mt-1 text-sm text-muted">
            Select any combination of VPS, Windows 11 local folder, and USB pendrive. Each destination runs independently.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={() => { loadOverview(); loadHistory(historyPage, filters); probeAgentHealth(); }}
            className="btn btn-outline btn-sm"
            disabled={loading}
          >
            <RefreshCw size={14} className={loading ? 'animate-spin' : ''} /> Refresh
          </button>
          <button
            type="button"
            onClick={() => {
              if (selectedCount === 0) {
                showNotice('error', 'Select at least one backup destination below before starting.');
                return;
              }
              const needsAgent = selectedDest.local || selectedDest.usb;
              const vpsOnly = selectedDest.vps && !needsAgent;
              if (vpsOnly && diagnostics && !diagnostics.engine_ready) {
                showNotice('error', 'VPS Backup Engine is not configured on this host. Configure Linux backup tools or select a Local/USB destination with the Windows Backup Agent running.');
                return;
              }
              if (needsAgent && !selectedDest.vps && !agentOnline) {
                showNotice('error', 'Windows Backup Agent is not running. Please double-click install_and_start.bat and keep its terminal window open.');
                return;
              }
              setCreateConfirmed(false);
              setCreateModalOpen(true);
            }}
            className="btn btn-primary btn-sm"
          >
            <DatabaseBackup size={15} /> Start Selected Backups
          </button>
        </div>
      </div>

      {/* PeekPage Backup Engine Health Report (OS-aware — never demands Linux Bash on Windows) */}
      {diagnostics && (
        <div className="card border-line bg-paper/60 p-4 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line/70 pb-2.5">
            <div className="flex items-center gap-2">
              <ShieldCheck size={16} className="text-terracotta" />
              <p className="font-semibold uppercase tracking-wide text-ink">PeekPage Backup Engine Health</p>
            </div>
            <StatusBadge value={diagnostics.engine_ready ? 'ready' : (diagnostics.mode === 'windows_native' ? 'configured' : diagnostics.vps_config_status || 'missing')} />
          </div>
          <div className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded border border-line/70 bg-white px-3 py-2">
              <p className="text-[10px] uppercase tracking-wide text-muted">Operating System</p>
              <p className="mt-0.5 font-semibold text-ink">{diagnostics.platform}</p>
            </div>
            <div className="rounded border border-line/70 bg-white px-3 py-2">
              <p className="text-[10px] uppercase tracking-wide text-muted">Windows Backup Agent</p>
              <p className="mt-0.5 font-semibold text-ink">{agentOnline ? (agentConnected ? 'ONLINE (Paired)' : 'ONLINE (Unpaired)') : 'OFFLINE'}</p>
            </div>
            <div className="rounded border border-line/70 bg-white px-3 py-2">
              <p className="text-[10px] uppercase tracking-wide text-muted">Restic</p>
              <p className={`mt-0.5 font-semibold ${diagnostics.restic_available ? 'text-emerald-700' : 'text-danger'}`}>
                {diagnostics.restic_available
                  ? `INSTALLED${diagnostics.tools?.restic?.version ? ` (v${diagnostics.tools.restic.version})` : ''}`
                  : 'MISSING'}
              </p>
            </div>
            <div className="rounded border border-line/70 bg-white px-3 py-2">
              <p className="text-[10px] uppercase tracking-wide text-muted">PostgreSQL pg_dump</p>
              <p className={`mt-0.5 font-semibold ${diagnostics.pg_dump_available ? 'text-emerald-700' : 'text-danger'}`}>
                {diagnostics.pg_dump_available
                  ? `INSTALLED${diagnostics.tools?.pg_dump?.version ? ` (v${diagnostics.tools.pg_dump.version})` : ''}`
                  : 'MISSING'}
              </p>
            </div>
            <div className="rounded border border-line/70 bg-white px-3 py-2">
              <p className="text-[10px] uppercase tracking-wide text-muted">PostgreSQL pg_restore</p>
              <p className={`mt-0.5 font-semibold ${diagnostics.pg_restore_available ? 'text-emerald-700' : 'text-danger'}`}>
                {diagnostics.pg_restore_available
                  ? `INSTALLED${diagnostics.tools?.pg_restore?.version ? ` (v${diagnostics.tools.pg_restore.version})` : ''}`
                  : 'MISSING'}
              </p>
            </div>
            <div className="rounded border border-line/70 bg-white px-3 py-2">
              <p className="text-[10px] uppercase tracking-wide text-muted">
                {diagnostics.mode === 'windows_native' ? 'Windows Verification' : 'Linux Verification'}
              </p>
              <p className={`mt-0.5 font-semibold ${diagnostics.engine_ready ? 'text-emerald-700' : 'text-amber-800'}`}>
                {diagnostics.engine_ready ? 'READY' : 'PREREQUISITES MISSING'}
              </p>
            </div>
            <div className="rounded border border-line/70 bg-white px-3 py-2 sm:col-span-2">
              <p className="text-[10px] uppercase tracking-wide text-muted">VPS Backup Service</p>
              <p className="mt-0.5 font-semibold text-ink">
                {diagnostics.vps_config_status === 'NOT_CONFIGURED' || diagnostics.vps_config_status === 'SEPARATE_HOST'
                  ? 'Not Configured – VPS Not Deployed'
                  : `${diagnostics.vps_config_status || 'UNKNOWN'} — ${diagnostics.vps_config_message || ''}`}
              </p>
            </div>
          </div>
          {Array.isArray(diagnostics.missing_items) && diagnostics.missing_items.length > 0 && (
            <div className="mt-3 rounded border border-amber-200 bg-amber-50 p-2.5 text-[11px] text-amber-900">
              <p className="font-semibold">Missing prerequisites on this host:</p>
              <ul className="mt-1 list-disc space-y-0.5 pl-4">
                {diagnostics.missing_items.map((item, idx) => <li key={idx}>{item}</li>)}
              </ul>
            </div>
          )}
        </div>
      )}

      {/* Notice banner */}
      {notice && (
        <div className={`flex items-start justify-between gap-3 rounded-xl border p-4 text-sm ${
          notice.type === 'success'
            ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
            : 'border-red-200 bg-red-50 text-danger'
        }`}>
          <div className="flex items-start gap-2.5">
            {notice.type === 'success' ? <CheckCircle2 size={18} className="mt-0.5 shrink-0" /> : <XCircle size={18} className="mt-0.5 shrink-0" />}
            <span>{notice.message}</span>
          </div>
          <button type="button" onClick={() => setNotice(null)} aria-label="Dismiss notice">
            <X size={16} />
          </button>
        </div>
      )}

      {/* Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-line pb-3">
        {[
          ['overview', 'Destinations & History'],
          ['logs', 'Backup Activity Logs'],
          ['schedule', 'Schedule & Retention'],
          ['notifications', `Notifications${overview?.unread_notifications ? ` (${overview.unread_notifications})` : ''}`],
        ].map(([id, label]) => (
          <button
            key={id}
            type="button"
            onClick={() => setActiveTab(id)}
            className={`chip ${activeTab === id ? 'chip-active' : ''}`}
          >
            {label}
          </button>
        ))}
      </div>

      {/* TAB 1: DESTINATIONS, PROGRESS & HISTORY */}
      {activeTab === 'overview' && (
        <div className="space-y-6">
          {/* Windows 11 Agent Pairing Panel (6-digit temporary terminal token) */}
          <div className="card bg-paper/70 p-4">
            {agentConnected ? (
              <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
                <div>
                  <div className="flex flex-wrap items-center gap-2 text-sm font-semibold text-ink">
                    <CheckCircle2 size={16} className="text-emerald-700" />
                    Windows Backup Agent: Connected
                  </div>
                  <p className="mt-1 text-xs text-muted">
                    Agent Address: <span className="font-mono text-ink">{agentAddress}</span> • Connection Status: <strong className="text-emerald-700">Authenticated</strong>
                  </p>
                  <p className="mt-0.5 text-xs text-ink">You can now start your backup.</p>
                </div>
                <button
                  type="button"
                  onClick={handleDisconnectAgent}
                  disabled={busyAction === 'agent_disconnect'}
                  className="btn btn-outline btn-sm"
                >
                  {busyAction === 'agent_disconnect' ? 'Disconnecting…' : 'Disconnect Agent'}
                </button>
              </div>
            ) : (
              <form onSubmit={handleConnectAgent} className="flex flex-col gap-3 md:flex-row md:items-end md:justify-between">
                <div className="flex-1">
                  <div className="flex flex-wrap items-center gap-2 text-xs font-semibold text-ink">
                    <Lock size={13} className="text-terracotta" />
                    Windows Backup Agent
                    <StatusBadge value={agentConnectionStatus === 'WAITING_FOR_PAIRING' ? 'pending' : agentConnectionStatus === 'LOCKED' || agentConnectionStatus === 'PAIRING_EXPIRED' ? 'failed' : 'disconnected'} />
                    <span className="text-[11px] font-normal text-muted">
                      {agentConnectionStatus === 'WAITING_FOR_PAIRING'
                        ? 'Waiting for Pairing'
                        : agentConnectionStatus === 'PAIRING_EXPIRED'
                          ? 'Pairing Expired'
                          : agentConnectionStatus === 'LOCKED'
                            ? 'Temporarily Locked'
                            : 'Not Connected'}
                    </span>
                  </div>
                  <p className="mt-1 text-[11px] text-muted">
                    {agentOnline
                      ? 'Enter the temporary 6-digit pairing token displayed in the Windows Backup Agent terminal.'
                      : 'Windows Backup Agent is not running. Please double-click install_and_start.bat and keep its terminal window open.'}
                  </p>
                  {agentStatusMsg && !pairingError && <p className="mt-1 text-[11px] text-muted">{agentStatusMsg}</p>}
                  {pairingError && <p className="mt-1 text-[11px] font-medium text-danger">{pairingError}</p>}
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <input
                    type="text"
                    inputMode="numeric"
                    maxLength={6}
                    placeholder="Enter 6-digit pairing token"
                    aria-label="Enter 6-digit pairing token"
                    className="field h-9 w-52 font-mono text-sm tracking-[0.25em] text-center"
                    value={pairingInput}
                    onChange={(e) => {
                      const digitsOnly = e.target.value.replace(/\D/g, '').slice(0, 6);
                      setPairingInput(digitsOnly);
                      setPairingError('');
                    }}
                    disabled={!agentOnline || busyAction === 'agent_connect'}
                  />
                  <button
                    type="submit"
                    className="btn btn-ink btn-sm"
                    disabled={busyAction === 'agent_connect' || !agentOnline || pairingInput.length !== 6}
                  >
                    {busyAction === 'agent_connect' ? 'Connecting…' : 'Connect Agent'}
                  </button>
                </div>
              </form>
            )}
          </div>

          {/* 3 Independent Destination Selection Cards */}
          <div className="grid gap-4 lg:grid-cols-3">
            {/* Destination 1: VPS */}
            <div className={`card p-5 transition-colors ${selectedDest.vps && diagnostics?.vps_configured ? 'border-terracotta bg-white' : 'bg-paper/40'}`}>
              <label className="flex cursor-pointer items-start justify-between gap-2">
                <div className="flex items-center gap-2.5">
                  <input
                    type="checkbox"
                    checked={Boolean(diagnostics?.vps_configured && selectedDest.vps)}
                    disabled={!diagnostics?.vps_configured}
                    onChange={(e) => setSelectedDest((d) => ({ ...d, vps: e.target.checked }))}
                    className="h-4 w-4 accent-terracotta disabled:opacity-40"
                    title={diagnostics?.vps_configured ? 'Include VPS Backup' : 'Not Configured – VPS Not Deployed'}
                  />
                  <Server size={18} className="text-terracotta" />
                  <span className="font-serif text-xl text-ink">Backup to VPS</span>
                </div>
                <StatusBadge value={diagnostics?.vps_configured ? 'ready' : 'not_configured'} />
              </label>
              <p className="mt-2 text-xs text-muted">
                {diagnostics?.vps_configured
                  ? 'Store encrypted Restic snapshot on the Ubuntu VPS backup repository.'
                  : 'Ubuntu VPS is not deployed yet. Local and USB backups work independently.'}
              </p>
              <dl className="mt-4 space-y-1.5 border-t border-line/70 pt-3 text-xs">
                <div className="flex justify-between gap-2"><dt className="text-muted">Status</dt><dd className="text-ink">{diagnostics?.vps_configured ? 'Configured' : 'Not Configured – VPS Not Deployed'}</dd></div>
                <div className="flex justify-between gap-2"><dt className="text-muted">Path</dt><dd className="font-mono text-[11px] text-ink">{destConfig.vps_path_display || '/var/backups/peekpage/'}</dd></div>
                <div className="flex justify-between gap-2"><dt className="text-muted">Last Success</dt><dd className="text-ink">{summary.latest_successful_backup ? formatDate(summary.latest_successful_backup.created_at) : '—'}</dd></div>
              </dl>
            </div>

            {/* Destination 2: Local Windows 11 Computer */}
            <div className={`card p-5 transition-colors ${selectedDest.local ? 'border-terracotta bg-white' : 'bg-paper/40'}`}>
              <label className="flex cursor-pointer items-start justify-between gap-2">
                <div className="flex items-center gap-2.5">
                  <input
                    type="checkbox"
                    checked={selectedDest.local}
                    onChange={(e) => setSelectedDest((d) => ({ ...d, local: e.target.checked }))}
                    className="h-4 w-4 accent-terracotta"
                  />
                  <Laptop size={18} className="text-terracotta" />
                  <span className="font-serif text-xl text-ink">Local Computer</span>
                </div>
                <StatusBadge value={agentConnected ? 'completed' : 'disconnected'} />
              </label>
              <p className="mt-2 text-xs text-muted">Store encrypted backups in a folder you choose on Windows 11.</p>
              <dl className="mt-4 space-y-1.5 border-t border-line/70 pt-3 text-xs">
                <div className="flex justify-between gap-2"><dt className="text-muted">Selected Folder</dt><dd className="max-w-[180px] truncate font-mono text-[11px] text-ink" title={destConfig.local_folder_path}>{destConfig.local_folder_path || 'Not selected'}</dd></div>
                <div className="flex justify-between gap-2"><dt className="text-muted">Available</dt><dd className="font-semibold text-ink">{destConfig.local_available_bytes != null ? formatBytes(destConfig.local_available_bytes) : '—'}</dd></div>
                <div className="flex justify-between gap-2"><dt className="text-muted">Last Success</dt><dd className="text-ink">{formatDate(destConfig.local_last_success_at)}</dd></div>
              </dl>
              <div className="mt-4 flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={handleChooseLocalFolder}
                  className="btn btn-outline btn-sm"
                  disabled={busyAction === 'choose_local' || !agentConnected}
                  title={agentConnected ? 'Choose Local Backup Folder' : 'Connect the Windows Backup Agent first'}
                >
                  <FolderOpen size={13} /> Choose Local Backup Folder
                </button>
                <button
                  type="button"
                  onClick={handleTestLocalFolder}
                  className="btn btn-outline btn-sm"
                  disabled={busyAction === 'test_local' || !agentConnected || !destConfig.local_folder_path}
                >
                  Test Folder Access
                </button>
              </div>
            </div>

            {/* Destination 3: USB Pendrive */}
            <div className={`card p-5 transition-colors ${selectedDest.usb ? 'border-terracotta bg-white' : 'bg-paper/40'}`}>
              <label className="flex cursor-pointer items-start justify-between gap-2">
                <div className="flex items-center gap-2.5">
                  <input
                    type="checkbox"
                    checked={selectedDest.usb}
                    onChange={(e) => setSelectedDest((d) => ({ ...d, usb: e.target.checked }))}
                    className="h-4 w-4 accent-terracotta"
                  />
                  <Usb size={18} className="text-terracotta" />
                  <span className="font-serif text-xl text-ink">USB Pendrive</span>
                </div>
                <StatusBadge value={destConfig.usb_drive_id ? (usbDrives.length > 0 ? 'completed' : 'pending') : 'disconnected'} />
              </label>
              <p className="mt-2 text-xs text-muted">Offline encrypted copy with unique drive identity verification.</p>
              <dl className="mt-3 space-y-1.5 border-t border-line/70 pt-3 text-xs">
                <div className="flex justify-between gap-2"><dt className="text-muted">Drive</dt><dd className="text-ink">{destConfig.usb_drive_letter ? `${destConfig.usb_drive_letter} ${destConfig.usb_drive_label}` : 'Not selected'}</dd></div>
                <div className="flex justify-between gap-2"><dt className="text-muted">Folder</dt><dd className="max-w-[180px] truncate font-mono text-[11px] text-ink">{destConfig.usb_folder_path || '—'}</dd></div>
                <div className="flex justify-between gap-2"><dt className="text-muted">Available</dt><dd className="font-semibold text-ink">{destConfig.usb_available_bytes != null ? formatBytes(destConfig.usb_available_bytes) : '—'}</dd></div>
                <div className="flex justify-between gap-2"><dt className="text-muted">Last Success</dt><dd className="text-ink">{formatDate(destConfig.usb_last_success_at)}</dd></div>
              </dl>
              <div className="mt-3 flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={handleDetectUsb}
                  className="btn btn-outline btn-sm"
                  disabled={busyAction === 'detect_usb' || !agentConnected}
                  title={agentConnected ? 'Detect USB Drives' : 'Connect the Windows Backup Agent first'}
                >
                  <Usb size={13} /> Detect USB Drives
                </button>
                <button
                  type="button"
                  onClick={handleTestUsbAccess}
                  className="btn btn-outline btn-sm"
                  disabled={busyAction === 'test_usb' || !agentConnected}
                >
                  Test USB Access
                </button>
              </div>
              {usbMessage && <p className="mt-2 text-[11px] text-amber-800">{usbMessage}</p>}
              {usbDrives.length > 0 && (
                <div className="mt-3 space-y-2 rounded-lg border border-line bg-paper p-2.5 text-xs">
                  <select className="field h-9 text-xs" value={selectedUsbChoice} onChange={(e) => setSelectedUsbChoice(e.target.value)}>
                    {usbDrives.map((d) => (
                      <option key={d.drive_letter} value={d.drive_letter}>
                        {d.drive_letter} {d.label} – {d.free_gb} GB available
                      </option>
                    ))}
                  </select>
                  <input
                    className="field h-9 text-xs"
                    placeholder="Folder inside USB (e.g. PeekPage_Backups)"
                    value={usbFolderName}
                    onChange={(e) => setUsbFolderName(e.target.value)}
                  />
                  <label className="flex items-center gap-2 text-[11px] text-muted">
                    <input type="checkbox" checked={registerMarker} onChange={(e) => setRegisterMarker(e.target.checked)} className="accent-terracotta" />
                    Register unique identity marker on drive (no formatting)
                  </label>
                  <button type="button" onClick={handleSaveUsbSelection} className="btn btn-ink btn-sm w-full" disabled={busyAction === 'select_usb'}>
                    Save Selected USB Drive
                  </button>
                </div>
              )}
            </div>
          </div>

          {/* Independent Recent Jobs & Live Progress Panel */}
          {recentJobs.length > 0 && (
            <div className="card p-5">
              <h2 className="font-serif text-xl text-ink">Independent Destination Jobs &amp; Progress</h2>
              <p className="mt-0.5 text-xs text-muted">Each destination runs, reports errors, and retries independently.</p>
              <div className="mt-4 grid gap-3 md:grid-cols-2 xl:grid-cols-3">
                {recentJobs.slice(0, 6).map((job) => (
                  <div key={job.job_id} className="rounded-lg border border-line bg-paper/50 p-3.5 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold uppercase tracking-wide text-ink">{job.destination} • {job.job_type.replace('_', ' ')}</span>
                      <StatusBadge value={job.status} />
                    </div>
                    <p className="mt-1 truncate font-mono text-[10px] text-faint">{job.job_id}</p>
                    <p className="mt-2 text-muted">{job.current_step || '—'}</p>
                    {job.progress_percent != null && (
                      <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-sand">
                        <div className="h-full rounded-full bg-terracotta" style={{ width: `${job.progress_percent}%` }} />
                      </div>
                    )}
                    <div className="mt-2 flex items-center justify-between text-[11px] text-faint">
                      <span>{job.progress_percent != null ? `${job.progress_percent}%` : (job.status === 'running' ? 'In progress' : '—')}</span>
                      <span>{job.transfer_size_bytes != null ? formatBytes(job.transfer_size_bytes) : (job.backup_size_bytes ? formatBytes(job.backup_size_bytes) : '')}</span>
                    </div>
                    {job.error_code && <p className="mt-1.5 font-mono text-[10px] text-danger">{job.error_code}</p>}
                    {(job.status === 'failed' || job.status === 'pending' || job.status === 'unavailable') && job.backup_id && job.job_type !== 'verify' && (
                      <button
                        type="button"
                        onClick={() => handleRetryDestination(job.backup_id, job.destination)}
                        disabled={busyAction === `retry:${job.backup_id}:${job.destination}`}
                        className="btn btn-outline btn-sm mt-2.5 w-full"
                      >
                        <RotateCcw size={12} /> Retry {job.destination.toUpperCase()} Backup
                      </button>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Backup History */}
          <div className="card p-5">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="font-serif text-xl text-ink">Backup History</h2>
                <p className="text-xs text-muted">{historyCount} snapshot record(s)</p>
              </div>
            </div>

            <form
              onSubmit={(e) => { e.preventDefault(); setHistoryPage(1); loadHistory(1, filters); }}
              className="mb-5 grid gap-3 md:grid-cols-6"
            >
              <div className="relative md:col-span-2">
                <Search size={14} className="pointer-events-none absolute left-3 top-3.5 text-faint" />
                <input
                  className="field pl-9"
                  placeholder="Search Backup ID..."
                  value={filters.search}
                  onChange={(e) => setFilters((f) => ({ ...f, search: e.target.value }))}
                />
              </div>
              <select className="field" value={filters.status} onChange={(e) => setFilters((f) => ({ ...f, status: e.target.value }))}>
                <option value="all">All Statuses</option>
                <option value="completed">Completed</option>
                <option value="partially_completed">Partial Success</option>
                <option value="failed">Failed</option>
              </select>
              <select className="field" value={filters.backup_type} onChange={(e) => setFilters((f) => ({ ...f, backup_type: e.target.value }))}>
                <option value="all">All Types</option>
                <option value="manual">Manual</option>
                <option value="scheduled">Scheduled</option>
                <option value="pre_restore">Pre-Restore</option>
              </select>
              <select className="field" value={filters.destination} onChange={(e) => setFilters((f) => ({ ...f, destination: e.target.value }))}>
                <option value="all">All Destinations</option>
                <option value="vps">VPS</option>
                <option value="local">Local PC</option>
                <option value="usb">USB</option>
              </select>
              <button type="submit" className="btn btn-ink h-11">Filter</button>
            </form>

            <div className="overflow-x-auto">
              <table className="w-full min-w-[1060px] text-left text-xs">
                <thead>
                  <tr className="border-b border-line text-[11px] uppercase tracking-wide text-muted">
                    <th className="py-3 pr-3">Backup ID</th>
                    <th className="py-3 pr-3">Date</th>
                    <th className="py-3 pr-3">Overall</th>
                    <th className="py-3 pr-3">Size</th>
                    <th className="py-3 pr-3">VPS</th>
                    <th className="py-3 pr-3">Local</th>
                    <th className="py-3 pr-3">USB</th>
                    <th className="py-3 pr-3">Verification</th>
                    <th className="py-3 text-right">Actions &amp; Retry</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line/60">
                  {historyLoading ? (
                    <tr><td colSpan={9} className="py-10 text-center text-muted">Loading backup history…</td></tr>
                  ) : history.length === 0 ? (
                    <tr><td colSpan={9} className="py-10 text-center text-muted">No backups yet. Select your destinations above and click <strong>Start Selected Backups</strong>.</td></tr>
                  ) : (
                    history.map((row) => {
                      const isExpanded = expandedBackupId === row.backup_id;
                      const vpsBusy = row.vps_status === 'running' || row.vps_status === 'retrying' || row.vps_status === 'in_progress';
                      const localBusy = row.local_sync_status === 'running' || row.local_sync_status === 'retrying' || row.local_sync_status === 'in_progress';
                      const usbBusy = row.usb_sync_status === 'running' || row.usb_sync_status === 'retrying' || row.usb_sync_status === 'in_progress';
                      const hasErrors = Boolean(row.vps_error || row.local_error || row.usb_error || row.error_summary || row.verification_message);
                      return (
                        <>
                          <tr key={row.backup_id} className="hover:bg-paper/60">
                            <td className="py-3 pr-3 font-mono text-[11px] font-medium text-ink">
                              <button
                                type="button"
                                onClick={() => setExpandedBackupId(isExpanded ? '' : row.backup_id)}
                                className="inline-flex items-center gap-1.5 text-left hover:text-terracotta"
                                title="Toggle details and errors"
                              >
                                {isExpanded ? <ChevronUp size={13} /> : <ChevronDown size={13} />}
                                {row.backup_id}
                              </button>
                              {row.is_protected && <span className="ml-1.5 tag">Protected</span>}
                            </td>
                            <td className="py-3 pr-3 whitespace-nowrap text-muted">{formatDate(row.created_at)}</td>
                            <td className="py-3 pr-3"><StatusBadge value={row.status} /></td>
                            <td className="py-3 pr-3 whitespace-nowrap text-ink">
                              {formatSnapshotSize(row)}
                            </td>
                            <td className="py-3 pr-3" title={row.vps_error || ''}><StatusBadge value={row.vps_status} /></td>
                            <td className="py-3 pr-3" title={row.local_error || ''}><StatusBadge value={row.local_sync_status} /></td>
                            <td className="py-3 pr-3" title={row.usb_error || ''}><StatusBadge value={row.usb_sync_status} /></td>
                            <td className="py-3 pr-3" title={row.verification_message || ''}><StatusBadge value={row.verification_status} /></td>
                            <td className="py-3 text-right">
                              <div className="flex flex-wrap justify-end gap-1.5">
                                {row.vps_status === 'failed' || vpsBusy ? (
                                  <button
                                    type="button"
                                    onClick={() => handleRetryDestination(row.backup_id, 'vps')}
                                    disabled={vpsBusy || busyAction === `retry:${row.backup_id}:vps`}
                                    className="rounded border border-amber-300 px-2 py-1 text-[10px] font-semibold text-amber-900 hover:bg-amber-50 disabled:opacity-40"
                                  >
                                    Retry VPS
                                  </button>
                                ) : null}
                                {row.local_sync_status === 'failed' || row.local_sync_status === 'pending' || localBusy ? (
                                  <button
                                    type="button"
                                    onClick={() => handleRetryDestination(row.backup_id, 'local')}
                                    disabled={localBusy || busyAction === `retry:${row.backup_id}:local`}
                                    className="rounded border border-amber-300 px-2 py-1 text-[10px] font-semibold text-amber-900 hover:bg-amber-50 disabled:opacity-40"
                                  >
                                    Retry Local
                                  </button>
                                ) : null}
                                {row.usb_sync_status === 'failed' || row.usb_sync_status === 'pending' || usbBusy ? (
                                  <button
                                    type="button"
                                    onClick={() => handleRetryDestination(row.backup_id, 'usb')}
                                    disabled={usbBusy || busyAction === `retry:${row.backup_id}:usb`}
                                    className="rounded border border-amber-300 px-2 py-1 text-[10px] font-semibold text-amber-900 hover:bg-amber-50 disabled:opacity-40"
                                  >
                                    Retry USB
                                  </button>
                                ) : null}
                                <button type="button" onClick={() => handleViewDetails(row.backup_id)} className="rounded border border-line p-1.5 text-ink hover:bg-sand" title="View Details"><Eye size={13} /></button>
                                <button type="button" onClick={() => handleVerify(row.backup_id)} disabled={busyAction === `verify:${row.backup_id}`} className="rounded border border-line p-1.5 text-ink hover:bg-sand disabled:opacity-40" title="Verify Backup"><ShieldCheck size={13} /></button>
                                <button
                                  type="button"
                                  onClick={() => { setRestoreTarget(row); setRestoreForm((p) => ({ ...p, confirm_password: '', confirm_phrase: '', confirmed: false })); }}
                                  disabled={row.verification_status !== 'verified'}
                                  className="rounded border border-terracotta/40 p-1.5 text-terracotta hover:bg-terracotta-tint disabled:opacity-40"
                                  title={row.verification_status === 'verified' ? 'Restore Backup' : 'Only verified backups can be restored'}
                                >
                                  <RotateCcw size={13} />
                                </button>
                                <button
                                  type="button"
                                  onClick={() => { setDeleteTarget(row); setDeleteForm({ confirm_password: '', confirmed: false }); }}
                                  disabled={row.is_protected}
                                  className="rounded border border-red-200 p-1.5 text-danger hover:bg-red-50 disabled:opacity-40"
                                  title="Delete Backup"
                                >
                                  <Trash2 size={13} />
                                </button>
                              </div>
                            </td>
                          </tr>
                          {isExpanded && (
                            <tr key={`${row.backup_id}-details`} className="bg-paper/70">
                              <td colSpan={9} className="px-4 py-3 text-[11px] text-ink">
                                <div className="grid gap-3 md:grid-cols-3">
                                  <div className="rounded border border-line bg-white p-2.5">
                                    <p className="font-semibold">VPS (retries: {row.retry_count_vps || 0})</p>
                                    <p className="mt-1 text-muted">{row.vps_error || (row.vps_status === 'skipped' ? 'Not selected for this backup.' : row.vps_status === 'completed' ? 'Snapshot saved on VPS.' : 'No error recorded.')}</p>
                                  </div>
                                  <div className="rounded border border-line bg-white p-2.5">
                                    <p className="font-semibold">Local PC (retries: {row.retry_count_local || 0})</p>
                                    <p className="mt-1 text-muted">{row.local_error || (row.local_sync_status === 'skipped' ? 'Not selected.' : row.local_sync_status === 'completed' ? `Synced (${formatBytes(row.local_transfer_size_bytes)})` : 'Waiting for Windows Backup Agent.')}</p>
                                  </div>
                                  <div className="rounded border border-line bg-white p-2.5">
                                    <p className="font-semibold">USB Pendrive (retries: {row.retry_count_usb || 0})</p>
                                    <p className="mt-1 text-muted">{row.usb_error || (row.usb_sync_status === 'skipped' ? 'Not selected.' : row.usb_sync_status === 'completed' ? `Synced (${formatBytes(row.usb_transfer_size_bytes)})` : 'Waiting for USB drive connection.')}</p>
                                  </div>
                                </div>
                                {hasErrors && (
                                  <p className="mt-2 text-muted">
                                    <strong>Verification:</strong> {row.verification_message || row.verification_status}
                                    {row.error_summary && !row.vps_error ? ` — ${row.error_summary}` : ''}
                                  </p>
                                )}
                              </td>
                            </tr>
                          )}
                        </>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: BACKUP ACTIVITY LOGS */}
      {activeTab === 'logs' && (
        <div className="card p-6">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3 border-b border-line pb-3">
            <div className="flex items-center gap-2">
              <ScrollText size={18} className="text-terracotta" />
              <div>
                <h2 className="font-serif text-2xl text-ink">Backup Activity Logs</h2>
                <p className="text-xs text-muted">{opLogsCount} immutable log entry(s) — passwords &amp; secrets automatically redacted.</p>
              </div>
            </div>
            <div className="flex gap-2">
              <button type="button" onClick={() => handleExportLogs('csv')} className="btn btn-outline btn-sm"><Download size={13} /> Export CSV</button>
              <button type="button" onClick={() => handleExportLogs('txt')} className="btn btn-outline btn-sm"><Download size={13} /> Export TXT</button>
            </div>
          </div>

          <form onSubmit={(e) => { e.preventDefault(); setOpLogsPage(1); loadOpLogs(1, logFilters); }} className="mb-4 grid gap-3 md:grid-cols-6">
            <input className="field" placeholder="Backup ID" value={logFilters.backup_id} onChange={(e) => setLogFilters((f) => ({ ...f, backup_id: e.target.value }))} />
            <input className="field" placeholder="Search message..." value={logFilters.search} onChange={(e) => setLogFilters((f) => ({ ...f, search: e.target.value }))} />
            <select className="field" value={logFilters.destination} onChange={(e) => setLogFilters((f) => ({ ...f, destination: e.target.value }))}>
              <option value="all">All Destinations</option>
              <option value="vps">VPS</option>
              <option value="local">Local PC</option>
              <option value="usb">USB</option>
              <option value="system">System</option>
            </select>
            <select className="field" value={logFilters.result} onChange={(e) => setLogFilters((f) => ({ ...f, result: e.target.value }))}>
              <option value="all">All Results</option>
              <option value="success">Success</option>
              <option value="failure">Failure</option>
              <option value="pending">Pending</option>
            </select>
            <input type="date" className="field" value={logFilters.date_from} onChange={(e) => setLogFilters((f) => ({ ...f, date_from: e.target.value }))} />
            <button type="submit" className="btn btn-ink h-11">Apply</button>
          </form>

          <div className="overflow-x-auto">
            <table className="w-full min-w-[900px] text-left text-xs">
              <thead>
                <tr className="border-b border-line text-[11px] uppercase tracking-wide text-muted">
                  <th className="py-2.5 pr-3">Timestamp</th>
                  <th className="py-2.5 pr-3">Destination</th>
                  <th className="py-2.5 pr-3">Event</th>
                  <th className="py-2.5 pr-3">Backup ID</th>
                  <th className="py-2.5 pr-3">Result</th>
                  <th className="py-2.5">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line/60">
                {logsLoading ? (
                  <tr><td colSpan={6} className="py-8 text-center text-muted">Loading logs…</td></tr>
                ) : opLogs.length === 0 ? (
                  <tr><td colSpan={6} className="py-8 text-center text-muted">No backup activity logs match your filters.</td></tr>
                ) : (
                  opLogs.map((log) => (
                    <tr key={log.id} className="hover:bg-paper/60">
                      <td className="py-2.5 pr-3 whitespace-nowrap text-muted">{formatDate(log.created_at)}</td>
                      <td className="py-2.5 pr-3 uppercase font-semibold">{log.destination}</td>
                      <td className="py-2.5 pr-3 font-mono text-[11px]">{log.event_type}</td>
                      <td className="py-2.5 pr-3 font-mono text-[11px] text-muted">{log.backup_id || '—'}</td>
                      <td className="py-2.5 pr-3"><StatusBadge value={log.result} /></td>
                      <td className="py-2.5 text-ink">
                        {log.error_code && <span className="mr-1.5 font-mono text-[10px] font-semibold text-danger">[{log.error_code}]</span>}
                        {log.message}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
          {opLogsTotalPages > 1 && (
            <div className="mt-4 flex items-center justify-between text-xs text-muted">
              <span>Page {opLogsPage} of {opLogsTotalPages}</span>
              <div className="flex gap-2">
                <button type="button" className="btn btn-outline btn-sm" disabled={opLogsPage <= 1} onClick={() => { const p = opLogsPage - 1; setOpLogsPage(p); loadOpLogs(p, logFilters); }}>Previous</button>
                <button type="button" className="btn btn-outline btn-sm" disabled={opLogsPage >= opLogsTotalPages} onClick={() => { const p = opLogsPage + 1; setOpLogsPage(p); loadOpLogs(p, logFilters); }}>Next</button>
              </div>
            </div>
          )}
        </div>
      )}

      {/* TAB 3: SCHEDULE & SEPARATE RETENTION */}
      {activeTab === 'schedule' && (
        <div className="grid gap-6 lg:grid-cols-2">
          <form onSubmit={handleSaveSchedule} className="card space-y-4 p-6">
            <div className="flex items-center gap-2 border-b border-line pb-3">
              <Clock size={18} className="text-terracotta" />
              <h2 className="font-serif text-2xl text-ink">Automatic Daily Backup</h2>
            </div>
            <label className="flex items-center justify-between rounded-lg border border-line bg-paper p-3 text-sm">
              <span>Enable automatic daily backup</span>
              <input type="checkbox" checked={scheduleForm.enabled} onChange={(e) => setScheduleForm((s) => ({ ...s, enabled: e.target.checked }))} className="h-4 w-4 accent-terracotta" />
            </label>
            <div className="grid gap-4 sm:grid-cols-2">
              <div><label className="label">Daily Execution Time</label><input type="time" className="field" value={scheduleForm.daily_time} onChange={(e) => setScheduleForm((s) => ({ ...s, daily_time: e.target.value }))} /></div>
              <div><label className="label">Timezone</label><input className="field" value={scheduleForm.timezone_name} onChange={(e) => setScheduleForm((s) => ({ ...s, timezone_name: e.target.value }))} /></div>
            </div>
            <button type="submit" className="btn btn-primary btn-sm" disabled={busyAction === 'schedule'}><Save size={14} /> Save Schedule</button>
          </form>

          <form onSubmit={handleSaveRetention} className="card space-y-4 p-6">
            <div className="flex items-center gap-2 border-b border-line pb-3">
              <HardDrive size={18} className="text-terracotta" />
              <h2 className="font-serif text-2xl text-ink">Per-Destination Retention Policies</h2>
            </div>
            <div>
              <label className="label">VPS Daily Retention (Presets)</label>
              <div className="mb-2 flex flex-wrap gap-2">
                {RETENTION_PRESETS.map((days) => (
                  <button key={days} type="button" onClick={() => setRetentionForm((r) => ({ ...r, keep_daily_days: days }))} className={`chip ${Number(retentionForm.keep_daily_days) === days ? 'chip-active' : ''}`}>
                    {days} days
                  </button>
                ))}
              </div>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <div><label className="label">VPS Min Verified</label><input type="number" min={1} className="field" value={retentionForm.min_verified_snapshots} onChange={(e) => setRetentionForm((r) => ({ ...r, min_verified_snapshots: Number(e.target.value) }))} /></div>
              <div><label className="label">VPS Weekly / Monthly</label><input type="number" min={0} className="field" value={retentionForm.keep_weekly_count} onChange={(e) => setRetentionForm((r) => ({ ...r, keep_weekly_count: Number(e.target.value) }))} /></div>
              <div><label className="label">Local PC Retention (Days)</label><input type="number" min={1} className="field" value={destConfig.local_retention_days} onChange={(e) => setDestConfig((d) => ({ ...d, local_retention_days: Number(e.target.value) }))} /></div>
              <div><label className="label">USB Retention (Days)</label><input type="number" min={1} className="field" value={destConfig.usb_retention_days} onChange={(e) => setDestConfig((d) => ({ ...d, usb_retention_days: Number(e.target.value) }))} /></div>
            </div>
            <div className="flex flex-wrap gap-2.5 pt-2">
              <button type="submit" className="btn btn-ink btn-sm" disabled={busyAction === 'retention'}><Save size={14} /> Save Policies</button>
              <button type="button" onClick={handlePreviewCleanup} className="btn btn-outline btn-sm" disabled={busyAction === 'cleanup_preview'}><Play size={14} /> Apply Retention Policy (Dry Run)</button>
            </div>
          </form>
        </div>
      )}

      {/* TAB 4: NOTIFICATIONS */}
      {activeTab === 'notifications' && (
        <div className="card p-6">
          <div className="mb-4 flex items-center justify-between border-b border-line pb-3">
            <div className="flex items-center gap-2"><Bell size={18} className="text-terracotta" /><h2 className="font-serif text-2xl text-ink">Backup Notifications</h2></div>
            <button type="button" onClick={handleMarkAllRead} className="btn btn-outline btn-sm"><CheckCheck size={14} /> Mark All Read</button>
          </div>
          {notifications.length === 0 ? (
            <p className="py-8 text-center text-sm text-muted">No backup notifications yet.</p>
          ) : (
            <div className="divide-y divide-line/60">
              {notifications.map((n) => (
                <div key={n.id} className={`flex items-start gap-3 py-3.5 ${n.is_read || n.is_resolved ? 'opacity-75' : ''}`}>
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <p className="text-sm font-semibold text-ink">{n.title}</p>
                        {Number(n.occurrence_count || 1) > 1 && (
                          <span className="tag">×{n.occurrence_count} occurrences</span>
                        )}
                        {n.is_resolved && (
                          <span className="inline-flex items-center rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-emerald-700">Resolved</span>
                        )}
                      </div>
                      <span className="text-[11px] text-faint">
                        {formatDate(n.last_occurred_at || n.created_at)}
                      </span>
                    </div>
                    <p className="mt-0.5 text-xs text-muted">{n.message}</p>
                    {n.first_occurred_at && n.last_occurred_at && n.first_occurred_at !== n.last_occurred_at && (
                      <p className="mt-1 text-[10px] text-faint">
                        First seen: {formatDate(n.first_occurred_at)} • Latest: {formatDate(n.last_occurred_at)}
                        {n.backup_id ? ` • Latest Backup: ${n.backup_id}` : ''}
                      </p>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* CREATE MULTI-DESTINATION MODAL */}
      {createModalOpen && (
        <ModalShell
          title="Start Selected Backups"
          subtitle="Each selected destination runs independently using one consistent logical snapshot."
          onClose={() => setCreateModalOpen(false)}
        >
          <form onSubmit={handleStartSelectedBackups} className="space-y-4 text-xs">
            <ul className="space-y-1.5 rounded-lg border border-line bg-paper p-4 text-ink">
              <li>VPS Backup: <strong>{selectedDest.vps ? 'YES' : 'Skipped'}</strong></li>
              <li>Local Windows 11 Computer: <strong>{selectedDest.local ? (destConfig.local_folder_path || 'Selected (pending path)') : 'Skipped'}</strong></li>
              <li>USB Pendrive: <strong>{selectedDest.usb ? (destConfig.usb_drive_letter || 'Selected (pending drive)') : 'Skipped'}</strong></li>
            </ul>
            {(selectedDest.local && !agentConnected) && (
              <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-amber-900">
                Windows 11 Backup Agent is not connected right now. Other selected destinations will proceed; Local sync will queue cleanly as Pending.
              </div>
            )}
            <label className="flex items-start gap-2.5 text-ink">
              <input type="checkbox" checked={createConfirmed} onChange={(e) => setCreateConfirmed(e.target.checked)} className="mt-0.5 h-4 w-4 accent-terracotta" />
              <span>I confirm starting backup jobs for the selected destination(s).</span>
            </label>
            <div className="flex justify-end gap-2.5 pt-2">
              <button type="button" className="btn btn-outline btn-sm" onClick={() => setCreateModalOpen(false)}>Cancel</button>
              <button type="submit" className="btn btn-primary btn-sm" disabled={!createConfirmed || busyAction === 'create'}>
                {busyAction === 'create' ? 'Starting…' : 'Confirm & Start'}
              </button>
            </div>
          </form>
        </ModalShell>
      )}

      {/* DETAIL MODAL */}
      {detailModal && (
        <ModalShell title="Backup Manifest Details" subtitle={detailModal.backup?.backup_id} maxWidth="max-w-2xl" onClose={() => setDetailModal(null)}>
          <div className="space-y-4 text-xs">
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="rounded-lg border border-line bg-paper p-3"><p className="text-muted">Status</p><div className="mt-1"><StatusBadge value={detailModal.backup?.status} /></div></div>
              <div className="rounded-lg border border-line bg-paper p-3"><p className="text-muted">Size</p><p className="mt-1 font-semibold">{formatBytes(detailModal.backup?.size_bytes)}</p></div>
            </div>
            {detailModal.backup?.error_summary && (
              <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-danger">{detailModal.backup.error_summary}</div>
            )}
          </div>
        </ModalShell>
      )}

      {/* RESTORE MODAL */}
      {restoreTarget && (
        <ModalShell title="Restore Backup" subtitle={restoreTarget.backup_id} onClose={() => setRestoreTarget(null)}>
          <form onSubmit={handleRestoreSubmit} className="space-y-3 text-xs">
            <select className="field" value={restoreForm.mode} onChange={(e) => setRestoreForm((f) => ({ ...f, mode: e.target.value }))}>
              <option value="isolated">Isolated Test Restore (Safe)</option>
              <option value="production">Production Disaster Recovery</option>
            </select>
            {restoreForm.mode === 'production' && (
              <input className="field font-mono" placeholder="Type RESTORE_PRODUCTION" value={restoreForm.confirm_phrase} onChange={(e) => setRestoreForm((f) => ({ ...f, confirm_phrase: e.target.value }))} required />
            )}
            <input type="password" className="field" placeholder="Administrator password" value={restoreForm.confirm_password} onChange={(e) => setRestoreForm((f) => ({ ...f, confirm_password: e.target.value }))} required />
            <label className="flex items-center gap-2"><input type="checkbox" checked={restoreForm.confirmed} onChange={(e) => setRestoreForm((f) => ({ ...f, confirmed: e.target.checked }))} className="accent-terracotta" /> I confirm this restore operation.</label>
            <div className="flex justify-end gap-2"><button type="button" className="btn btn-outline btn-sm" onClick={() => setRestoreTarget(null)}>Cancel</button><button type="submit" className="btn btn-primary btn-sm" disabled={!restoreForm.confirmed || busyAction === 'restore'}>Confirm Restore</button></div>
          </form>
        </ModalShell>
      )}

      {/* DELETE BACKUP LOG CONFIRMATION MODAL (No password required; 30-second Undo) */}
      {deleteTarget && (
        <DeleteConfirmationModal
          title="Confirm Deletion"
          message={`Are you sure you want to delete this log (${deleteTarget.backup_id})? You will have 30 seconds to undo this operation after confirmation. Actual backup files, Restic snapshots, and local/USB copies will not be deleted.`}
          cancelText="Cancel"
          confirmText="Yes, Delete"
          loading={busyAction === 'delete'}
          onCancel={() => setDeleteTarget(null)}
          onConfirm={handleDeleteSubmit}
        >
          <div className="rounded-lg border border-line bg-white/80 p-3 text-[11px] space-y-1 text-muted">
            <div className="flex justify-between gap-2">
              <span>Backup ID:</span>
              <span className="font-mono font-semibold text-ink break-all text-right">{deleteTarget.backup_id}</span>
            </div>
            <div className="flex justify-between gap-2">
              <span>Status:</span>
              <span className="font-semibold text-ink capitalize">{String(deleteTarget.status || '').replaceAll('_', ' ')}</span>
            </div>
            <div className="flex justify-between gap-2">
              <span>Size:</span>
              <span className="font-semibold text-ink">{deleteTarget.size_bytes > 0 ? formatBytes(deleteTarget.size_bytes) : 'Not generated'}</span>
            </div>
            {deleteTarget.created_at && (
              <div className="flex justify-between gap-2">
                <span>Created:</span>
                <span className="font-semibold text-ink">{new Date(deleteTarget.created_at).toLocaleString('en-GB')}</span>
              </div>
            )}
          </div>
        </DeleteConfirmationModal>
      )}

      {/* RETENTION DRY-RUN MODAL */}
      {cleanupPreview && (
        <ModalShell title="Retention Policy Preview (Dry Run)" onClose={() => setCleanupPreview(null)}>
          <form onSubmit={handleExecuteCleanup} className="space-y-3 text-xs">
            <div className="grid grid-cols-3 gap-2 text-center">
              <div className="rounded border border-line bg-paper p-2"><p className="text-muted">Delete</p><p className="font-serif text-lg">{cleanupPreview.to_delete_count}</p></div>
              <div className="rounded border border-line bg-paper p-2"><p className="text-muted">Keep</p><p className="font-serif text-lg">{cleanupPreview.kept_count}</p></div>
              <div className="rounded border border-line bg-paper p-2"><p className="text-muted">Freed</p><p className="font-serif text-lg">{formatBytes(cleanupPreview.bytes_to_free)}</p></div>
            </div>
            {cleanupPreview.to_delete_count > 0 && (
              <>
                <input type="password" className="field" placeholder="Administrator password" value={cleanupPassword} onChange={(e) => setCleanupPassword(e.target.value)} required />
                <label className="flex items-center gap-2"><input type="checkbox" checked={cleanupConfirmed} onChange={(e) => setCleanupConfirmed(e.target.checked)} className="accent-terracotta" /> I confirm removing the expired snapshots.</label>
              </>
            )}
            <div className="flex justify-end gap-2">
              <button type="button" className="btn btn-outline btn-sm" onClick={() => setCleanupPreview(null)}>Close</button>
              {cleanupPreview.to_delete_count > 0 && <button type="submit" className="btn h-9 bg-danger px-4 text-xs text-white" disabled={!cleanupConfirmed || !cleanupPassword || busyAction === 'cleanup_exec'}>Confirm Cleanup</button>}
            </div>
          </form>
        </ModalShell>
      )}
    </div>
  );
}

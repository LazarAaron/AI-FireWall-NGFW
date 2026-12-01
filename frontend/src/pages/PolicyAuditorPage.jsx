import { useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  Download,
  FileSpreadsheet,
  FileSearch,
  Info,
  Play,
  Search,
  Upload,
  X,
} from 'lucide-react';
import { auditLogs } from '../services/api';
import {
  UCI_AUDIT_COLUMNS,
  formatBytes,
  summarizeAuditResults,
  validateCsvFileSelection,
} from '../utils/policyAuditorUtils';
import {
  AccessibleTable,
  Button,
  EmptyState,
  ErrorState,
  LoadingState,
  MetricCard,
  PageHeader,
  SectionCard,
  StatusBadge,
} from '../components/ui';

function downloadBlob(content, filename, mimeType) {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}

export function PolicyAuditorPage({ systemStatus }) {
  const [selectedFile, setSelectedFile] = useState(null);
  const [fileError, setFileError] = useState(null);
  const [dragActive, setDragActive] = useState(false);

  const [auditState, setAuditState] = useState({ loading: false, data: null, error: null });
  const [csvExporting, setCsvExporting] = useState(false);
  const [exportError, setExportError] = useState(null);

  const [searchQuery, setSearchQuery] = useState('');
  const [actionFilter, setActionFilter] = useState('all');

  const fileInputRef = useRef(null);
  const abortRef = useRef(null);

  useEffect(() => () => abortRef.current?.abort(), []);

  const handleFileChosen = (file) => {
    setExportError(null);
    setAuditState({ loading: false, data: null, error: null });
    const check = validateCsvFileSelection(file);
    if (!check.valid) {
      setSelectedFile(null);
      setFileError(check.error);
      return;
    }
    setFileError(null);
    setSelectedFile(file);
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setDragActive(false);
    const file = e.dataTransfer?.files?.[0];
    if (file) handleFileChosen(file);
  };

  const handleRunAudit = async () => {
    if (!selectedFile || auditState.loading) return;
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setAuditState({ loading: true, data: null, error: null });
    setExportError(null);

    try {
      const data = await auditLogs(selectedFile, {
        exportFormat: 'json',
        signal: controller.signal,
      });
      if (controller.signal.aborted) return;
      setAuditState({ loading: false, data, error: null });
    } catch (err) {
      if (err?.name === 'AbortError') return;
      setAuditState({ loading: false, data: null, error: err });
    }
  };

  const handleCancelAudit = () => {
    abortRef.current?.abort();
    abortRef.current = null;
    setAuditState((prev) => ({ ...prev, loading: false }));
  };

  const handleDownloadCsv = async () => {
    if (!selectedFile || csvExporting) return;
    setCsvExporting(true);
    setExportError(null);
    try {
      const csvText = await auditLogs(selectedFile, { exportFormat: 'csv' });
      downloadBlob(csvText, 'audit_mismatches.csv', 'text/csv;charset=utf-8');
    } catch (err) {
      setExportError(err);
    } finally {
      setCsvExporting(false);
    }
  };

  const handleDownloadJson = () => {
    if (!auditState.data) return;
    downloadBlob(
      JSON.stringify(auditState.data, null, 2),
      'audit_report.json',
      'application/json;charset=utf-8',
    );
  };

  const summary = useMemo(() => summarizeAuditResults(auditState.data), [auditState.data]);

  const filteredMismatches = useMemo(() => {
    const rows = auditState.data?.mismatches || [];
    const q = searchQuery.trim().toLowerCase();
    return rows.filter((row) => {
      if (actionFilter !== 'all' && row.ai_predicted_action !== actionFilter) {
        return false;
      }
      if (!q) return true;
      return (
        String(row.destination_port).includes(q) ||
        String(row.row_index).includes(q) ||
        String(row.ai_predicted_action).toLowerCase().includes(q)
      );
    });
  }, [auditState.data, searchQuery, actionFilter]);

  const modelVersion = systemStatus?.health?.model_version || 'v2';

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Post-Firewall Log Analysis"
        title="Firewall Policy Auditor"
        subtitle="Upload historical UCI-format firewall CSV logs to POST /api/v1/audit-logs to identify static 'allow' rules where the Stage 1 model predicts drop, deny, or reset-both with >85% confidence."
        actions={<StatusBadge tone="info">Model: {modelVersion.toUpperCase()} Stage 1</StatusBadge>}
      />

      <div
        role="note"
        className="flex items-start gap-2.5 rounded-xl border border-[#BAE6FD] bg-[#E0F2FE]/70 p-4 text-xs text-[#075985]"
      >
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-[#0284C7]" aria-hidden="true" />
        <span>
          <strong>Post-Firewall Log Analysis Only:</strong> This tool audits historical firewall log
          exports and outputs non-executable advisory <code className="font-mono-tabular">iptables</code>{' '}
          rules. Maximum file size: <strong>5 MB</strong>; maximum rows: <strong>5,000</strong>.
        </span>
      </div>

      {/* Upload Card */}
      <SectionCard
        title="1. Upload UCI Firewall CSV Log"
        subtitle="Drag and drop a UTF-8 .csv file or use the keyboard-accessible file picker"
      >
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragActive(true);
          }}
          onDragLeave={() => setDragActive(false)}
          onDrop={handleDrop}
          className={`flex flex-col items-center justify-center rounded-xl border-2 border-dashed p-8 text-center transition-colors ${
            dragActive
              ? 'border-[#2563EB] bg-[#E8EDFF]/60'
              : 'border-[#B9C8EA] bg-[#F8FAFF]'
          }`}
        >
          <Upload className="h-8 w-8 text-[#2563EB]" aria-hidden="true" />
          <p className="mt-3 text-sm font-semibold text-[#18243B]">
            Drop your firewall log CSV here
          </p>
          <p className="mt-1 text-xs text-[#4C5D7A]">
            Accepts UTF-8 <code className="font-mono-tabular">.csv</code> files up to 5 MB and 5,000 rows
          </p>

          <input
            ref={fileInputRef}
            id="csv-upload-input"
            type="file"
            accept=".csv,text/csv"
            aria-label="Upload UCI firewall CSV file"
            className="sr-only"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) handleFileChosen(f);
            }}
          />

          <div className="mt-4 flex flex-wrap items-center justify-center gap-2.5">
            <Button
              variant="secondary"
              size="sm"
              onClick={() => fileInputRef.current?.click()}
            >
              <FileSpreadsheet className="h-4 w-4" aria-hidden="true" />
              Choose CSV File
            </Button>

            {selectedFile && (
              <Button
                variant="primary"
                size="sm"
                onClick={handleRunAudit}
                disabled={auditState.loading}
              >
                <Play className="h-4 w-4" aria-hidden="true" />
                {auditState.loading ? 'Auditing Logs...' : 'Run Policy Audit'}
              </Button>
            )}

            {auditState.loading && (
              <Button variant="ghost" size="sm" onClick={handleCancelAudit}>
                <X className="h-4 w-4" aria-hidden="true" />
                Cancel
              </Button>
            )}
          </div>

          {selectedFile && (
            <div className="mt-4 inline-flex items-center gap-2 rounded-lg border border-[#DBE3F4] bg-white px-3.5 py-2 text-xs text-[#18243B]">
              <span className="font-mono-tabular font-semibold">{selectedFile.name}</span>
              <span className="text-[#4C5D7A]">({formatBytes(selectedFile.size)})</span>
            </div>
          )}
        </div>

        {fileError && (
          <div role="alert" className="mt-4">
            <ErrorState title="Invalid CSV selection" message={fileError} />
          </div>
        )}

        <details className="mt-4 rounded-lg border border-[#DBE3F4] bg-white p-3.5 text-xs">
          <summary className="cursor-pointer font-semibold text-[#18243B]">
            Required UCI CSV Columns (12 columns)
          </summary>
          <div className="mt-2.5 flex flex-wrap gap-1.5">
            {UCI_AUDIT_COLUMNS.map((col) => (
              <code
                key={col}
                className="rounded bg-[#F3F6FF] px-2 py-1 font-mono-tabular text-[11px] text-[#1C2949]"
              >
                {col}
              </code>
            ))}
          </div>
        </details>
      </SectionCard>

      {auditState.loading && (
        <LoadingState message="Uploading CSV and running Stage 1 post-firewall policy audit..." />
      )}

      {auditState.error && (
        <ErrorState
          title="Policy audit failed"
          message={auditState.error.message}
          onRetry={selectedFile ? handleRunAudit : undefined}
        />
      )}

      {!auditState.loading && !auditState.error && !auditState.data && (
        <SectionCard title="2. Audit Findings">
          <EmptyState
            icon={FileSearch}
            title="No CSV audit run yet"
            description="Select a valid UCI-format firewall CSV above and run the audit to inspect static-allow mismatches, risky destination ports, and exportable reports."
          />
        </SectionCard>
      )}

      {auditState.data && summary && (
        <>
          <section aria-label="Audit summary metrics" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <MetricCard
              label="Total Rows Scanned"
              value={summary.totalScanned.toLocaleString()}
              sublabel="Processed by /api/v1/audit-logs"
              icon={FileSpreadsheet}
              accent="blue"
            />
            <MetricCard
              label="Policy Mismatches"
              value={summary.mismatchCount.toLocaleString()}
              sublabel="Static allow vs AI block (>85% conf)"
              badgeText={summary.mismatchCount > 0 ? 'Review Recommended' : 'No Mismatches'}
              badgeTone={summary.mismatchCount > 0 ? 'warning' : 'success'}
              icon={AlertTriangle}
              accent="coral"
            />
            <MetricCard
              label="AI Action Breakdown"
              value={`drop:${summary.actionCounts.drop || 0} · deny:${summary.actionCounts.deny || 0}`}
              sublabel={`reset-both: ${summary.actionCounts['reset-both'] || 0}`}
              accent="indigo"
            />
            <MetricCard
              label="Mismatch Severity"
              value={`Crit:${summary.severityCounts.Critical} · Med:${summary.severityCounts.Medium}`}
              sublabel={`Low: ${summary.severityCounts.Low}`}
              accent="teal"
            />
          </section>

          {exportError && (
            <ErrorState title="Export failed" message={exportError.message} />
          )}

          <SectionCard
            title="2. Flagged Static-Allow Loopholes"
            subtitle="All iptables suggestions below are non-executable recommendations requiring human review"
            action={
              <div className="flex flex-wrap items-center gap-2">
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={handleDownloadCsv}
                  disabled={csvExporting}
                >
                  <Download className="h-3.5 w-3.5" aria-hidden="true" />
                  {csvExporting ? 'Exporting CSV...' : 'Export CSV'}
                </Button>
                <Button variant="subtle" size="sm" onClick={handleDownloadJson}>
                  <Download className="h-3.5 w-3.5" aria-hidden="true" />
                  Export JSON
                </Button>
              </div>
            }
          >
            {auditState.data.top_risky_ports?.length > 0 && (
              <div className="mb-4 flex flex-wrap items-center gap-2">
                <span className="text-xs font-semibold text-[#18243B]">Top Risky Ports:</span>
                {auditState.data.top_risky_ports.map((item) => (
                  <StatusBadge key={item.port} tone="warning">
                    Port {item.port}: {item.count}
                  </StatusBadge>
                ))}
              </div>
            )}

            <div className="mb-4 grid gap-3 sm:grid-cols-2">
              <div className="relative">
                <label htmlFor="audit-search" className="sr-only">
                  Search audit findings
                </label>
                <Search
                  className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#4C5D7A]"
                  aria-hidden="true"
                />
                <input
                  id="audit-search"
                  type="search"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Filter by port, row index, or action..."
                  className="w-full rounded-lg border border-[#CBD5E1] bg-white py-2 pl-9 pr-3 text-xs text-[#18243B]"
                />
              </div>

              <div>
                <label htmlFor="audit-action-filter" className="sr-only">
                  Filter by AI predicted action
                </label>
                <select
                  id="audit-action-filter"
                  value={actionFilter}
                  onChange={(e) => setActionFilter(e.target.value)}
                  className="w-full rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 text-xs text-[#18243B]"
                >
                  <option value="all">All AI Predicted Actions</option>
                  <option value="drop">drop</option>
                  <option value="deny">deny</option>
                  <option value="reset-both">reset-both</option>
                </select>
              </div>
            </div>

            <AccessibleTable
              caption="Post-firewall static-allow audit mismatches"
              rowKey={(r) => `${r.row_index}-${r.destination_port}`}
              rows={filteredMismatches}
              emptyMessage="No static-allow mismatches matched the current filter."
              columns={[
                { key: 'row_index', label: 'Row', align: 'right' },
                { key: 'destination_port', label: 'Dst Port', align: 'right' },
                { key: 'static_action', label: 'Static Action', mono: true },
                {
                  key: 'ai_predicted_action',
                  label: 'AI Predicted',
                  mono: true,
                  render: (r) => <StatusBadge tone="danger">{r.ai_predicted_action}</StatusBadge>,
                },
                {
                  key: 'confidence',
                  label: 'Confidence',
                  align: 'right',
                  render: (r) => `${(Number(r.confidence) * 100).toFixed(1)}%`,
                },
                {
                  key: 'threat_score',
                  label: 'Threat',
                  align: 'right',
                  render: (r) => `${r.threat_score}/100`,
                },
                {
                  key: 'iptables_rule',
                  label: 'Non-Executable Advisory Rule',
                  mono: true,
                  render: (r) => (
                    <span className="block max-w-md truncate text-xs text-[#4C5D7A]" title={r.iptables_rule}>
                      {r.iptables_rule}
                    </span>
                  ),
                },
              ]}
            />
          </SectionCard>
        </>
      )}
    </div>
  );
}

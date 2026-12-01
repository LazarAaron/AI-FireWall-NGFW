export const MAX_CSV_UPLOAD_BYTES = 5 * 1024 * 1024; // 5 MB backend limit

export const UCI_AUDIT_COLUMNS = [
  'Source Port / source_port',
  'Destination Port / destination_port',
  'NAT Source Port / nat_source_port',
  'NAT Destination Port / nat_destination_port',
  'Bytes / bytes',
  'Bytes Sent / bytes_sent',
  'Bytes Received / bytes_received',
  'Packets / packets',
  'pkts_sent',
  'pkts_received',
  'Elapsed Time (sec) / elapsed_time_sec',
  'Action / action',
];

export function validateCsvFileSelection(file) {
  if (!file) {
    return { valid: false, error: 'Please select a .csv file to audit.' };
  }
  const name = String(file.name || '').trim();
  if (!name.toLowerCase().endsWith('.csv')) {
    return { valid: false, error: 'Only .csv files are accepted by /api/v1/audit-logs.' };
  }
  if (typeof file.size === 'number' && file.size === 0) {
    return { valid: false, error: 'Selected CSV file is empty (0 bytes).' };
  }
  if (typeof file.size === 'number' && file.size > MAX_CSV_UPLOAD_BYTES) {
    return {
      valid: false,
      error: `File size (${(file.size / (1024 * 1024)).toFixed(2)} MB) exceeds the 5 MB backend limit.`,
    };
  }
  return { valid: true, error: null };
}

export function formatBytes(bytes) {
  if (typeof bytes !== 'number' || Number.isNaN(bytes)) return '—';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

/**
 * Derive transparent summary counts strictly from actual AuditLogsResponse mismatches.
 */
export function summarizeAuditResults(auditData) {
  if (!auditData) return null;
  const mismatches = Array.isArray(auditData.mismatches) ? auditData.mismatches : [];
  const actionCounts = {};
  const severityCounts = { Critical: 0, Medium: 0, Low: 0 };

  for (const item of mismatches) {
    const action = String(item.ai_predicted_action || 'unknown');
    actionCounts[action] = (actionCounts[action] || 0) + 1;

    const score = Number(item.threat_score || 0);
    if (score >= 85) severityCounts.Critical += 1;
    else if (score >= 50) severityCounts.Medium += 1;
    else severityCounts.Low += 1;
  }

  return {
    totalScanned: Number(auditData.total_scanned || 0),
    mismatchCount: Number(auditData.mismatch_count || 0),
    actionCounts,
    severityCounts,
  };
}

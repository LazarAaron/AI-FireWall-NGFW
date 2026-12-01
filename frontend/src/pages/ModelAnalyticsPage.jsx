import { useCallback, useEffect, useMemo, useState } from 'react';
import { AlertTriangle, BarChart3, CheckCircle2, Info } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { getMetrics } from '../services/api';
import {
  extractPerClassMetrics,
  formatPct,
  formatSupport,
  normalizeConfusionMatrix,
} from '../utils/modelAnalyticsUtils';
import {
  AccessibleTable,
  ChartContainer,
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
  SectionCard,
  StatusBadge,
} from '../components/ui';

function fmt(val, digits = 4) {
  if (typeof val !== 'number' || Number.isNaN(val)) return '—';
  return val.toFixed(digits);
}

function ConfusionMatrixCard({ title, matrixEntry, fallbackLabels = [] }) {
  const normalized = normalizeConfusionMatrix(matrixEntry, fallbackLabels);
  if (!normalized) return null;
  const { labels, matrix } = normalized;

  return (
    <SectionCard
      title={title}
      subtitle="OFFICIAL TEST RESULTS — Actual (rows) vs Predicted (columns)"
    >
      <div className="overflow-x-auto rounded-lg border border-[#DBE3F4]">
        <table className="min-w-full border-collapse text-left text-xs">
          <caption className="sr-only">{title}</caption>
          <thead className="bg-[#F3F6FF] font-semibold text-[#4C5D7A]">
            <tr>
              <th scope="col" className="border-b border-r border-[#DBE3F4] px-3 py-2">
                Actual \ Pred
              </th>
              {labels.map((lbl) => (
                <th
                  key={lbl}
                  scope="col"
                  className="border-b border-[#DBE3F4] px-3 py-2 text-right font-mono-tabular"
                >
                  {lbl}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-[#EEF2FB] bg-white text-[#18243B]">
            {matrix.map((row, rowIdx) => (
              <tr key={labels[rowIdx] || rowIdx} className="hover:bg-[#F8FAFF]">
                <th
                  scope="row"
                  className="border-r border-[#DBE3F4] bg-[#F8FAFF] px-3 py-2 font-semibold text-[#18243B]"
                >
                  {labels[rowIdx] || `Class ${rowIdx}`}
                </th>
                {row.map((cell, colIdx) => {
                  const isDiag = rowIdx === colIdx;
                  return (
                    <td
                      key={colIdx}
                      className={`px-3 py-2 text-right font-mono-tabular ${
                        isDiag ? 'bg-[#E8EDFF]/70 font-semibold text-[#1C2949]' : ''
                      }`}
                    >
                      {typeof cell === 'number' ? cell.toLocaleString() : String(cell)}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </SectionCard>
  );
}

export function ModelAnalyticsPage() {
  const [state, setState] = useState({ loading: true, data: null, error: null });
  const [selectedStage, setSelectedStage] = useState('stage2');
  const [selectedCandidate, setSelectedCandidate] = useState('v2_stage2_B_tuned');

  const loadMetrics = useCallback(async (signal) => {
    setState((prev) => ({ ...prev, loading: true, error: null }));
    try {
      const data = await getMetrics(signal);
      setState({ loading: false, data, error: null });
    } catch (err) {
      if (err?.name === 'AbortError') return;
      setState({ loading: false, data: null, error: err });
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    loadMetrics(controller.signal);
    return () => controller.abort();
  }, [loadMetrics]);

  const stage1Rows = useMemo(() => {
    const s1 = state.data?.official_test_metrics?.stage1 || {};
    return Object.entries(s1).map(([name, m]) => ({
      candidate: name,
      accuracy: m.accuracy,
      macro_f1: m.macro_f1,
      reset_both_recall: m.reset_both_recall,
      if_alerts_per_1000_allow: m.if_alerts_per_1000_allow,
      single_flow_latency_ms: m.single_flow_latency_ms,
      accuracyPct: Number(((m.accuracy || 0) * 100).toFixed(2)),
      macroF1Pct: Number(((m.macro_f1 || 0) * 100).toFixed(2)),
    }));
  }, [state.data]);

  const stage2Rows = useMemo(() => {
    const s2 = state.data?.official_test_metrics?.stage2 || {};
    return Object.entries(s2).map(([name, m]) => ({
      candidate: name,
      accuracy: m.accuracy,
      macro_f1: m.macro_f1,
      binary_attack_recall: m.binary_attack_recall,
      normal_fpr: m.normal_fpr,
      binary_ece: m.binary_ece,
      frozen_tau_star: m.frozen_tau_star,
      single_flow_latency_ms: m.single_flow_latency_ms,
      macroF1Pct: Number(((m.macro_f1 || 0) * 100).toFixed(2)),
      attackRecallPct: Number(((m.binary_attack_recall || 0) * 100).toFixed(2)),
      normalFprPct: Number(((m.normal_fpr || 0) * 100).toFixed(2)),
    }));
  }, [state.data]);

  const perClassResult = useMemo(
    () => extractPerClassMetrics(state.data, selectedStage, selectedCandidate),
    [state.data, selectedStage, selectedCandidate],
  );
  const candidateOptions = perClassResult.candidates;
  const perClassRows = perClassResult.rows;

  useEffect(() => {
    if (
      perClassResult.activeCandidate &&
      perClassResult.activeCandidate !== selectedCandidate
    ) {
      setSelectedCandidate(perClassResult.activeCandidate);
    }
  }, [perClassResult.activeCandidate, selectedCandidate]);

  const stage1Labels = useMemo(
    () =>
      extractPerClassMetrics(state.data, 'stage1', 'v2_stage1_full_15').rows.map(
        (r) => r.class_name,
      ),
    [state.data],
  );
  const stage2Labels = useMemo(
    () =>
      extractPerClassMetrics(state.data, 'stage2', 'v2_stage2_B_tuned').rows.map(
        (r) => r.class_name,
      ),
    [state.data],
  );

  const confusionMatrices = state.data?.official_test_metrics?.confusion_matrices || {};
  const limitations = state.data?.known_limitations || [];

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Scientific Evaluation & Calibration"
        title="Model Analytics"
        subtitle="Official holdout test comparison across v1 baselines and frozen v2 candidates, sourced directly from GET /api/v1/metrics."
        actions={<StatusBadge tone="dark">OFFICIAL TEST RESULTS</StatusBadge>}
      />

      <div
        role="note"
        className="rounded-xl border border-[#FDE68A] bg-[#FEF3C7]/70 p-4 text-sm text-[#78350F]"
      >
        <div className="flex items-start gap-3">
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-[#B45309]" aria-hidden="true" />
          <div className="space-y-1.5 text-xs leading-relaxed">
            <p className="text-sm font-semibold text-[#78350F]">
              OFFICIAL TEST RESULTS — Mandatory Scientific Disclaimers
            </p>
            <ul className="list-disc space-y-1 pl-4">
              <li>
                <strong>Stage 1 Operational Scope:</strong> Evaluated on UCI Internet Firewall logs
                for <strong>post-firewall log auditing</strong>; pre-firewall live packet blocking
                is not established.
              </li>
              <li>
                <strong>Stage 2 Distribution Shift & False Positives:</strong> On the official
                UNSW-NB15 test partition, <code className="font-mono-tabular">v2_stage2_B_tuned</code>{' '}
                achieves <strong>Macro-F1 = 0.5449</strong> with <strong>Normal FPR = 16.05%</strong>{' '}
                (compared to ~0.64 Macro-F1 and ~4% Normal FPR under 5-fold training CV), reflecting
                known cross-partition distribution shift.
              </li>
              <li>
                <strong>Generalization Boundary:</strong> Cross-network generalization beyond UCI
                Internet Firewall and UNSW-NB15 has not been established.
              </li>
            </ul>
          </div>
        </div>
      </div>

      {state.loading && <LoadingState message="Fetching official test metrics from backend..." />}

      {state.error && (
        <ErrorState
          title="Could not load model analytics"
          message={state.error.message}
          onRetry={() => loadMetrics()}
        />
      )}

      {state.data && (
        <>
          <div className="grid gap-6 xl:grid-cols-2">
            <ChartContainer
              title="Stage 1 Policy Candidates (UCI Test)"
              subtitle="OFFICIAL TEST RESULTS — Accuracy (%) vs Macro-F1 (%)"
              ariaLabel="Stage 1 candidate accuracy and Macro-F1 comparison bar chart"
              action={<StatusBadge tone="info">Stage 1</StatusBadge>}
            >
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={stage1Rows} margin={{ top: 10, right: 16, left: 0, bottom: 10 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                  <XAxis dataKey="candidate" tick={{ fontSize: 11, fill: '#4C5D7A' }} />
                  <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: '#4C5D7A' }} unit="%" />
                  <Tooltip />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Bar dataKey="accuracyPct" name="Accuracy (%)" fill="#2563EB" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="macroF1Pct" name="Macro-F1 (%)" fill="#0D9488" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </ChartContainer>

            <ChartContainer
              title="Stage 2 Intrusion Candidates (UNSW-NB15 Test)"
              subtitle="OFFICIAL TEST RESULTS — Macro-F1 (%), Attack Recall (%), Normal FPR (%)"
              ariaLabel="Stage 2 candidate Macro-F1, attack recall, and normal false positive rate comparison"
              action={<StatusBadge tone="warning">Stage 2</StatusBadge>}
            >
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={stage2Rows} margin={{ top: 10, right: 16, left: 0, bottom: 10 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                  <XAxis dataKey="candidate" tick={{ fontSize: 11, fill: '#4C5D7A' }} />
                  <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: '#4C5D7A' }} unit="%" />
                  <Tooltip />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Bar dataKey="macroF1Pct" name="Macro-F1 (%)" fill="#2563EB" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="attackRecallPct" name="Attack Recall (%)" fill="#0D9488" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="normalFprPct" name="Normal FPR (%)" fill="#E05A54" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </ChartContainer>
          </div>

          <SectionCard
            title="Stage 1 Official Test Comparison Table"
            subtitle={`Dataset: ${state.data.datasets?.stage1 || 'UCI Internet Firewall'}`}
            action={<StatusBadge tone="success">Active: v2_stage1_full_15</StatusBadge>}
          >
            <AccessibleTable
              caption="Stage 1 official test comparison across candidates"
              rowKey={(r) => r.candidate}
              rows={stage1Rows}
              columns={[
                {
                  key: 'candidate',
                  label: 'Candidate',
                  mono: true,
                  render: (r) => (
                    <span className="inline-flex items-center gap-1.5 font-semibold">
                      {r.candidate === 'v2_stage1_full_15' && (
                        <CheckCircle2 className="h-3.5 w-3.5 text-[#0D9488]" aria-hidden="true" />
                      )}
                      {r.candidate}
                    </span>
                  ),
                },
                { key: 'accuracy', label: 'Accuracy', align: 'right', render: (r) => fmt(r.accuracy) },
                { key: 'macro_f1', label: 'Macro-F1', align: 'right', render: (r) => fmt(r.macro_f1) },
                {
                  key: 'reset_both_recall',
                  label: 'reset-both Recall',
                  align: 'right',
                  render: (r) => fmt(r.reset_both_recall),
                },
                {
                  key: 'if_alerts_per_1000_allow',
                  label: 'IF Alerts / 1k Allow',
                  align: 'right',
                  render: (r) => fmt(r.if_alerts_per_1000_allow, 2),
                },
                {
                  key: 'single_flow_latency_ms',
                  label: 'Latency (ms)',
                  align: 'right',
                  render: (r) => fmt(r.single_flow_latency_ms, 3),
                },
              ]}
            />
          </SectionCard>

          <SectionCard
            title="Stage 2 Official Test Comparison Table"
            subtitle={`Dataset: ${state.data.datasets?.stage2 || 'UNSW-NB15'}`}
            action={<StatusBadge tone="info">Active: v2_stage2_B_tuned</StatusBadge>}
          >
            <AccessibleTable
              caption="Stage 2 official test comparison across candidates"
              rowKey={(r) => r.candidate}
              rows={stage2Rows}
              columns={[
                {
                  key: 'candidate',
                  label: 'Candidate',
                  mono: true,
                  render: (r) => (
                    <span className="inline-flex items-center gap-1.5 font-semibold">
                      {r.candidate === 'v2_stage2_B_tuned' && (
                        <CheckCircle2 className="h-3.5 w-3.5 text-[#0D9488]" aria-hidden="true" />
                      )}
                      {r.candidate}
                    </span>
                  ),
                },
                { key: 'macro_f1', label: 'Macro-F1', align: 'right', render: (r) => fmt(r.macro_f1) },
                {
                  key: 'binary_attack_recall',
                  label: 'Attack Recall',
                  align: 'right',
                  render: (r) => formatPct(r.binary_attack_recall),
                },
                {
                  key: 'normal_fpr',
                  label: 'Normal FPR',
                  align: 'right',
                  render: (r) => formatPct(r.normal_fpr),
                },
                {
                  key: 'binary_ece',
                  label: 'Binary ECE',
                  align: 'right',
                  render: (r) => fmt(r.binary_ece, 4),
                },
                {
                  key: 'frozen_tau_star',
                  label: 'Threshold τ*',
                  align: 'right',
                  render: (r) => (r.frozen_tau_star != null ? fmt(r.frozen_tau_star, 2) : '—'),
                },
                {
                  key: 'single_flow_latency_ms',
                  label: 'Latency (ms)',
                  align: 'right',
                  render: (r) => fmt(r.single_flow_latency_ms, 3),
                },
              ]}
            />
          </SectionCard>

          <SectionCard
            title="Per-Class Official Test Breakdown"
            subtitle="Inspect precision, recall, F1, and support per class (OFFICIAL TEST RESULTS)"
            action={
              <div className="flex flex-wrap items-center gap-2">
                <label htmlFor="stage-filter" className="sr-only">
                  Filter by stage
                </label>
                <select
                  id="stage-filter"
                  value={selectedStage}
                  onChange={(e) => setSelectedStage(e.target.value)}
                  className="rounded-lg border border-[#CBD5E1] bg-white px-3 py-1.5 text-xs font-medium text-[#18243B]"
                >
                  <option value="stage1">Stage 1 (UCI)</option>
                  <option value="stage2">Stage 2 (UNSW-NB15)</option>
                </select>

                <label htmlFor="candidate-filter" className="sr-only">
                  Filter by candidate
                </label>
                <select
                  id="candidate-filter"
                  value={perClassResult.activeCandidate || selectedCandidate}
                  disabled={candidateOptions.length === 0}
                  onChange={(e) => setSelectedCandidate(e.target.value)}
                  className="rounded-lg border border-[#CBD5E1] bg-white px-3 py-1.5 text-xs font-medium text-[#18243B] disabled:opacity-55"
                >
                  {candidateOptions.length === 0 ? (
                    <option value="">Unavailable</option>
                  ) : (
                    candidateOptions.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))
                  )}
                </select>
              </div>
            }
          >
            {perClassResult.status !== 'ok' ? (
              <EmptyState
                icon={BarChart3}
                title="Per-class results unavailable"
                description={
                  perClassResult.message ||
                  'Official per-class breakdown is unavailable for this selection.'
                }
              />
            ) : (
              <AccessibleTable
                caption={`Per-class official test metrics for ${perClassResult.activeCandidate}`}
                rowKey={(r) => `${r.stage}-${r.candidate}-${r.class_name}`}
                rows={perClassRows}
                columns={[
                  { key: 'class_name', label: 'Class', mono: true },
                  {
                    key: 'precision',
                    label: 'Precision',
                    align: 'right',
                    render: (r) => formatPct(r.precision),
                  },
                  {
                    key: 'recall',
                    label: 'Recall',
                    align: 'right',
                    render: (r) => formatPct(r.recall),
                  },
                  {
                    key: 'f1',
                    label: 'F1 Score',
                    align: 'right',
                    render: (r) => formatPct(r.f1),
                  },
                  {
                    key: 'support',
                    label: 'Support',
                    align: 'right',
                    render: (r) => formatSupport(r.support),
                  },
                ]}
              />
            )}
          </SectionCard>

          <div className="grid gap-6 xl:grid-cols-2">
            <ConfusionMatrixCard
              title="Stage 1 Confusion Matrix (v2_stage1_full_15)"
              matrixEntry={confusionMatrices.stage1?.v2_stage1_full_15 || confusionMatrices.stage1}
              fallbackLabels={stage1Labels}
            />
            <ConfusionMatrixCard
              title="Stage 2 Confusion Matrix (v2_stage2_B_tuned)"
              matrixEntry={confusionMatrices.stage2?.v2_stage2_B_tuned || confusionMatrices.stage2}
              fallbackLabels={stage2Labels}
            />
          </div>

          <SectionCard
            title="Documented Known Limitations"
            subtitle="Directly from GET /api/v1/metrics"
            action={<BarChart3 className="h-4 w-4 text-[#2563EB]" aria-hidden="true" />}
          >
            <ul className="space-y-2.5 text-sm text-[#18243B]">
              {limitations.map((item, idx) => (
                <li
                  key={idx}
                  className="flex items-start gap-2.5 rounded-lg border border-[#EEF2FB] bg-[#F8FAFF] p-3 text-xs leading-relaxed text-[#4C5D7A]"
                >
                  <Info className="mt-0.5 h-4 w-4 shrink-0 text-[#2563EB]" aria-hidden="true" />
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          </SectionCard>
        </>
      )}
    </div>
  );
}

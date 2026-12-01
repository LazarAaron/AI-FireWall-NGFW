import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Eye,
  EyeOff,
  FlaskConical,
  HelpCircle,
  Info,
  Play,
  RotateCcw,
  Search,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Terminal,
  XCircle,
} from 'lucide-react';
import {
  getDemoScenarios,
  revealDemoScenario,
  runDemoScenario,
} from '../services/api';
import {
  Button,
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
  SectionCard,
  StatusBadge,
} from '../components/ui';

function formatPct(value, digits = 1) {
  if (typeof value !== 'number' || Number.isNaN(value)) return '—';
  return `${(value * 100).toFixed(digits)}%`;
}

function tierToTone(tier) {
  if (tier === 'Critical') return 'danger';
  if (tier === 'Medium') return 'warning';
  return 'success';
}

function getUncertaintyBadge(prediction, stage) {
  if (stage === 1) {
    if (prediction?.is_zero_day_anomaly) {
      return { tone: 'warning', label: 'Anomaly Flagged — Admin Review Recommended' };
    }
    if ((prediction?.threat_score ?? 0) >= 50) {
      return { tone: 'warning', label: 'Elevated Risk — Review Recommended' };
    }
    return { tone: 'success', label: 'Consistent Post-Firewall Policy Audit' };
  }

  const p = prediction?.calibrated_attack_probability;
  const tau = prediction?.decision_threshold ?? 0.7;
  if (typeof p !== 'number') {
    return { tone: 'neutral', label: 'Uncalibrated Model Output' };
  }
  if (Math.abs(p - tau) <= 0.15) {
    return {
      tone: 'warning',
      label: `Borderline Uncertainty (near τ = ${tau.toFixed(2)}) — Review Recommended`,
    };
  }
  if (prediction?.is_attack) {
    return { tone: 'danger', label: `Above Threshold (P(Attack) ≥ ${tau.toFixed(2)})` };
  }
  return { tone: 'success', label: `Below Threshold (P(Attack) < ${tau.toFixed(2)})` };
}

function ShapDriversList({ drivers }) {
  if (!drivers || drivers.length === 0) {
    return (
      <EmptyState
        icon={Sparkles}
        title="No SHAP attributions returned"
        description="Local SHAP values were unavailable for this prediction."
      />
    );
  }

  const maxAbs = Math.max(...drivers.map((d) => Math.abs(d.impact || 0)), 1e-6);

  return (
    <ul className="space-y-3" aria-label="Top SHAP feature attributions">
      {drivers.map((driver, idx) => {
        const impact = Number(driver.impact || 0);
        const isPositive = impact >= 0;
        const widthPct = Math.max(6, Math.round((Math.abs(impact) / maxAbs) * 100));

        return (
          <li
            key={`${driver.feature}-${idx}`}
            className="rounded-lg border border-[#DBE3F4] bg-[#F8FAFF] p-3.5"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="min-w-0">
                <p className="font-mono-tabular text-xs font-semibold text-[#18243B]">
                  {driver.feature}
                </p>
                {driver.value !== null && driver.value !== undefined && (
                  <p className="mt-0.5 text-xs text-[#4C5D7A]">
                    Input value:{' '}
                    <span className="font-mono-tabular font-medium text-[#18243B]">
                      {String(driver.value)}
                    </span>
                  </p>
                )}
              </div>
              <div className="flex items-center gap-2">
                <StatusBadge tone={isPositive ? 'info' : 'warning'}>
                  {isPositive ? 'Supports label (+)' : 'Opposes label (-)'}
                </StatusBadge>
                <span className="font-mono-tabular text-xs font-bold text-[#18243B]">
                  {impact >= 0 ? `+${impact.toFixed(4)}` : impact.toFixed(4)}
                </span>
              </div>
            </div>

            <div
              className="mt-2.5 h-2.5 w-full overflow-hidden rounded-full bg-[#E2E8F0]"
              role="img"
              aria-label={`${driver.feature} SHAP impact ${impact >= 0 ? 'positive' : 'negative'} ${Math.abs(impact).toFixed(4)}`}
            >
              <div
                className={`h-full rounded-full transition-all ${
                  isPositive ? 'bg-[#2563EB]' : 'bg-[#D97706]'
                }`}
                style={{ width: `${widthPct}%` }}
              />
            </div>
          </li>
        );
      })}
    </ul>
  );
}

export function InvestigationLabPage() {
  const [scenariosState, setScenariosState] = useState({
    loading: true,
    data: null,
    error: null,
  });
  const [selectedStage, setSelectedStage] = useState(1);
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedSampleId, setSelectedSampleId] = useState('');

  const [runState, setRunState] = useState({
    loading: false,
    data: null,
    error: null,
  });
  const [revealState, setRevealState] = useState({
    loading: false,
    data: null,
    error: null,
  });
  const [liveAnnouncement, setLiveAnnouncement] = useState('');

  const activeRunAbortRef = useRef(null);
  const activeRevealAbortRef = useRef(null);

  const loadScenarios = useCallback(async (signal) => {
    setScenariosState((prev) => ({ ...prev, loading: true, error: null }));
    try {
      const data = await getDemoScenarios(signal);
      setScenariosState({ loading: false, data, error: null });
      if (data?.stage1?.length > 0) {
        setSelectedSampleId((prev) => prev || data.stage1[0].sample_id);
      }
    } catch (err) {
      if (err?.name === 'AbortError') return;
      setScenariosState({ loading: false, data: null, error: err });
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    loadScenarios(controller.signal);
    return () => {
      controller.abort();
      activeRunAbortRef.current?.abort();
      activeRevealAbortRef.current?.abort();
    };
  }, [loadScenarios]);

  const stageScenarios = useMemo(() => {
    if (!scenariosState.data) return [];
    return selectedStage === 1
      ? scenariosState.data.stage1 || []
      : scenariosState.data.stage2 || [];
  }, [scenariosState.data, selectedStage]);

  const filteredScenarios = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return stageScenarios;
    return stageScenarios.filter(
      (s) =>
        s.title.toLowerCase().includes(q) ||
        s.description.toLowerCase().includes(q) ||
        s.category.toLowerCase().includes(q) ||
        s.sample_id.toLowerCase().includes(q),
    );
  }, [stageScenarios, searchQuery]);

  const selectedScenario = useMemo(
    () => stageScenarios.find((s) => s.sample_id === selectedSampleId) || null,
    [stageScenarios, selectedSampleId],
  );

  const cancelInFlight = useCallback(() => {
    activeRunAbortRef.current?.abort();
    activeRevealAbortRef.current?.abort();
    activeRunAbortRef.current = null;
    activeRevealAbortRef.current = null;
  }, []);

  const handleStageChange = (stageNum) => {
    if (stageNum === selectedStage) return;
    cancelInFlight();
    setSelectedStage(stageNum);
    setSearchQuery('');
    setRunState({ loading: false, data: null, error: null });
    setRevealState({ loading: false, data: null, error: null });
    const nextList =
      stageNum === 1
        ? scenariosState.data?.stage1 || []
        : scenariosState.data?.stage2 || [];
    setSelectedSampleId(nextList[0]?.sample_id || '');
    setLiveAnnouncement(`Switched to Stage ${stageNum} scenarios.`);
  };

  const handleSelectScenario = (sampleId) => {
    if (sampleId === selectedSampleId) return;
    cancelInFlight();
    setSelectedSampleId(sampleId);
    setRunState({ loading: false, data: null, error: null });
    setRevealState({ loading: false, data: null, error: null });
    setLiveAnnouncement('');
  };

  const handleReset = () => {
    cancelInFlight();
    setRunState({ loading: false, data: null, error: null });
    setRevealState({ loading: false, data: null, error: null });
    setLiveAnnouncement('Analysis cleared.');
  };

  const handleRunAnalysis = async () => {
    if (!selectedSampleId || runState.loading) return;
    cancelInFlight();

    const controller = new AbortController();
    activeRunAbortRef.current = controller;
    const targetSampleId = selectedSampleId;

    setRunState({ loading: true, data: null, error: null });
    setRevealState({ loading: false, data: null, error: null });

    try {
      const result = await runDemoScenario(targetSampleId, controller.signal);
      if (controller.signal.aborted) return;
      setRunState({ loading: false, data: result, error: null });
      const label =
        result.stage === 1
          ? result.prediction?.predicted_action
          : result.prediction?.is_attack
            ? result.prediction?.attack_family
            : 'Normal';
      setLiveAnnouncement(
        `AI analysis complete for ${result.title}. Predicted: ${label}. Ground truth remains hidden until revealed.`,
      );
    } catch (err) {
      if (err?.name === 'AbortError') return;
      setRunState({ loading: false, data: null, error: err });
      setLiveAnnouncement(`AI analysis failed: ${err?.message || 'Unknown error'}`);
    }
  };

  const handleRevealLabel = async () => {
    if (!runState.data?.run_id || !runState.data?.sample_id || revealState.loading) return;
    activeRevealAbortRef.current?.abort();
    const controller = new AbortController();
    activeRevealAbortRef.current = controller;

    setRevealState({ loading: true, data: null, error: null });
    try {
      const revealed = await revealDemoScenario(
        runState.data.sample_id,
        runState.data.run_id,
        controller.signal,
      );
      if (controller.signal.aborted) return;
      setRevealState({ loading: false, data: revealed, error: null });
      setLiveAnnouncement(
        `Actual dataset label revealed: ${revealed.actual_label}. ${revealed.comparison_explanation}`,
      );
    } catch (err) {
      if (err?.name === 'AbortError') return;
      setRevealState({ loading: false, data: null, error: err });
    }
  };

  const pred = runState.data?.prediction;
  const mitigation = runState.data?.mitigation;
  const brief = runState.data?.incident_brief;
  const uncertainty = pred ? getUncertaintyBadge(pred, runState.data.stage) : null;

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Reproducible Benchmark Investigation"
        title="Investigation Lab"
        subtitle="Run real frozen Stage 1 and Stage 2 ML pipelines on 18 curated holdout benchmark scenarios, inspect local SHAP explanations, review advisory mitigation guidance, and compare predictions against ground truth only after inference."
      />

      <div role="status" aria-live="polite" className="sr-only">
        {liveAnnouncement}
      </div>

      {scenariosState.loading && (
        <LoadingState message="Loading curated Stage 1 and Stage 2 demonstration scenarios..." />
      )}

      {scenariosState.error && (
        <ErrorState
          title="Could not load demonstration scenarios"
          message={scenariosState.error.message}
          hint="Ensure the FastAPI backend is running on http://127.0.0.1:8000."
          onRetry={() => loadScenarios()}
        />
      )}

      {scenariosState.data && (
        <>
          {/* A. Stage & B. Scenario Selection */}
          <SectionCard
            title="1. Select Pipeline Stage & Benchmark Scenario"
            subtitle={`${scenariosState.data.total} curated benchmark flows loaded from backend allowlist (ground truth concealed until reveal)`}
          >
            <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
              <div
                role="group"
                aria-label="Dataset stage selector"
                className="inline-flex flex-wrap rounded-lg border border-[#DBE3F4] bg-[#F3F6FF] p-1"
              >
                <button
                  type="button"
                  onClick={() => handleStageChange(1)}
                  aria-pressed={selectedStage === 1}
                  className={`rounded-md px-4 py-2 text-xs font-semibold transition-colors cursor-pointer ${
                    selectedStage === 1
                      ? 'bg-[#1C2949] text-white shadow-xs'
                      : 'text-[#4C5D7A] hover:text-[#18243B]'
                  }`}
                >
                  Stage 1 — Firewall Policy Audit ({scenariosState.data.stage1?.length || 0})
                </button>
                <button
                  type="button"
                  onClick={() => handleStageChange(2)}
                  aria-pressed={selectedStage === 2}
                  className={`rounded-md px-4 py-2 text-xs font-semibold transition-colors cursor-pointer ${
                    selectedStage === 2
                      ? 'bg-[#1C2949] text-white shadow-xs'
                      : 'text-[#4C5D7A] hover:text-[#18243B]'
                  }`}
                >
                  Stage 2 — Attack Detection ({scenariosState.data.stage2?.length || 0})
                </button>
              </div>

              <div className="relative w-full md:w-72">
                <label htmlFor="scenario-search" className="sr-only">
                  Search scenarios
                </label>
                <Search
                  className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#4C5D7A]"
                  aria-hidden="true"
                />
                <input
                  id="scenario-search"
                  type="search"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Filter scenarios by title or type..."
                  className="w-full rounded-lg border border-[#CBD5E1] bg-white py-2 pl-9 pr-3 text-xs text-[#18243B] placeholder:text-[#64748B]"
                />
              </div>
            </div>

            {filteredScenarios.length === 0 ? (
              <div className="mt-4">
                <EmptyState
                  icon={Search}
                  title="No matching scenarios"
                  description="Clear the search filter to view all curated benchmark flows for this stage."
                />
              </div>
            ) : (
              <div
                role="radiogroup"
                aria-label={`Stage ${selectedStage} demonstration scenarios`}
                className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3"
              >
                {filteredScenarios.map((item) => {
                  const isSelected = item.sample_id === selectedSampleId;
                  return (
                    <button
                      key={item.sample_id}
                      type="button"
                      role="radio"
                      aria-checked={isSelected}
                      onClick={() => handleSelectScenario(item.sample_id)}
                      className={`flex flex-col justify-between rounded-xl border p-4 text-left transition-all cursor-pointer ${
                        isSelected
                          ? 'border-[#2563EB] bg-[#E8EDFF]/65 ring-2 ring-[#2563EB]/30 shadow-xs'
                          : 'border-[#DBE3F4] bg-white hover:border-[#93C5FD] hover:bg-[#F8FAFF]'
                      }`}
                    >
                      <div>
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <StatusBadge tone={isSelected ? 'dark' : 'neutral'}>
                            Stage {item.stage}
                          </StatusBadge>
                          <StatusBadge tone="info">{item.category}</StatusBadge>
                        </div>
                        <p className="mt-2.5 text-sm font-semibold text-[#18243B]">
                          {item.title}
                        </p>
                        <p className="mt-1 text-xs leading-relaxed text-[#4C5D7A]">
                          {item.description}
                        </p>
                      </div>
                      <div className="mt-3 flex items-center justify-between border-t border-[#EEF2FB] pt-2.5 text-[11px] text-[#4C5D7A]">
                        <span className="font-mono-tabular">{item.sample_id}</span>
                        {isSelected && (
                          <span className="font-semibold text-[#2563EB]">Selected</span>
                        )}
                      </div>
                    </button>
                  );
                })}
              </div>
            )}

            {/* C. Inference Controls */}
            <div className="mt-5 flex flex-col gap-3 border-t border-[#EEF2FB] pt-4 sm:flex-row sm:items-center sm:justify-between">
              <div className="text-xs text-[#4C5D7A]">
                {selectedScenario ? (
                  <>
                    Ready to evaluate{' '}
                    <span className="font-semibold text-[#18243B]">{selectedScenario.title}</span>{' '}
                    ({selectedScenario.dataset_provenance}).
                  </>
                ) : (
                  'Select a scenario above to run isolated inference.'
                )}
              </div>

              <div className="flex flex-wrap items-center gap-2.5">
                <Button
                  variant="secondary"
                  size="md"
                  onClick={handleReset}
                  disabled={runState.loading || (!runState.data && !runState.error)}
                >
                  <RotateCcw className="h-4 w-4" aria-hidden="true" />
                  Reset Analysis
                </Button>
                <Button
                  variant="primary"
                  size="md"
                  onClick={handleRunAnalysis}
                  disabled={!selectedSampleId || runState.loading}
                >
                  <Play className="h-4 w-4" aria-hidden="true" />
                  {runState.loading ? 'Running AI Analysis...' : 'Run AI Analysis'}
                </Button>
              </div>
            </div>
          </SectionCard>

          {runState.loading && (
            <LoadingState
              message={`Running isolated Stage ${selectedStage} inference and computing local SHAP attributions...`}
            />
          )}

          {runState.error && (
            <ErrorState
              title="Scenario inference failed"
              message={runState.error.message}
              onRetry={handleRunAnalysis}
            />
          )}

          {runState.data && pred && (
            <>
              <div className="grid gap-6 lg:grid-cols-2">
                {/* D. Prediction Results */}
                <SectionCard
                  title="2. Model Prediction & Uncertainty"
                  subtitle={`Model ${runState.data.model_version.toUpperCase()} · Profile ${runState.data.feature_profile}`}
                  action={
                    <StatusBadge tone={tierToTone(pred.tier)}>
                      {pred.tier} Tier · {pred.threat_score}/100
                    </StatusBadge>
                  }
                >
                  <div className="space-y-4">
                    <div className="flex flex-wrap items-center gap-2">
                      <StatusBadge tone={uncertainty.tone}>{uncertainty.label}</StatusBadge>
                    </div>

                    {runState.data.stage === 1 ? (
                      <div className="grid gap-3 sm:grid-cols-2">
                        <div className="rounded-lg border border-[#DBE3F4] bg-[#F8FAFF] p-3.5">
                          <p className="text-xs font-medium text-[#4C5D7A]">
                            Predicted Policy Action
                          </p>
                          <p className="mt-1 font-mono-tabular text-xl font-bold text-[#18243B]">
                            {pred.predicted_action}
                          </p>
                        </div>
                        <div className="rounded-lg border border-[#DBE3F4] bg-[#F8FAFF] p-3.5">
                          <p className="text-xs font-medium text-[#4C5D7A]">
                            Isolation Forest Guard
                          </p>
                          <p className="mt-1 text-base font-bold text-[#18243B]">
                            {pred.is_zero_day_anomaly ? 'Outlier Flagged' : 'Within Baseline'}
                          </p>
                          <p className="mt-0.5 font-mono-tabular text-xs text-[#4C5D7A]">
                            Raw score: {pred.anomaly_score}
                          </p>
                        </div>
                      </div>
                    ) : (
                      <div className="grid gap-3 sm:grid-cols-2">
                        <div className="rounded-lg border border-[#DBE3F4] bg-[#F8FAFF] p-3.5">
                          <p className="text-xs font-medium text-[#4C5D7A]">
                            Binary Attack Decision (τ = {pred.decision_threshold ?? 0.7})
                          </p>
                          <p className="mt-1 text-xl font-bold text-[#18243B]">
                            {pred.is_attack ? 'Attack Flagged' : 'Normal (Below Threshold)'}
                          </p>
                          <p className="mt-1 text-xs text-[#4C5D7A]">
                            Calibrated P(Attack):{' '}
                            <span className="font-mono-tabular font-semibold text-[#18243B]">
                              {formatPct(pred.calibrated_attack_probability, 2)}
                            </span>
                            {pred.calibrated_attack_probability >= 0.9999 && (
                              <span className="ml-1 text-[11px] text-[#4C5D7A]">
                                (calibrated estimate, not 100% certainty)
                              </span>
                            )}
                          </p>
                        </div>

                        <div className="rounded-lg border border-[#DBE3F4] bg-[#F8FAFF] p-3.5">
                          <p className="text-xs font-medium text-[#4C5D7A]">
                            Predicted Attack Family
                          </p>
                          <p className="mt-1 font-mono-tabular text-xl font-bold text-[#18243B]">
                            {pred.attack_family}
                          </p>
                          <p className="mt-1 text-xs text-[#4C5D7A]">
                            Raw family score:{' '}
                            <span className="font-mono-tabular font-semibold text-[#18243B]">
                              {formatPct(pred.confidence, 2)}
                            </span>{' '}
                            <span className="text-[11px] text-[#B45309]">
                              (uncalibrated)
                            </span>
                          </p>
                        </div>
                      </div>
                    )}

                    {runState.data.stage === 1 && pred.probabilities && (
                      <div className="rounded-lg border border-[#EEF2FB] bg-white p-3">
                        <p className="text-xs font-semibold text-[#18243B]">
                          Class Probability Breakdown
                        </p>
                        <div className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-4">
                          {Object.entries(pred.probabilities).map(([cls, prob]) => (
                            <div
                              key={cls}
                              className="rounded-md bg-[#F3F6FF] px-2.5 py-1.5 text-xs"
                            >
                              <span className="block font-mono-tabular text-[#4C5D7A]">
                                {cls}
                              </span>
                              <span className="font-mono-tabular font-semibold text-[#18243B]">
                                {formatPct(prob, 1)}
                              </span>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}

                    <div
                      role="note"
                      className="flex items-start gap-2.5 rounded-lg border border-[#BAE6FD] bg-[#E0F2FE]/60 p-3 text-xs text-[#075985]"
                    >
                      <Info className="mt-0.5 h-4 w-4 shrink-0 text-[#0284C7]" aria-hidden="true" />
                      <p className="leading-relaxed">
                        {runState.data.stage === 1
                          ? 'Full-feature Stage 1 is a post-firewall log audit model. An Isolation Forest anomaly flag recommends administrator review and is not proof of a zero-day exploit.'
                          : 'Stage 2 separates isotonic-calibrated P(Attack) against frozen threshold τ=0.70 from the uncalibrated conditional attack-family score.'}
                      </p>
                    </div>
                  </div>
                </SectionCard>

                {/* E. SHAP Explainability */}
                <SectionCard
                  title="3. Local SHAP Feature Attributions"
                  subtitle="Top model drivers computed directly during this inference run"
                >
                  <div className="space-y-4">
                    <ShapDriversList drivers={runState.data.shap_drivers} />
                    {brief?.summary && (
                      <div className="rounded-lg border border-[#DBE3F4] bg-[#F3F6FF] p-3.5 text-xs leading-relaxed text-[#18243B]">
                        <p className="font-semibold text-[#1C2949]">Plain-English Summary</p>
                        <p className="mt-1 text-[#4C5D7A]">{brief.summary}</p>
                      </div>
                    )}
                  </div>
                </SectionCard>

                {/* F. Security Recommendation */}
                <SectionCard
                  title="4. Advisory Security Recommendation"
                  subtitle="Deterministic playbook guidance (text-only; never auto-executed)"
                  action={
                    <StatusBadge tone="neutral">
                      Action: {mitigation?.recommended_action || 'review'}
                    </StatusBadge>
                  }
                >
                  <div className="space-y-3.5">
                    <div className="rounded-lg border border-[#DBE3F4] bg-[#F8FAFF] p-3.5 text-xs leading-relaxed text-[#18243B]">
                      <p className="font-semibold">Recommendation Rationale</p>
                      <p className="mt-1 text-[#4C5D7A]">{mitigation?.reason}</p>
                    </div>

                    {mitigation?.iptables_rule && (
                      <div>
                        <p className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold text-[#18243B]">
                          <Terminal className="h-3.5 w-3.5 text-[#2563EB]" aria-hidden="true" />
                          Advisory Firewall Rule Syntax
                        </p>
                        <pre className="overflow-x-auto rounded-lg bg-[#1C2949] p-3 font-mono-tabular text-xs text-[#E8EDFF]">
                          <code>{mitigation.iptables_rule}</code>
                        </pre>
                      </div>
                    )}

                    <div
                      role="note"
                      className="flex items-start gap-2 rounded-lg border border-[#FDE68A] bg-[#FEF3C7]/70 p-3 text-xs text-[#78350F]"
                    >
                      <ShieldAlert
                        className="mt-0.5 h-4 w-4 shrink-0 text-[#B45309]"
                        aria-hidden="true"
                      />
                      <span>
                        {mitigation?.disclaimer ||
                          'Advisory recommendation only. Never automatically executed.'}
                      </span>
                    </div>
                  </div>
                </SectionCard>

                {/* G. Ground-Truth Reveal & Teaching Comparison */}
                <SectionCard
                  title="5. Ground-Truth Reveal & What Happened"
                  subtitle="Dataset label stays concealed until you explicitly reveal it after inference"
                  action={
                    <Button
                      variant={revealState.data ? 'subtle' : 'primary'}
                      size="sm"
                      onClick={handleRevealLabel}
                      disabled={revealState.loading || Boolean(revealState.data)}
                    >
                      {revealState.data ? (
                        <>
                          <Eye className="h-3.5 w-3.5" aria-hidden="true" />
                          Label Revealed
                        </>
                      ) : (
                        <>
                          <EyeOff className="h-3.5 w-3.5" aria-hidden="true" />
                          {revealState.loading ? 'Revealing...' : 'Reveal Actual Label'}
                        </>
                      )}
                    </Button>
                  }
                >
                  {revealState.error && (
                    <ErrorState
                      title="Could not reveal ground truth"
                      message={revealState.error.message}
                      onRetry={handleRevealLabel}
                    />
                  )}

                  {!revealState.data && !revealState.error && (
                    <EmptyState
                      icon={HelpCircle}
                      title="Actual dataset label is hidden"
                      description="Inspect the model prediction, probability/uncertainty, and SHAP drivers first, then click 'Reveal Actual Label' to compare against the recorded dataset ground truth."
                    />
                  )}

                  {revealState.data && (
                    <div className="space-y-4">
                      <div className="flex flex-wrap items-center gap-2">
                        {revealState.data.matches_ground_truth ? (
                          <StatusBadge tone="success">
                            <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                            Exact Prediction Match
                          </StatusBadge>
                        ) : (
                          <StatusBadge tone="danger">
                            <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
                            Prediction Mismatch / Error Case
                          </StatusBadge>
                        )}

                        {revealState.data.stage === 2 && (
                          <>
                            <StatusBadge
                              tone={
                                revealState.data.binary_matches_ground_truth ? 'success' : 'danger'
                              }
                            >
                              Binary Detection:{' '}
                              {revealState.data.binary_matches_ground_truth
                                ? 'Correct'
                                : 'Incorrect'}
                            </StatusBadge>
                            <StatusBadge
                              tone={
                                revealState.data.family_matches_ground_truth ? 'success' : 'warning'
                              }
                            >
                              Attack Family:{' '}
                              {revealState.data.family_matches_ground_truth
                                ? 'Correct'
                                : 'Incorrect'}
                            </StatusBadge>
                          </>
                        )}
                      </div>

                      <div className="grid gap-3 sm:grid-cols-2">
                        <div className="rounded-lg border border-[#DBE3F4] bg-[#F8FAFF] p-3">
                          <p className="text-xs text-[#4C5D7A]">AI Predicted</p>
                          <p className="mt-1 font-mono-tabular text-base font-bold text-[#18243B]">
                            {revealState.data.stage === 1
                              ? pred.predicted_action
                              : pred.is_attack
                                ? pred.attack_family
                                : 'Normal'}
                          </p>
                        </div>
                        <div className="rounded-lg border border-[#DBE3F4] bg-[#F8FAFF] p-3">
                          <p className="text-xs text-[#4C5D7A]">Actual Dataset Label</p>
                          <p className="mt-1 font-mono-tabular text-base font-bold text-[#18243B]">
                            {revealState.data.actual_label}
                          </p>
                        </div>
                      </div>

                      <div className="rounded-lg border border-[#DBE3F4] bg-white p-3.5 text-xs leading-relaxed text-[#18243B]">
                        <p className="flex items-center gap-1.5 font-semibold text-[#1C2949]">
                          <ShieldCheck className="h-4 w-4 text-[#0D9488]" aria-hidden="true" />
                          What Happened?
                        </p>
                        <p className="mt-1.5 text-[#4C5D7A]">
                          {revealState.data.comparison_explanation}
                        </p>
                        {brief?.remediation_checklist?.length > 0 && (
                          <div className="mt-3 border-t border-[#EEF2FB] pt-2.5">
                            <p className="font-semibold text-[#18243B]">
                              Administrator Next Steps:
                            </p>
                            <ul className="mt-1 list-disc space-y-1 pl-4 text-[#4C5D7A]">
                              {brief.remediation_checklist.map((step, i) => (
                                <li key={i}>{step}</li>
                              ))}
                            </ul>
                          </div>
                        )}
                      </div>
                    </div>
                  )}
                </SectionCard>
              </div>
            </>
          )}
        </>
      )}
    </div>
  );
}

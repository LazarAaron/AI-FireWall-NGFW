import { useEffect, useRef, useState } from 'react';
import {
  Check,
  ChevronDown,
  ChevronUp,
  Code2,
  Copy,
  Play,
  RotateCcw,
  SlidersHorizontal,
  Sparkles,
} from 'lucide-react';
import { classifyAttack, predictPolicy } from '../services/api';
import {
  STAGE1_FIELDS,
  STAGE1_ILLUSTRATIVE_DEFAULT,
  STAGE2_GROUPS,
  STAGE2_ILLUSTRATIVE_DEFAULT,
  buildStage1Payload,
  buildStage2Payload,
  parseManualJsonInput,
} from '../utils/manualTesterUtils';
import {
  MitigationRecommendation,
  SHAPDriversChart,
  UncertaintyNotice,
} from '../components/analysis';
import {
  Button,
  EmptyState,
  ErrorState,
  FormField,
  LoadingState,
  PageHeader,
  SectionCard,
  StatusBadge,
} from '../components/ui';

function createEmptyStage1() {
  const empty = { src_ip: '' };
  for (const f of STAGE1_FIELDS) empty[f.key] = '';
  return empty;
}

function createEmptyStage2() {
  const empty = {};
  for (const g of STAGE2_GROUPS) {
    for (const f of g.fields) empty[f.key] = '';
  }
  return empty;
}

function tierTone(tier) {
  if (tier === 'Critical') return 'danger';
  if (tier === 'Medium') return 'warning';
  return 'success';
}

export function ManualTesterPage() {
  const [stage, setStage] = useState(1);
  const [inputMode, setInputMode] = useState('form'); // 'form' | 'json'
  const [showAdvancedS1, setShowAdvancedS1] = useState(true);
  const [expandedS2Groups, setExpandedS2Groups] = useState({
    protocol: true,
    packets: true,
    timing: false,
    stateful: false,
  });

  const [s1Values, setS1Values] = useState(createEmptyStage1);
  const [s2Values, setS2Values] = useState(createEmptyStage2);
  const [s2SrcIp, setS2SrcIp] = useState('');
  const [jsonText, setJsonText] = useState('');

  const [fieldErrors, setFieldErrors] = useState({});
  const [jsonError, setJsonError] = useState(null);
  const [apiState, setApiState] = useState({ loading: false, data: null, error: null });
  const [copied, setCopied] = useState(false);

  const abortRef = useRef(null);

  useEffect(() => () => abortRef.current?.abort(), []);

  const cancelInFlight = () => {
    abortRef.current?.abort();
    abortRef.current = null;
  };

  const handleStageSwitch = (nextStage) => {
    if (nextStage === stage) return;
    cancelInFlight();
    setStage(nextStage);
    setFieldErrors({});
    setJsonError(null);
    setApiState({ loading: false, data: null, error: null });
    setCopied(false);
  };

  const handleReset = () => {
    cancelInFlight();
    if (stage === 1) {
      setS1Values(createEmptyStage1());
    } else {
      setS2Values(createEmptyStage2());
      setS2SrcIp('');
    }
    setJsonText('');
    setFieldErrors({});
    setJsonError(null);
    setApiState({ loading: false, data: null, error: null });
    setCopied(false);
  };

  const handleLoadIllustrative = () => {
    setFieldErrors({});
    setJsonError(null);
    if (stage === 1) {
      setS1Values({ ...STAGE1_ILLUSTRATIVE_DEFAULT });
      const { payload } = buildStage1Payload(STAGE1_ILLUSTRATIVE_DEFAULT);
      setJsonText(JSON.stringify(payload, null, 2));
    } else {
      setS2Values({ ...STAGE2_ILLUSTRATIVE_DEFAULT });
      setS2SrcIp('');
      const { payload } = buildStage2Payload(STAGE2_ILLUSTRATIVE_DEFAULT, '');
      setJsonText(JSON.stringify(payload, null, 2));
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (apiState.loading) return;

    setFieldErrors({});
    setJsonError(null);
    setCopied(false);

    let requestPayload;
    if (inputMode === 'json') {
      const parsed = parseManualJsonInput(jsonText, stage);
      if (!parsed.valid) {
        setJsonError(parsed.error);
        return;
      }
      requestPayload = parsed.payload;
      if (stage === 1) setS1Values(parsed.formValues);
      else setS2Values(parsed.formValues);
    } else if (stage === 1) {
      const check = buildStage1Payload(s1Values);
      if (!check.valid) {
        setFieldErrors(check.errors);
        return;
      }
      requestPayload = check.payload;
    } else {
      const check = buildStage2Payload(s2Values, s2SrcIp);
      if (!check.valid) {
        setFieldErrors(check.errors);
        return;
      }
      requestPayload = check.payload;
    }

    cancelInFlight();
    const controller = new AbortController();
    abortRef.current = controller;
    setApiState({ loading: true, data: null, error: null });

    try {
      const result =
        stage === 1
          ? await predictPolicy(requestPayload, controller.signal)
          : await classifyAttack(requestPayload, controller.signal);
      if (controller.signal.aborted) return;
      setApiState({ loading: false, data: result, error: null });
    } catch (err) {
      if (err?.name === 'AbortError') return;
      setApiState({ loading: false, data: null, error: err });
    }
  };

  const handleCopySummary = async () => {
    if (!apiState.data) return;
    const d = apiState.data;
    const lines =
      stage === 1
        ? [
            `Stage 1 Policy Audit (${d.model_version} / ${d.feature_profile})`,
            `Predicted Action: ${d.predicted_action}`,
            `Anomaly Flag: ${d.is_zero_day_anomaly} (score: ${d.anomaly_score})`,
            `Threat Score: ${d.threat_score}/100 (${d.tier})`,
            `Advisory Rule: ${d.iptables_rule}`,
          ]
        : [
            `Stage 2 Attack Classification (${d.model_version} / ${d.feature_profile})`,
            `Status: ${d.is_attack ? 'Attack' : 'Normal'} | Family: ${d.attack_family}`,
            `Calibrated P(Attack): ${d.calibrated_attack_probability ?? '—'} (tau=${d.decision_threshold ?? '—'})`,
            `Uncalibrated Family Score: ${d.confidence}`,
            `Threat Score: ${d.threat_score}/100 (${d.tier})`,
            `Recommended Action: ${d.recommended_action}`,
            `Advisory Rule: ${d.iptables_rule}`,
          ];
    try {
      await navigator.clipboard.writeText(lines.join('\n'));
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  };

  const res = apiState.data;

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Single-Flow Diagnostics"
        title="Manual AI Tester"
        subtitle="Submit custom Stage 1 (UCI) or Stage 2 (UNSW-NB15) flow feature vectors directly to the frozen FastAPI inference endpoints."
      />

      <SectionCard
        title="1. Pipeline Selection & Input Mode"
        subtitle={
          stage === 1
            ? 'Stage 1 audits historical UCI firewall logs (11 flow features) and checks for behavioral outliers via Isolation Forest.'
            : 'Stage 2 classifies UNSW-NB15 flows (42-feature API schema; v2 selects 40 features, excluding stcpb & dtcpb).'
        }
        action={
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="subtle" size="sm" onClick={handleLoadIllustrative}>
              <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
              Load Illustrative Example
            </Button>
            <Button variant="secondary" size="sm" onClick={handleReset} disabled={apiState.loading}>
              <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
              Reset Form
            </Button>
          </div>
        }
      >
        <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
          <div
            role="group"
            aria-label="Manual tester stage selector"
            className="inline-flex flex-wrap rounded-lg border border-[#DBE3F4] bg-[#F3F6FF] p-1"
          >
            <button
              type="button"
              onClick={() => handleStageSwitch(1)}
              aria-pressed={stage === 1}
              className={`rounded-md px-4 py-2 text-xs font-semibold transition-colors cursor-pointer ${
                stage === 1 ? 'bg-[#1C2949] text-white shadow-xs' : 'text-[#4C5D7A] hover:text-[#18243B]'
              }`}
            >
              Stage 1 — Firewall Policy Audit
            </button>
            <button
              type="button"
              onClick={() => handleStageSwitch(2)}
              aria-pressed={stage === 2}
              className={`rounded-md px-4 py-2 text-xs font-semibold transition-colors cursor-pointer ${
                stage === 2 ? 'bg-[#1C2949] text-white shadow-xs' : 'text-[#4C5D7A] hover:text-[#18243B]'
              }`}
            >
              Stage 2 — Network Attack Classification
            </button>
          </div>

          <div
            role="group"
            aria-label="Input mode selector"
            className="inline-flex rounded-lg border border-[#DBE3F4] bg-[#F3F6FF] p-1"
          >
            <button
              type="button"
              onClick={() => setInputMode('form')}
              aria-pressed={inputMode === 'form'}
              className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold cursor-pointer ${
                inputMode === 'form' ? 'bg-white text-[#18243B] shadow-xs' : 'text-[#4C5D7A]'
              }`}
            >
              <SlidersHorizontal className="h-3.5 w-3.5" aria-hidden="true" />
              Structured Form
            </button>
            <button
              type="button"
              onClick={() => setInputMode('json')}
              aria-pressed={inputMode === 'json'}
              className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-semibold cursor-pointer ${
                inputMode === 'json' ? 'bg-white text-[#18243B] shadow-xs' : 'text-[#4C5D7A]'
              }`}
            >
              <Code2 className="h-3.5 w-3.5" aria-hidden="true" />
              JSON Import
            </button>
          </div>
        </div>
      </SectionCard>

      <form onSubmit={handleSubmit} noValidate className="space-y-6">
        {inputMode === 'json' ? (
          <SectionCard
            title={`JSON Flow Input (Stage ${stage})`}
            subtitle="Paste a single-flow JSON object matching the backend schema. Never executes code or reads local files."
          >
            <FormField
              id="manual-json-input"
              label={
                stage === 1
                  ? 'Stage 1 JSON Object (11 required UCI integer fields)'
                  : 'Stage 2 JSON Object (42 UNSW-NB15 features or { features: {...} })'
              }
              error={jsonError}
            >
              <textarea
                id="manual-json-input"
                rows={10}
                value={jsonText}
                onChange={(e) => setJsonText(e.target.value)}
                placeholder={
                  stage === 1
                    ? '{"source_port": 57346, "destination_port": 53, ...}'
                    : '{"features": {"dur": 0.92, "proto": "ospf", ...}}'
                }
                className="w-full rounded-lg border border-[#CBD5E1] bg-[#F8FAFF] p-3 font-mono-tabular text-xs text-[#18243B]"
              />
            </FormField>
          </SectionCard>
        ) : stage === 1 ? (
          <SectionCard
            title="Stage 1 Flow Features (UCI Schema)"
            subtitle="All 11 numeric flow attributes are required. Illustrative button loads a safe benchmark example."
          >
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {STAGE1_FIELDS.filter((f) => !f.advanced).map((f) => (
                <FormField
                  key={f.key}
                  id={`s1-${f.key}`}
                  label={f.label}
                  hint={f.help}
                  error={fieldErrors[f.key]}
                  required
                >
                  <input
                    id={`s1-${f.key}`}
                    type="number"
                    min={f.min}
                    max={f.max}
                    step={1}
                    value={s1Values[f.key]}
                    onChange={(e) => setS1Values((p) => ({ ...p, [f.key]: e.target.value }))}
                    className="w-full rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 font-mono-tabular text-xs text-[#18243B]"
                  />
                </FormField>
              ))}
            </div>

            <div className="mt-5 border-t border-[#EEF2FB] pt-4">
              <button
                type="button"
                onClick={() => setShowAdvancedS1((v) => !v)}
                aria-expanded={showAdvancedS1}
                className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#2563EB] cursor-pointer"
              >
                {showAdvancedS1 ? (
                  <ChevronUp className="h-4 w-4" aria-hidden="true" />
                ) : (
                  <ChevronDown className="h-4 w-4" aria-hidden="true" />
                )}
                NAT Port & Optional Context Fields
              </button>

              {showAdvancedS1 && (
                <div className="mt-4 grid gap-4 sm:grid-cols-3">
                  {STAGE1_FIELDS.filter((f) => f.advanced).map((f) => (
                    <FormField
                      key={f.key}
                      id={`s1-${f.key}`}
                      label={f.label}
                      hint={f.help}
                      error={fieldErrors[f.key]}
                      required
                    >
                      <input
                        id={`s1-${f.key}`}
                        type="number"
                        min={f.min}
                        max={f.max}
                        step={1}
                        value={s1Values[f.key]}
                        onChange={(e) => setS1Values((p) => ({ ...p, [f.key]: e.target.value }))}
                        className="w-full rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 font-mono-tabular text-xs text-[#18243B]"
                      />
                    </FormField>
                  ))}

                  <FormField
                    id="s1-src-ip"
                    label="Optional Source IP (for iptables template)"
                    hint="Leave blank to avoid inventing an IP; backend uses <SRC_IP>/default."
                    error={fieldErrors.src_ip}
                  >
                    <input
                      id="s1-src-ip"
                      type="text"
                      value={s1Values.src_ip}
                      onChange={(e) => setS1Values((p) => ({ ...p, src_ip: e.target.value }))}
                      placeholder="Optional IPv4/IPv6"
                      className="w-full rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 font-mono-tabular text-xs text-[#18243B]"
                    />
                  </FormField>
                </div>
              )}
            </div>
          </SectionCard>
        ) : (
          <div className="space-y-4">
            {STAGE2_GROUPS.map((group) => {
              const isOpen = expandedS2Groups[group.id];
              return (
                <SectionCard
                  key={group.id}
                  title={group.title}
                  subtitle={`${group.fields.length} validated UNSW-NB15 attributes`}
                  action={
                    <button
                      type="button"
                      onClick={() =>
                        setExpandedS2Groups((prev) => ({ ...prev, [group.id]: !prev[group.id] }))
                      }
                      aria-expanded={isOpen}
                      className="inline-flex items-center gap-1 text-xs font-semibold text-[#2563EB] cursor-pointer"
                    >
                      {isOpen ? 'Collapse' : 'Expand'}
                      {isOpen ? (
                        <ChevronUp className="h-4 w-4" aria-hidden="true" />
                      ) : (
                        <ChevronDown className="h-4 w-4" aria-hidden="true" />
                      )}
                    </button>
                  }
                >
                  {isOpen ? (
                    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                      {group.fields.map((f) => (
                        <FormField
                          key={f.key}
                          id={`s2-${f.key}`}
                          label={
                            <span className="inline-flex flex-wrap items-center gap-1.5">
                              <span>{f.label}</span>
                              {f.excludedFromV2 && (
                                <StatusBadge tone="neutral">Excluded in v2</StatusBadge>
                              )}
                            </span>
                          }
                          hint={f.help}
                          error={fieldErrors[f.key]}
                          required
                        >
                          <input
                            id={`s2-${f.key}`}
                            type={f.type === 'text' ? 'text' : 'number'}
                            min={f.type === 'text' ? undefined : f.min}
                            step={f.type === 'float' ? 'any' : f.type === 'int' ? 1 : undefined}
                            value={s2Values[f.key]}
                            onChange={(e) =>
                              setS2Values((p) => ({ ...p, [f.key]: e.target.value }))
                            }
                            className="w-full rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 font-mono-tabular text-xs text-[#18243B]"
                          />
                        </FormField>
                      ))}
                    </div>
                  ) : (
                    <p className="text-xs text-[#4C5D7A]">
                      Group collapsed ({group.fields.length} required fields). Expand to inspect or
                      edit values.
                    </p>
                  )}
                </SectionCard>
              );
            })}

            <SectionCard title="Optional Context">
              <FormField
                id="s2-src-ip"
                label="Optional Source IP (for advisory rule template)"
                hint="Leave blank unless testing a specific IPv4/IPv6 string."
                error={fieldErrors.src_ip}
              >
                <input
                  id="s2-src-ip"
                  type="text"
                  value={s2SrcIp}
                  onChange={(e) => setS2SrcIp(e.target.value)}
                  placeholder="Optional IPv4/IPv6"
                  className="w-full max-w-sm rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 font-mono-tabular text-xs text-[#18243B]"
                />
              </FormField>
            </SectionCard>
          </div>
        )}

        {Object.keys(fieldErrors).length > 0 && (
          <div role="alert" className="rounded-xl border border-[#FECACA] bg-[#FEF2F2] p-4 text-xs text-[#991B1B]">
            Please fix {Object.keys(fieldErrors).length} validation error(s) highlighted above before
            submitting.
          </div>
        )}

        <div className="flex flex-wrap items-center justify-end gap-3">
          <Button type="submit" variant="primary" size="lg" disabled={apiState.loading}>
            <Play className="h-4 w-4" aria-hidden="true" />
            {apiState.loading
              ? `Running Stage ${stage} Inference...`
              : `Run Stage ${stage} Prediction`}
          </Button>
        </div>
      </form>

      {apiState.loading && (
        <LoadingState message={`Running Stage ${stage} model inference and SHAP attribution...`} />
      )}

      {apiState.error && (
        <ErrorState title="Inference request failed" message={apiState.error.message} />
      )}

      {!apiState.loading && !apiState.error && !res && (
        <SectionCard title="Prediction Results">
          <EmptyState
            icon={SlidersHorizontal}
            title="No prediction executed yet"
            description="Enter valid flow features (or load the illustrative benchmark example) and click Run Prediction to inspect real model outputs, SHAP drivers, and advisory mitigation."
          />
        </SectionCard>
      )}

      {res && (
        <div className="grid gap-6 lg:grid-cols-2" aria-live="polite">
          <SectionCard
            title="Prediction Summary"
            subtitle={`Model ${String(res.model_version).toUpperCase()} · Profile ${res.feature_profile}`}
            action={
              <div className="flex items-center gap-2">
                <StatusBadge tone={tierTone(res.tier)}>
                  {res.tier} · {res.threat_score}/100
                </StatusBadge>
                <Button variant="secondary" size="sm" onClick={handleCopySummary}>
                  {copied ? (
                    <>
                      <Check className="h-3.5 w-3.5 text-[#0D9488]" aria-hidden="true" />
                      Copied
                    </>
                  ) : (
                    <>
                      <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                      Copy
                    </>
                  )}
                </Button>
              </div>
            }
          >
            <div className="space-y-4">
              {stage === 1 ? (
                <>
                  <div className="grid gap-3 sm:grid-cols-2">
                    <div className="rounded-lg border border-[#DBE3F4] bg-[#F8FAFF] p-3.5">
                      <p className="text-xs text-[#4C5D7A]">Predicted Policy Action</p>
                      <p className="mt-1 font-mono-tabular text-xl font-bold text-[#18243B]">
                        {res.predicted_action}
                      </p>
                    </div>
                    <div className="rounded-lg border border-[#DBE3F4] bg-[#F8FAFF] p-3.5">
                      <p className="text-xs text-[#4C5D7A]">Isolation Forest Guard</p>
                      <p className="mt-1 text-base font-bold text-[#18243B]">
                        {res.is_zero_day_anomaly ? 'Outlier Flagged' : 'Within Baseline'}
                      </p>
                      <p className="mt-0.5 font-mono-tabular text-xs text-[#4C5D7A]">
                        Anomaly score: {res.anomaly_score}
                      </p>
                    </div>
                  </div>
                  {res.probabilities && (
                    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                      {Object.entries(res.probabilities).map(([cls, p]) => (
                        <div key={cls} className="rounded-md bg-[#F3F6FF] px-2.5 py-1.5 text-xs">
                          <span className="block font-mono-tabular text-[#4C5D7A]">{cls}</span>
                          <span className="font-mono-tabular font-semibold text-[#18243B]">
                            {(p * 100).toFixed(1)}%
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </>
              ) : (
                <div className="grid gap-3 sm:grid-cols-2">
                  <div className="rounded-lg border border-[#DBE3F4] bg-[#F8FAFF] p-3.5">
                    <p className="text-xs text-[#4C5D7A]">
                      Binary Status (τ = {res.decision_threshold ?? 0.7})
                    </p>
                    <p className="mt-1 text-xl font-bold text-[#18243B]">
                      {res.is_attack ? 'Attack' : 'Normal'}
                    </p>
                    <p className="mt-1 text-xs text-[#4C5D7A]">
                      Calibrated P(Attack):{' '}
                      <strong className="font-mono-tabular text-[#18243B]">
                        {typeof res.calibrated_attack_probability === 'number'
                          ? `${(res.calibrated_attack_probability * 100).toFixed(2)}%`
                          : '—'}
                      </strong>
                    </p>
                  </div>
                  <div className="rounded-lg border border-[#DBE3F4] bg-[#F8FAFF] p-3.5">
                    <p className="text-xs text-[#4C5D7A]">Predicted Attack Family</p>
                    <p className="mt-1 font-mono-tabular text-xl font-bold text-[#18243B]">
                      {res.attack_family}
                    </p>
                    <p className="mt-1 text-xs text-[#4C5D7A]">
                      Family score:{' '}
                      <strong className="font-mono-tabular text-[#18243B]">
                        {(res.confidence * 100).toFixed(2)}%
                      </strong>{' '}
                      <span className="text-[#B45309]">(uncalibrated)</span>
                    </p>
                  </div>
                </div>
              )}

              <UncertaintyNotice stage={stage} decisionThreshold={res.decision_threshold ?? 0.7} />
            </div>
          </SectionCard>

          <SectionCard
            title="Top SHAP Feature Drivers"
            subtitle="Local feature attributions returned by the model"
          >
            <SHAPDriversChart drivers={res.shap_top3} />
          </SectionCard>

          <SectionCard
            title="Advisory Mitigation Guidance"
            subtitle="Non-executable firewall rule suggestion"
            className="lg:col-span-2"
          >
            <MitigationRecommendation
              recommendedAction={stage === 1 ? res.predicted_action : res.recommended_action}
              reason={
                stage === 1
                  ? res.is_zero_day_anomaly
                    ? 'Isolation Forest flagged an outlier on permitted traffic; administrator review recommended.'
                    : `Stage 1 policy classifier predicted '${res.predicted_action}'.`
                  : `Stage 2 recommended '${res.recommended_action}' for '${res.attack_family}'.`
              }
              iptablesRule={res.iptables_rule}
            />
          </SectionCard>
        </div>
      )}
    </div>
  );
}

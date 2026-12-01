import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Activity,
  ArrowRight,
  BarChart3,
  Cpu,
  FlaskConical,
  Radio,
  ShieldAlert,
  ShieldCheck,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { getMetrics } from '../services/api';
import { useLiveMonitor } from '../context/LiveMonitorContext';
import {
  MAX_LIVE_HISTORY,
  getPredictedLabel,
} from '../utils/liveMonitorUtils';
import {
  Button,
  EmptyState,
  ErrorState,
  LoadingState,
  MetricCard,
  PageHeader,
  SectionCard,
  StatusBadge,
} from '../components/ui';

function formatMetric(value, digits = 4) {
  if (typeof value !== 'number' || Number.isNaN(value)) return '—';
  return value.toFixed(digits);
}

function formatEventTime(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleTimeString([], { hour12: false });
}

function tierTone(tier) {
  if (tier === 'Critical') return 'danger';
  if (tier === 'Medium') return 'warning';
  return 'success';
}

export function OverviewPage() {
  const {
    systemStatus,
    simulationState,
    wsConnectionState,
    events,
    sessionStats,
  } = useLiveMonitor();

  const [metricsState, setMetricsState] = useState({
    loading: true,
    data: null,
    error: null,
  });

  const loadMetrics = useCallback(async (signal) => {
    setMetricsState((prev) => ({ ...prev, loading: true, error: null }));
    try {
      const data = await getMetrics(signal);
      setMetricsState({ loading: false, data, error: null });
    } catch (err) {
      if (err?.name === 'AbortError') return;
      setMetricsState({ loading: false, data: null, error: err });
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    loadMetrics(controller.signal);
    return () => controller.abort();
  }, [loadMetrics]);

  const stage1V2 = metricsState.data?.official_test_metrics?.stage1?.v2_stage1_full_15;
  const stage2V2 = metricsState.data?.official_test_metrics?.stage2?.v2_stage2_B_tuned;
  const stream = simulationState || systemStatus.streamState || systemStatus.health?.simulator_state;
  const limitations = metricsState.data?.known_limitations || [];
  const recentIncidents = events.slice(0, 5);

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Security Operations Overview"
        title="AI-Driven NGFW — Aurora Command"
        subtitle="Two-stage firewall policy audit and network intrusion classification workspace. Official-test metrics and live session telemetry are kept strictly separate."
        actions={
          <>
            <Link to="/model-analytics">
              <Button variant="primary" size="md">
                <BarChart3 className="h-4 w-4" aria-hidden="true" />
                Model Analytics
              </Button>
            </Link>
            <Link to="/investigation">
              <Button variant="secondary" size="md">
                <FlaskConical className="h-4 w-4" aria-hidden="true" />
                Investigation Lab
              </Button>
            </Link>
          </>
        }
      />

      {systemStatus.error && (
        <ErrorState
          title="Backend health check failed"
          message={systemStatus.error.message}
          hint="Start FastAPI on http://127.0.0.1:8000 to load live engine health and official-test metrics."
          onRetry={() => {
            systemStatus.refresh();
            loadMetrics();
          }}
        />
      )}

      {metricsState.loading && !metricsState.data ? (
        <LoadingState message="Loading backend health and official-test metrics..." />
      ) : metricsState.error && !systemStatus.error ? (
        <ErrorState
          title="Unable to load model metrics"
          message={metricsState.error.message}
          onRetry={() => loadMetrics()}
        />
      ) : null}

      <section aria-label="System key metrics" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard
          label="Active Inference Engine"
          value={
            systemStatus.health?.model_version
              ? systemStatus.health.model_version.toUpperCase()
              : metricsState.data?.active_model_version?.toUpperCase() || 'Offline'
          }
          sublabel={
            systemStatus.health?.engine_loaded
              ? 'Models loaded in memory'
              : 'Waiting for backend'
          }
          badgeText={systemStatus.health?.status === 'ok' ? 'HEALTHY' : 'UNAVAILABLE'}
          badgeTone={systemStatus.health?.status === 'ok' ? 'success' : 'warning'}
          icon={Cpu}
          accent="indigo"
        />

        <MetricCard
          label="Stage 1 Policy Macro-F1"
          value={formatMetric(stage1V2?.macro_f1)}
          sublabel="UCI Firewall (v2_stage1_full_15)"
          badgeText="OFFICIAL TEST RESULTS"
          badgeTone="info"
          icon={ShieldCheck}
          accent="teal"
        />

        <MetricCard
          label="Stage 2 Intrusion Macro-F1"
          value={formatMetric(stage2V2?.macro_f1)}
          sublabel={
            stage2V2
              ? `Normal FPR: ${(stage2V2.normal_fpr * 100).toFixed(2)}%`
              : 'UNSW-NB15 (v2_stage2_B_tuned)'
          }
          badgeText="OFFICIAL TEST RESULTS"
          badgeTone="warning"
          icon={ShieldAlert}
          accent="coral"
        />

        <MetricCard
          label="Simulator Queue"
          value={stream ? `${stream.remaining_flows} / ${stream.total_flows}` : '—'}
          sublabel={
            stream
              ? `Speed ${stream.speed}x · Emitted ${stream.events_emitted}`
              : 'Stream state unavailable'
          }
          badgeText={stream ? stream.state.toUpperCase() : 'OFFLINE'}
          badgeTone={
            stream?.state === 'running'
              ? 'success'
              : stream?.state === 'paused'
                ? 'warning'
                : 'neutral'
          }
          icon={Radio}
          accent="blue"
        />
      </section>

      <div className="grid gap-6 lg:grid-cols-12">
        <div className="min-w-0 lg:col-span-7">
          <SectionCard
            title="Live Session Telemetry"
            subtitle={`Synchronized via WebSocket (${wsConnectionState}) · Bounded browser buffer max ${MAX_LIVE_HISTORY}`}
            action={
              <Link
                to="/live-monitor"
                className="inline-flex items-center gap-1 text-xs font-semibold text-[#2563EB] hover:underline"
              >
                Open Live Monitor
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            }
          >
            <div className="mb-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
              <div className="rounded-lg border border-[#DBE3F4] bg-[#F8FAFF] p-3">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-[#4C5D7A]">
                  Backend Emitted
                </p>
                <p className="mt-1 font-mono-tabular text-lg font-bold text-[#18243B]">
                  {stream ? stream.events_emitted : '—'}
                </p>
                <p className="text-[11px] text-[#4C5D7A]">Cumulative server</p>
              </div>

              <div className="rounded-lg border border-[#DBE3F4] bg-[#F8FAFF] p-3">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-[#4C5D7A]">
                  Retained History
                </p>
                <p className="mt-1 font-mono-tabular text-lg font-bold text-[#18243B]">
                  {sessionStats.totalObserved}
                </p>
                <p className="text-[11px] text-[#4C5D7A]">
                  {sessionStats.replayCount} replay · {sessionStats.syntheticCount} synthetic
                </p>
              </div>

              <div className="rounded-lg border border-[#DBE3F4] bg-[#F8FAFF] p-3">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-[#4C5D7A]">
                  Flagged Alerts
                </p>
                <p className="mt-1 font-mono-tabular text-lg font-bold text-[#18243B]">
                  {sessionStats.attackFlagged}
                </p>
                <p className="text-[11px] text-[#4C5D7A]">From retained events</p>
              </div>

              <div className="rounded-lg border border-[#DBE3F4] bg-[#F8FAFF] p-3">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-[#4C5D7A]">
                  Anomaly Reviews
                </p>
                <p className="mt-1 font-mono-tabular text-lg font-bold text-[#18243B]">
                  {sessionStats.anomalyReviewCount}
                </p>
                <p className="text-[11px] text-[#4C5D7A]">Stage 1 outliers</p>
              </div>
            </div>

            {events.length === 0 ? (
              <EmptyState
                icon={Activity}
                badge={
                  <StatusBadge tone={stream?.state === 'running' ? 'success' : 'neutral'}>
                    {stream?.state === 'running'
                      ? 'Simulator Running · Awaiting Events'
                      : 'No Retained Events'}
                  </StatusBadge>
                }
                title={
                  stream?.state === 'running'
                    ? 'Backend simulator is running; awaiting next flow event'
                    : 'No retained flow events in this browser session'
                }
                description={
                  stream?.state === 'running'
                    ? 'This browser tab has no retained events yet (for example, after a page reload). New events streamed over WebSocket will appear here automatically.'
                    : 'Start replay or inject a synthetic demonstration flow in Live Monitor to populate recent telemetry here.'
                }
              />
            ) : (
              <div className="space-y-4">
                <div
                  role="region"
                  aria-label="Recent retained traffic activity chart"
                  className="h-44 w-full"
                >
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={sessionStats.timeSeries}
                      margin={{ top: 6, right: 8, left: -16, bottom: 2 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                      <XAxis dataKey="bucket" tick={{ fontSize: 10, fill: '#4C5D7A' }} />
                      <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#4C5D7A' }} />
                      <Tooltip />
                      <Bar
                        dataKey="total"
                        name="Total"
                        fill="#2563EB"
                        isAnimationActive={false}
                        radius={[3, 3, 0, 0]}
                      />
                      <Bar
                        dataKey="flagged"
                        name="Flagged"
                        fill="#E05A54"
                        isAnimationActive={false}
                        radius={[3, 3, 0, 0]}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                </div>

                <div>
                  <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-[#4C5D7A]">
                    Most Recent Retained Events (up to 5)
                  </h3>
                  <ul className="divide-y divide-[#EEF2FB] rounded-lg border border-[#DBE3F4] bg-white">
                    {recentIncidents.map((item) => {
                      const tier = item.mitigation?.severity || item.prediction?.tier || 'Low';
                      return (
                        <li
                          key={`${item.event.event_id}::${item.event.timestamp}`}
                          className="flex flex-wrap items-center justify-between gap-2 px-3.5 py-2.5 text-xs"
                        >
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-mono-tabular text-[#4C5D7A]">
                              {formatEventTime(item.event.timestamp)}
                            </span>
                            <StatusBadge tone="dark">S{item.event.stage}</StatusBadge>
                            {item.event.is_synthetic && (
                              <StatusBadge tone="warning">Synthetic</StatusBadge>
                            )}
                            <span className="font-mono-tabular font-semibold text-[#18243B]">
                              {getPredictedLabel(item)}
                            </span>
                          </div>
                          <div className="flex items-center gap-2">
                            <span className="font-mono-tabular text-[#4C5D7A]">
                              {item.prediction?.threat_score ?? 0}/100
                            </span>
                            <StatusBadge tone={tierTone(tier)}>{tier}</StatusBadge>
                          </div>
                        </li>
                      );
                    })}
                  </ul>
                </div>
              </div>
            )}
          </SectionCard>
        </div>

        <div className="min-w-0 lg:col-span-5">
          <SectionCard
            title="Scientific Scope & Known Limitations"
            subtitle="Reported directly by /api/v1/metrics"
          >
            {limitations.length > 0 ? (
              <ul className="space-y-3 text-sm leading-relaxed text-[#18243B]">
                {limitations.map((item, idx) => (
                  <li
                    key={idx}
                    className="rounded-lg border border-[#EEF2FB] bg-[#F8FAFF] px-3.5 py-2.5 text-xs text-[#4C5D7A]"
                  >
                    {item}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-[#4C5D7A]">
                Connect to the FastAPI backend to inspect documented model limitations.
              </p>
            )}
          </SectionCard>
        </div>
      </div>
    </div>
  );
}

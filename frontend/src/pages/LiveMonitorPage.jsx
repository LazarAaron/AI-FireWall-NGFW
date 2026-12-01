import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Activity,
  Clock,
  Pause,
  Play,
  Radio,
  RefreshCw,
  RotateCcw,
  Search,
  ShieldAlert,
  Square,
  Trash2,
  Wifi,
  WifiOff,
} from 'lucide-react';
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
import {
  getStreamState,
  pauseStream,
  resumeStream,
  setStreamSpeed,
  startStream,
  stopStream,
} from '../services/api';
import { useLiveMonitor } from '../context/LiveMonitorContext';
import {
  MAX_LIVE_HISTORY,
  getEventEndpointSummary,
  getEventProtocol,
  getPredictedLabel,
  isDestructiveRecommendation,
} from '../utils/liveMonitorUtils';
import { IncidentDetailDrawer } from '../components/live/IncidentDetailDrawer';
import { SimulationLabPanel } from '../components/live/SimulationLabPanel';
import {
  Button,
  ChartContainer,
  EmptyState,
  ErrorState,
  MetricCard,
  PageHeader,
  SectionCard,
  StatusBadge,
} from '../components/ui';

const SPEED_OPTIONS = [0.5, 1, 2, 5, 10, 20];

function wsStatusBadge(connectionState) {
  switch (connectionState) {
    case 'connected':
      return { tone: 'success', label: 'WS Connected' };
    case 'reconnecting':
      return { tone: 'warning', label: 'WS Reconnecting' };
    case 'connecting':
      return { tone: 'info', label: 'WS Connecting' };
    case 'error':
      return { tone: 'danger', label: 'WS Error' };
    default:
      return { tone: 'danger', label: 'WS Disconnected' };
  }
}

function simStatusTone(state) {
  if (state === 'running') return 'success';
  if (state === 'paused') return 'warning';
  if (state === 'completed') return 'info';
  return 'neutral';
}

function tierTone(tier) {
  if (tier === 'Critical') return 'danger';
  if (tier === 'Medium') return 'warning';
  return 'success';
}

function formatEventTime(isoString) {
  if (!isoString) return '—';
  const d = new Date(isoString);
  if (Number.isNaN(d.getTime())) return isoString;
  return d.toLocaleTimeString([], { hour12: false });
}

export function LiveMonitorPage() {
  const {
    systemStatus,
    simulationState,
    setSimulationState,
    syncStreamState,
    syncing,
    syncError,
    resetReplay,
    wsConnectionState: connectionState,
    wsError,
    events,
    bufferedCount,
    autoScrollPaused,
    setAutoScrollPaused,
    malformedCount,
    sessionStats,
    clearHistory,
    manualReconnect,
  } = useLiveMonitor();

  const [controlBusy, setControlBusy] = useState(false);
  const [controlError, setControlError] = useState(null);

  const [searchQuery, setSearchQuery] = useState('');
  const [stageFilter, setStageFilter] = useState('all');
  const [severityFilter, setSeverityFilter] = useState('all');
  const [categoryFilter, setCategoryFilter] = useState('all');
  const [selectedEvent, setSelectedEvent] = useState(null);

  useEffect(() => {
    const controller = new AbortController();
    syncStreamState(controller.signal);
    return () => controller.abort();
  }, [syncStreamState]);

  const simState = simulationState || systemStatus.streamState;
  const currentSimStatus = typeof simState?.state === 'string' ? simState.state : 'stopped';
  const wsBadge = wsStatusBadge(connectionState);

  const runControl = async (actionFn) => {
    if (controlBusy) return;
    setControlBusy(true);
    setControlError(null);
    try {
      const next = await actionFn();
      if (next) setSimulationState(next);
    } catch (err) {
      setControlError(err);
    } finally {
      setControlBusy(false);
    }
  };

  const handleSync = () => {
    if (syncing) return;
    setControlError(null);
    syncStreamState();
  };

  const handleResetReplay = () => {
    setSelectedEvent(null);
    return runControl(() => resetReplay());
  };

  const categoryOptions = useMemo(() => {
    const set = new Set();
    for (const item of events) {
      set.add(getPredictedLabel(item));
    }
    return Array.from(set).sort();
  }, [events]);

  const filteredEvents = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return events.filter((item) => {
      if (stageFilter !== 'all' && String(item.event?.stage) !== stageFilter) {
        return false;
      }
      const tier = item.mitigation?.severity || item.prediction?.tier || 'Low';
      if (severityFilter !== 'all' && tier !== severityFilter) {
        return false;
      }
      const label = getPredictedLabel(item);
      if (categoryFilter !== 'all' && label !== categoryFilter) {
        return false;
      }
      if (!q) return true;
      const proto = getEventProtocol(item).toLowerCase();
      const source = String(item.event?.source || '').toLowerCase();
      const id = String(item.event?.event_id || '').toLowerCase();
      return (
        id.includes(q) ||
        label.toLowerCase().includes(q) ||
        proto.includes(q) ||
        source.includes(q)
      );
    });
  }, [events, stageFilter, severityFilter, categoryFilter, searchQuery]);

  const canStart = currentSimStatus === 'stopped' || currentSimStatus === 'completed';
  const canPause = currentSimStatus === 'running';
  const canResume = currentSimStatus === 'paused';
  const canStop =
    currentSimStatus === 'running' ||
    currentSimStatus === 'paused' ||
    (simState?.cursor ?? 0) > 0;
  const canReset =
    currentSimStatus !== 'stopped' ||
    (simState?.cursor ?? 0) > 0 ||
    (simState?.events_emitted ?? 0) > 0 ||
    events.length > 0 ||
    bufferedCount > 0;

  const activeError = controlError || syncError;

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Real-Time Telemetry & Replay"
        title="Live Traffic Monitor"
        subtitle="Streams curated replay flows and synthetic attack demonstrations over ws://127.0.0.1:8000/ws/live-monitor. All counts and charts below reflect session/replay telemetry only, not official-test accuracy."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge tone={wsBadge.tone} dot>
              {connectionState === 'connected' ? (
                <Wifi className="h-3 w-3" aria-hidden="true" />
              ) : (
                <WifiOff className="h-3 w-3" aria-hidden="true" />
              )}
              <span>{wsBadge.label}</span>
            </StatusBadge>
            <StatusBadge tone={simStatusTone(currentSimStatus)}>
              <Radio className="h-3 w-3" aria-hidden="true" />
              <span>Stream: {currentSimStatus.toUpperCase()}</span>
            </StatusBadge>
          </div>
        }
      />

      {(wsError || activeError) && (
        <ErrorState
          title={activeError ? 'Stream control / sync error' : 'WebSocket connection issue'}
          message={activeError?.message || wsError}
          hint="Verify FastAPI is running on http://127.0.0.1:8000. WebSocket reconnects automatically with exponential backoff."
          onRetry={activeError ? handleSync : manualReconnect}
        />
      )}

      {/* Replay Controls */}
      <SectionCard
        title="Replay Controls"
        subtitle={
          simState
            ? `Cursor ${simState.cursor}/${simState.total_flows} · Remaining ${simState.remaining_flows} · Emitted ${simState.events_emitted ?? 0} · Speed ${simState.speed}x · Seed ${simState.seed}`
            : 'Fetching simulator state...'
        }
        action={
          <div className="flex items-center gap-2">
            {malformedCount > 0 && (
              <StatusBadge tone="warning">Ignored malformed: {malformedCount}</StatusBadge>
            )}
            <Button
              variant="ghost"
              size="sm"
              onClick={handleSync}
              disabled={controlBusy || syncing}
              aria-label="Sync stream state"
              title="Fetch authoritative backend simulator state without altering replay or clearing history"
            >
              <RefreshCw
                className={`h-3.5 w-3.5 ${syncing ? 'animate-spin' : ''}`}
                aria-hidden="true"
              />
              {syncing ? 'Syncing...' : 'Sync'}
            </Button>
          </div>
        }
      >
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="primary"
              size="sm"
              onClick={() => runControl(startStream)}
              disabled={controlBusy || !canStart}
            >
              <Play className="h-3.5 w-3.5" aria-hidden="true" />
              Start
            </Button>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => runControl(pauseStream)}
              disabled={controlBusy || !canPause}
            >
              <Pause className="h-3.5 w-3.5" aria-hidden="true" />
              Pause
            </Button>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => runControl(resumeStream)}
              disabled={controlBusy || !canResume}
            >
              <Play className="h-3.5 w-3.5" aria-hidden="true" />
              Resume
            </Button>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => runControl(stopStream)}
              disabled={controlBusy || !canStop}
            >
              <Square className="h-3.5 w-3.5" aria-hidden="true" />
              Stop
            </Button>
            <Button
              variant="subtle"
              size="sm"
              onClick={handleResetReplay}
              disabled={controlBusy || syncing || !canReset}
              title="Stops replay, resets backend cursor and emitted count to 0, and clears retained session history"
            >
              <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
              Reset Replay
            </Button>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <label htmlFor="replay-speed-select" className="text-xs font-semibold text-[#18243B]">
              Playback Speed:
            </label>
            <select
              id="replay-speed-select"
              value={simState?.speed ?? 1}
              disabled={controlBusy || !simState}
              onChange={(e) => runControl(() => setStreamSpeed(Number(e.target.value)))}
              className="rounded-lg border border-[#CBD5E1] bg-white px-3 py-1.5 font-mono-tabular text-xs font-medium text-[#18243B]"
            >
              {SPEED_OPTIONS.map((spd) => (
                <option key={spd} value={spd}>
                  {spd}x
                </option>
              ))}
            </select>
            {connectionState !== 'connected' && (
              <Button variant="secondary" size="sm" onClick={manualReconnect}>
                Reconnect WS
              </Button>
            )}
          </div>
        </div>
      </SectionCard>

      {/* Session Metrics derived strictly from received events */}
      <section aria-label="Session telemetry metrics" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard
          label="Flows Observed (Session)"
          value={String(sessionStats.totalObserved)}
          sublabel={`Bounded buffer max ${MAX_LIVE_HISTORY} events`}
          badgeText="Session / Replay"
          badgeTone="neutral"
          icon={Activity}
          accent="blue"
        />
        <MetricCard
          label="Flagged Attacks / Blocks"
          value={String(sessionStats.attackFlagged)}
          sublabel="Stage 2 Attack or Stage 1 non-allow"
          badgeText="Live Session"
          badgeTone={sessionStats.attackFlagged > 0 ? 'danger' : 'neutral'}
          icon={ShieldAlert}
          accent="coral"
        />
        <MetricCard
          label="Anomaly Reviews"
          value={String(sessionStats.anomalyReviewCount)}
          sublabel="Stage 1 IsolationForest outliers"
          badgeText="Admin Review"
          badgeTone={sessionStats.anomalyReviewCount > 0 ? 'warning' : 'neutral'}
          icon={Radio}
          accent="amber"
        />
        <MetricCard
          label="Latest Event Time"
          value={formatEventTime(sessionStats.latestTimestamp)}
          sublabel={
            sessionStats.latestTimestamp
              ? 'Local time of last received event'
              : 'No traffic yet'
          }
          icon={Clock}
          accent="teal"
        />
      </section>

      {/* Charts */}
      <div className="grid gap-6 xl:grid-cols-3">
        <ChartContainer
          title="Traffic Activity Over Time"
          subtitle="Session events per 10s bucket (total vs flagged)"
          ariaLabel="Live traffic events per 10 second bucket"
        >
          {sessionStats.timeSeries.length === 0 ? (
            <div className="flex h-full items-center justify-center text-xs text-[#4C5D7A]">
              No traffic yet. Start replay or inject a synthetic flow.
            </div>
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={sessionStats.timeSeries} margin={{ top: 8, right: 8, left: -12, bottom: 4 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="bucket" tick={{ fontSize: 10, fill: '#4C5D7A' }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#4C5D7A' }} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar dataKey="total" name="Total" fill="#2563EB" isAnimationActive={false} radius={[3, 3, 0, 0]} />
                <Bar dataKey="flagged" name="Flagged" fill="#E05A54" isAnimationActive={false} radius={[3, 3, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          )}
        </ChartContainer>

        <ChartContainer
          title="Threat Severity Breakdown"
          subtitle={`Counts across ${sessionStats.totalObserved} observed flows`}
          ariaLabel="Session threat severity count bar chart"
        >
          {sessionStats.totalObserved === 0 ? (
            <div className="flex h-full items-center justify-center text-xs text-[#4C5D7A]">
              No traffic yet.
            </div>
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={sessionStats.severitySeries} margin={{ top: 8, right: 8, left: -12, bottom: 4 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="name" tick={{ fontSize: 11, fill: '#4C5D7A' }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#4C5D7A' }} />
                <Tooltip />
                <Bar dataKey="count" name="Events" fill="#0D9488" isAnimationActive={false} radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          )}
        </ChartContainer>

        <ChartContainer
          title="Predicted Label Distribution"
          subtitle={
            sessionStats.totalObserved < 3
              ? 'Requires at least 3 events to chart'
              : `Sample counts (${sessionStats.totalObserved} events)`
          }
          ariaLabel="Predicted action and attack family counts"
        >
          {sessionStats.totalObserved < 3 ? (
            <div className="flex h-full items-center justify-center text-center text-xs text-[#4C5D7A]">
              {sessionStats.totalObserved === 0
                ? 'No traffic yet.'
                : `Observed ${sessionStats.totalObserved} event(s); waiting for ≥ 3 events to avoid misleading distribution charts.`}
            </div>
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={sessionStats.familySeries} margin={{ top: 8, right: 8, left: -12, bottom: 4 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="name" tick={{ fontSize: 10, fill: '#4C5D7A' }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#4C5D7A' }} />
                <Tooltip />
                <Bar dataKey="count" name="Count" fill="#1C2949" isAnimationActive={false} radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          )}
        </ChartContainer>
      </div>

      {/* Synthetic Simulation Lab */}
      <SimulationLabPanel />

      {/* Live Event Feed Table */}
      <SectionCard
        title="Live Event Feed"
        subtitle={`Showing ${filteredEvents.length} of ${events.length} buffered session events`}
        action={
          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant={autoScrollPaused ? 'primary' : 'secondary'}
              size="sm"
              onClick={() => setAutoScrollPaused((p) => !p)}
            >
              {autoScrollPaused
                ? `Resume Visual Feed${bufferedCount > 0 ? ` (${bufferedCount} queued)` : ''}`
                : 'Pause Visual Feed'}
            </Button>
            <Button
              variant="ghost"
              size="sm"
              onClick={clearHistory}
              disabled={events.length === 0 && bufferedCount === 0}
              title="Clears retained browser table and charts only without resetting the backend simulator"
            >
              <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
              Clear Display
            </Button>
          </div>
        }
      >
        <div className="mb-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className="relative">
            <label htmlFor="live-search" className="sr-only">
              Search live events
            </label>
            <Search
              className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#4C5D7A]"
              aria-hidden="true"
            />
            <input
              id="live-search"
              type="search"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search ID, label, proto..."
              className="w-full rounded-lg border border-[#CBD5E1] bg-white py-2 pl-9 pr-3 text-xs text-[#18243B]"
            />
          </div>

          <div>
            <label htmlFor="live-stage-filter" className="sr-only">
              Filter by stage
            </label>
            <select
              id="live-stage-filter"
              value={stageFilter}
              onChange={(e) => setStageFilter(e.target.value)}
              className="w-full rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 text-xs text-[#18243B]"
            >
              <option value="all">All Stages</option>
              <option value="1">Stage 1 (UCI Policy)</option>
              <option value="2">Stage 2 (UNSW-NB15)</option>
            </select>
          </div>

          <div>
            <label htmlFor="live-severity-filter" className="sr-only">
              Filter by severity
            </label>
            <select
              id="live-severity-filter"
              value={severityFilter}
              onChange={(e) => setSeverityFilter(e.target.value)}
              className="w-full rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 text-xs text-[#18243B]"
            >
              <option value="all">All Severities</option>
              <option value="Critical">Critical</option>
              <option value="Medium">Medium</option>
              <option value="Low">Low</option>
            </select>
          </div>

          <div>
            <label htmlFor="live-category-filter" className="sr-only">
              Filter by predicted category
            </label>
            <select
              id="live-category-filter"
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              className="w-full rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 text-xs text-[#18243B]"
            >
              <option value="all">All Predicted Labels</option>
              {categoryOptions.map((cat) => (
                <option key={cat} value={cat}>
                  {cat}
                </option>
              ))}
            </select>
          </div>
        </div>

        {events.length === 0 ? (
          <EmptyState
            icon={Activity}
            badge={
              <StatusBadge tone={connectionState === 'connected' ? 'info' : 'warning'}>
                {connectionState === 'connected' ? 'No traffic yet' : wsBadge.label}
              </StatusBadge>
            }
            title="No flow events received in this session"
            description="Press Start in Replay Controls to stream curated test flows, or trigger a Synthetic Demonstration flow in the Simulation Lab above."
          />
        ) : (
          <div className="overflow-x-auto rounded-lg border border-[#DBE3F4]">
            <table className="min-w-full border-collapse text-left text-xs">
              <caption className="sr-only">
                Live monitored traffic events. Click any row to inspect incident details.
              </caption>
              <thead className="bg-[#F3F6FF] font-semibold uppercase tracking-wider text-[#4C5D7A]">
                <tr>
                  <th scope="col" className="border-b border-[#DBE3F4] px-3 py-2.5">
                    Time
                  </th>
                  <th scope="col" className="border-b border-[#DBE3F4] px-3 py-2.5">
                    Stage / Source
                  </th>
                  <th scope="col" className="border-b border-[#DBE3F4] px-3 py-2.5">
                    Proto
                  </th>
                  <th scope="col" className="border-b border-[#DBE3F4] px-3 py-2.5">
                    Flow Endpoints
                  </th>
                  <th scope="col" className="border-b border-[#DBE3F4] px-3 py-2.5">
                    Prediction
                  </th>
                  <th scope="col" className="border-b border-[#DBE3F4] px-3 py-2.5 text-right">
                    Threat
                  </th>
                  <th scope="col" className="border-b border-[#DBE3F4] px-3 py-2.5">
                    Severity
                  </th>
                  <th scope="col" className="border-b border-[#DBE3F4] px-3 py-2.5">
                    Advisory Action
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#EEF2FB] bg-white text-[#18243B]">
                {filteredEvents.length === 0 ? (
                  <tr>
                    <td colSpan={8} className="px-4 py-6 text-center text-[#4C5D7A]">
                      No events match the active filters.
                    </td>
                  </tr>
                ) : (
                  filteredEvents.map((item) => {
                    const { event, prediction, mitigation } = item;
                    const label = getPredictedLabel(item);
                    const tier = mitigation?.severity || prediction?.tier || 'Low';
                    const action = mitigation?.recommended_action || '—';
                    const destructive = isDestructiveRecommendation(action);

                    return (
                      <tr
                        key={`${event.event_id}::${event.timestamp}`}
                        onClick={() => setSelectedEvent(item)}
                        tabIndex={0}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter' || e.key === ' ') {
                            e.preventDefault();
                            setSelectedEvent(item);
                          }
                        }}
                        className="cursor-pointer transition-colors hover:bg-[#E8EDFF]/45 focus:bg-[#E8EDFF]/60"
                      >
                        <td className="whitespace-nowrap px-3 py-2.5 font-mono-tabular">
                          <div>{formatEventTime(event.timestamp)}</div>
                          <div className="text-[10px] text-[#4C5D7A]">{event.event_id}</div>
                        </td>
                        <td className="px-3 py-2.5">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <StatusBadge tone="dark">S{event.stage}</StatusBadge>
                            {event.is_synthetic ? (
                              <StatusBadge tone="warning">Synthetic</StatusBadge>
                            ) : (
                              <span className="text-[#4C5D7A]">{event.source}</span>
                            )}
                          </div>
                        </td>
                        <td className="px-3 py-2.5 font-mono-tabular">
                          {getEventProtocol(item)}
                        </td>
                        <td className="px-3 py-2.5 font-mono-tabular text-[#4C5D7A]">
                          {getEventEndpointSummary(item)}
                        </td>
                        <td className="px-3 py-2.5 font-mono-tabular font-semibold">
                          {label}
                        </td>
                        <td className="px-3 py-2.5 text-right font-mono-tabular font-semibold">
                          {prediction?.threat_score ?? 0}/100
                        </td>
                        <td className="px-3 py-2.5">
                          <StatusBadge tone={tierTone(tier)}>{tier}</StatusBadge>
                        </td>
                        <td className="px-3 py-2.5">
                          <span className="font-mono-tabular text-[#18243B]">{action}</span>
                          {destructive && (
                            <span className="ml-1 text-[10px] font-semibold text-[#B45309]">
                              (Review)
                            </span>
                          )}
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        )}
      </SectionCard>

      <IncidentDetailDrawer
        item={selectedEvent}
        onClose={() => setSelectedEvent(null)}
      />
    </div>
  );
}

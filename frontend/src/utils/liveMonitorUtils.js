export const MAX_LIVE_HISTORY = 200;

export function isValidSimulationState(state) {
  if (!state || typeof state !== 'object' || Array.isArray(state)) return false;
  return (
    typeof state.state === 'string' &&
    typeof state.cursor === 'number' &&
    Number.isFinite(state.cursor) &&
    state.cursor >= 0 &&
    typeof state.total_flows === 'number' &&
    Number.isFinite(state.total_flows) &&
    state.total_flows >= 0 &&
    typeof state.remaining_flows === 'number' &&
    Number.isFinite(state.remaining_flows) &&
    state.remaining_flows >= 0
  );
}

export function computeReconnectDelayMs(attempt, jitterFn = Math.random) {
  const base = Math.min(15000, 1000 * 2 ** Math.min(attempt, 4));
  const jitter = Math.round(jitterFn() * 400);
  return base + jitter;
}

export const DESTRUCTIVE_ACTIONS = new Set([
  'deny',
  'deny (cooldown)',
  'drop',
  'reset-both',
  'quarantine',
  'quarantine (admin review)',
  'review (model disagreement)',
]);

export function isDestructiveRecommendation(action) {
  if (!action) return false;
  return DESTRUCTIVE_ACTIONS.has(String(action).trim().toLowerCase());
}

/**
 * Safely parse and validate an incoming WebSocket message from /ws/live-monitor.
 * Returns normalized message object or null if malformed/unsupported.
 */
export function parseLiveMonitorMessage(rawData) {
  let payload = rawData;
  if (typeof rawData === 'string') {
    try {
      payload = JSON.parse(rawData);
    } catch {
      return null;
    }
  }

  if (!payload || typeof payload !== 'object' || Array.isArray(payload)) {
    return null;
  }

  if (payload.type === 'stream_status') {
    if (!payload.simulation_state || typeof payload.simulation_state !== 'object') {
      return null;
    }
    return {
      type: 'stream_status',
      simulation_state: payload.simulation_state,
    };
  }

  if (payload.type === 'flow_event') {
    if (
      payload.status !== 'ok' ||
      !payload.event ||
      typeof payload.event !== 'object' ||
      !payload.prediction ||
      typeof payload.prediction !== 'object'
    ) {
      return null;
    }
    if (!payload.event.event_id || !payload.event.timestamp) {
      return null;
    }
    return {
      type: 'flow_event',
      status: payload.status,
      event: payload.event,
      prediction: payload.prediction,
      mitigation: payload.mitigation && typeof payload.mitigation === 'object' ? payload.mitigation : null,
      simulation_state:
        payload.simulation_state && typeof payload.simulation_state === 'object'
          ? payload.simulation_state
          : null,
    };
  }

  return null;
}

export function getEventDedupKey(msg) {
  const id = msg?.event?.event_id;
  const ts = msg?.event?.timestamp;
  if (!id) return null;
  return ts ? `${id}::${ts}` : String(id);
}

/**
 * Prepend a validated flow_event while deduplicating by (event_id, timestamp)
 * and bounding total stored history.
 */
export function appendBoundedEvent(prevEvents, incomingMsg, maxHistory = MAX_LIVE_HISTORY) {
  const key = getEventDedupKey(incomingMsg);
  if (!key) return prevEvents;

  const exists = prevEvents.some((item) => getEventDedupKey(item) === key);
  if (exists) return prevEvents;

  const next = [incomingMsg, ...prevEvents];
  if (next.length > maxHistory) {
    return next.slice(0, maxHistory);
  }
  return next;
}

export function getPredictedLabel(msg) {
  const stage = msg?.event?.stage;
  const pred = msg?.prediction;
  if (!pred) return 'Unknown';
  if (stage === 1) {
    return pred.is_zero_day_anomaly ? 'Zero-Day Anomaly' : pred.predicted_action || 'Unknown';
  }
  return pred.is_attack ? pred.attack_family || 'Attack' : 'Normal';
}

export function isFlaggedEvent(msg) {
  const stage = msg?.event?.stage;
  const pred = msg?.prediction;
  if (!pred) return false;
  if (stage === 1) {
    return Boolean(pred.is_zero_day_anomaly) || (pred.predicted_action && pred.predicted_action !== 'allow');
  }
  return Boolean(pred.is_attack);
}

export function getEventProtocol(msg) {
  const features = msg?.event?.features;
  if (!features || typeof features !== 'object') return '—';
  if (features.proto) return String(features.proto).toUpperCase();
  if (msg?.event?.stage === 1) return 'TCP/UDP';
  return '—';
}

export function getEventEndpointSummary(msg) {
  const features = msg?.event?.features;
  if (!features || typeof features !== 'object') return 'No flow ports';
  if (
    features.source_port !== undefined &&
    features.destination_port !== undefined
  ) {
    return `:${features.source_port} → :${features.destination_port}`;
  }
  if (features.service && features.service !== 'unknown') {
    return `service: ${features.service}`;
  }
  return features.state ? `state: ${features.state}` : 'Flow features only';
}

/**
 * Compute all session/replay metrics strictly from actually received events.
 */
export function computeSessionStats(events) {
  const severityCounts = { Critical: 0, Medium: 0, Low: 0 };
  const familyCounts = new Map();
  const bucketMap = new Map();

  let attackFlagged = 0;
  let anomalyReviewCount = 0;
  let syntheticCount = 0;
  let replayCount = 0;
  let latestTimestamp = null;

  for (const item of events) {
    const pred = item.prediction || {};
    const mit = item.mitigation || {};
    const ts = item.event?.timestamp;

    if (item.event?.is_synthetic) {
      syntheticCount += 1;
    } else {
      replayCount += 1;
    }

    if (ts && (!latestTimestamp || ts > latestTimestamp)) {
      latestTimestamp = ts;
    }

    const flagged = isFlaggedEvent(item);
    if (flagged) attackFlagged += 1;
    if (pred.is_zero_day_anomaly) anomalyReviewCount += 1;

    const tier = mit.severity || pred.tier || 'Low';
    if (tier in severityCounts) {
      severityCounts[tier] += 1;
    } else {
      severityCounts.Low += 1;
    }

    const label = getPredictedLabel(item);
    familyCounts.set(label, (familyCounts.get(label) || 0) + 1);

    if (ts) {
      const date = new Date(ts);
      if (!Number.isNaN(date.getTime())) {
        // Group into 10-second UTC/local time buckets for clean time-series display
        const sec = Math.floor(date.getSeconds() / 10) * 10;
        const pad = (n) => String(n).padStart(2, '0');
        const bucketKey = `${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(sec)}`;
        const existing = bucketMap.get(bucketKey) || { bucket: bucketKey, total: 0, flagged: 0 };
        existing.total += 1;
        if (flagged) existing.flagged += 1;
        bucketMap.set(bucketKey, existing);
      }
    }
  }

  const timeSeries = Array.from(bucketMap.values()).reverse().slice(-20);
  const severitySeries = [
    { name: 'Critical', count: severityCounts.Critical },
    { name: 'Medium', count: severityCounts.Medium },
    { name: 'Low', count: severityCounts.Low },
  ];
  const familySeries = Array.from(familyCounts.entries())
    .map(([name, count]) => ({ name, count }))
    .sort((a, b) => b.count - a.count);

  return {
    totalObserved: events.length,
    attackFlagged,
    anomalyReviewCount,
    syntheticCount,
    replayCount,
    severityCounts,
    latestTimestamp,
    timeSeries,
    severitySeries,
    familySeries,
  };
}

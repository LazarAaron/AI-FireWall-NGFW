import test from 'node:test';
import assert from 'node:assert/strict';
import {
  ApiError,
  pauseStream,
  resetStream,
  resumeStream,
  setStreamSpeed,
  simulateAttack,
  startStream,
  stopStream,
} from '../src/services/api.js';
import {
  appendBoundedEvent,
  computeReconnectDelayMs,
  computeSessionStats,
  getEventEndpointSummary,
  getPredictedLabel,
  isDestructiveRecommendation,
  parseLiveMonitorMessage,
} from '../src/utils/liveMonitorUtils.js';

function makeFlowEvent(id, { stage = 2, ts = '2026-11-29T14:00:05Z', isAttack = true, family = 'DoS', tier = 'Critical', anomaly = false, action = 'allow', proto = 'tcp' } = {}) {
  return {
    type: 'flow_event',
    status: 'ok',
    event: {
      event_id: id,
      timestamp: ts,
      stage,
      event_type: 'replay',
      is_synthetic: false,
      source: stage === 1 ? 'UCI_Firewall' : 'UNSW_NB15',
      features: stage === 1 ? { source_port: 50000, destination_port: 443 } : { proto, service: 'http' },
    },
    prediction:
      stage === 1
        ? {
            predicted_action: action,
            is_zero_day_anomaly: anomaly,
            anomaly_score: -0.6,
            threat_score: anomaly ? 65 : 10,
            tier,
            model_version: 'v2',
          }
        : {
            is_attack: isAttack,
            attack_family: family,
            calibrated_attack_probability: isAttack ? 0.91 : 0.12,
            confidence: 0.78,
            threat_score: isAttack ? 91 : 12,
            tier,
            model_version: 'v2',
          },
    mitigation: {
      recommended_action: isAttack ? 'drop' : 'allow',
      severity: tier,
      threat_score: isAttack ? 91 : 12,
      reason: 'Advisory only',
      iptables_rule: '# ADVISORY SIMULATION ONLY',
    },
  };
}

test('parseLiveMonitorMessage safely rejects malformed JSON and incomplete payloads', () => {
  assert.equal(parseLiveMonitorMessage('{not-json'), null);
  assert.equal(parseLiveMonitorMessage(null), null);
  assert.equal(parseLiveMonitorMessage('[]'), null);
  assert.equal(parseLiveMonitorMessage(JSON.stringify({ type: 'unknown' })), null);
  assert.equal(
    parseLiveMonitorMessage(JSON.stringify({ type: 'flow_event', status: 'error' })),
    null,
  );

  const valid = parseLiveMonitorMessage(JSON.stringify(makeFlowEvent('sim-000001')));
  assert.equal(valid?.type, 'flow_event');
  assert.equal(valid?.event?.event_id, 'sim-000001');
});

test('appendBoundedEvent deduplicates identical (event_id, timestamp) and caps buffer', () => {
  const e1 = makeFlowEvent('sim-000001', { ts: '2026-11-29T14:00:01Z' });
  const e1Dup = makeFlowEvent('sim-000001', { ts: '2026-11-29T14:00:01Z' });
  const e1Reset = makeFlowEvent('sim-000001', { ts: '2026-11-29T14:01:01Z' });

  let list = [];
  list = appendBoundedEvent(list, e1, 3);
  list = appendBoundedEvent(list, e1Dup, 3);
  assert.equal(list.length, 1);

  list = appendBoundedEvent(list, e1Reset, 3);
  assert.equal(list.length, 2);

  list = appendBoundedEvent(list, makeFlowEvent('sim-000002'), 3);
  list = appendBoundedEvent(list, makeFlowEvent('sim-000003'), 3);
  assert.equal(list.length, 3);
  assert.equal(list[0].event.event_id, 'sim-000003');
});

test('computeSessionStats derives exact counts, severities, and buckets from events', () => {
  const events = [
    makeFlowEvent('sim-1', { stage: 2, isAttack: true, family: 'DoS', tier: 'Critical', ts: '2026-11-29T14:00:01Z' }),
    makeFlowEvent('sim-2', { stage: 2, isAttack: false, family: 'Normal', tier: 'Low', ts: '2026-11-29T14:00:05Z' }),
    makeFlowEvent('sim-3', { stage: 1, action: 'allow', anomaly: true, tier: 'Medium', ts: '2026-11-29T14:00:12Z' }),
  ];

  const stats = computeSessionStats(events);
  assert.equal(stats.totalObserved, 3);
  assert.equal(stats.attackFlagged, 2);
  assert.equal(stats.anomalyReviewCount, 1);
  assert.deepEqual(stats.severityCounts, { Critical: 1, Medium: 1, Low: 1 });
  assert.equal(stats.latestTimestamp, '2026-11-29T14:00:12Z');
  assert.equal(stats.timeSeries.length, 2);
  assert.equal(getPredictedLabel(events[2]), 'Zero-Day Anomaly');
  assert.equal(getEventEndpointSummary(events[2]), ':50000 → :443');
});

test('computeReconnectDelayMs uses bounded exponential backoff with jitter', () => {
  assert.equal(computeReconnectDelayMs(0, () => 0), 1000);
  assert.equal(computeReconnectDelayMs(1, () => 0.5), 2200);
  assert.equal(computeReconnectDelayMs(10, () => 1), 15400);
});

test('isDestructiveRecommendation flags destructive actions for human-review warning', () => {
  assert.equal(isDestructiveRecommendation('drop'), true);
  assert.equal(isDestructiveRecommendation('reset-both'), true);
  assert.equal(isDestructiveRecommendation('deny (cooldown)'), true);
  assert.equal(isDestructiveRecommendation('quarantine (admin review)'), true);
  assert.equal(isDestructiveRecommendation('allow'), false);
});

test('replay control and synthetic injection API helpers send expected requests and handle offline errors', async (t) => {
  const originalFetch = globalThis.fetch;
  const calls = [];
  t.after(() => {
    globalThis.fetch = originalFetch;
  });

  globalThis.fetch = async (url, opts) => {
    calls.push({ url: String(url), method: opts.method, body: opts.body });
    return new Response(JSON.stringify({ state: 'running', speed: 5 }), {
      status: 200,
      headers: { 'content-type': 'application/json' },
    });
  };

  await startStream();
  await pauseStream();
  await resumeStream();
  await stopStream();
  await resetStream();
  await setStreamSpeed(5);
  await simulateAttack('dos');

  assert.equal(calls.length, 7);
  assert.match(calls[0].url, /\/api\/v1\/stream\/start$/);
  assert.match(calls[5].url, /\/api\/v1\/stream\/speed$/);
  assert.equal(JSON.parse(calls[5].body).speed, 5);
  assert.match(calls[6].url, /\/api\/v1\/simulate-attack\/dos$/);

  globalThis.fetch = async () => {
    throw new TypeError('Failed to fetch');
  };
  await assert.rejects(() => startStream(), (err) => err instanceof ApiError && err.code === 'NETWORK_ERROR');
});

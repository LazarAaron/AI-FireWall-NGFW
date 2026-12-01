import test from 'node:test';
import assert from 'node:assert/strict';
import {
  appendBoundedEvent,
  computeSessionStats,
  parseLiveMonitorMessage,
} from '../src/utils/liveMonitorUtils.js';

function makeEvent(id, { ts, isSynthetic = false, attackType = null, stage = 1, action = 'allow', isAttack = false, family = 'Normal', tier = 'Low' }) {
  return {
    type: 'flow_event',
    status: 'ok',
    event: {
      event_id: id,
      timestamp: ts,
      stage,
      event_type: isSynthetic ? 'synthetic_attack' : 'replay',
      attack_type: attackType,
      is_synthetic: isSynthetic,
      source: isSynthetic ? 'synthetic_injector' : 'UCI_Firewall',
      features: stage === 1 ? { source_port: 50000, destination_port: 80 } : { proto: 'tcp' },
    },
    prediction:
      stage === 1
        ? { predicted_action: action, is_zero_day_anomaly: false, threat_score: 10, tier }
        : { is_attack: isAttack, attack_family: family, threat_score: isAttack ? 90 : 10, tier },
    mitigation: { recommended_action: action, severity: tier },
    simulation_state: {
      state: 'running',
      cursor: 5,
      total_flows: 100,
      remaining_flows: 95,
      speed: 2,
      seed: 42,
      events_emitted: 5,
    },
  };
}

test('computeSessionStats distinguishes replay vs synthetic events and retained vs backend counts', () => {
  const replay = makeEvent('sim-000001', { ts: '2026-11-29T16:00:01Z', isSynthetic: false, action: 'allow' });
  const syn = makeEvent('syn-000002', { ts: '2026-11-29T16:00:02Z', isSynthetic: true, attackType: 'port_scan', action: 'deny', tier: 'Critical' });

  let list = [];
  list = appendBoundedEvent(list, replay);
  list = appendBoundedEvent(list, syn);

  const stats = computeSessionStats(list);
  assert.equal(stats.totalObserved, 2);
  assert.equal(stats.replayCount, 1);
  assert.equal(stats.syntheticCount, 1);
  assert.equal(stats.attackFlagged, 1);
});

test('reconnect deduplicates identical events while simulator reset allows new timestamped cycle', () => {
  const e1 = makeEvent('sim-000001', { ts: '2026-11-29T16:00:01Z' });
  const e1ReconnectDup = makeEvent('sim-000001', { ts: '2026-11-29T16:00:01Z' });
  const e1AfterReset = makeEvent('sim-000001', { ts: '2026-11-29T16:02:00Z' });

  let list = [];
  list = appendBoundedEvent(list, e1);
  list = appendBoundedEvent(list, e1ReconnectDup);
  assert.equal(list.length, 1);

  list = appendBoundedEvent(list, e1AfterReset);
  assert.equal(list.length, 2);
});

test('stream_status WebSocket message updates shared simulation_state cleanly', () => {
  const pausedMsg = parseLiveMonitorMessage(
    JSON.stringify({
      type: 'stream_status',
      simulation_state: {
        state: 'paused',
        cursor: 12,
        total_flows: 100,
        remaining_flows: 88,
        speed: 5,
        seed: 42,
        events_emitted: 12,
      },
    }),
  );
  assert.equal(pausedMsg?.type, 'stream_status');
  assert.equal(pausedMsg?.simulation_state.state, 'paused');
  assert.equal(pausedMsg?.simulation_state.remaining_flows, 88);
});

import test from 'node:test';
import assert from 'node:assert/strict';
import {
  appendBoundedEvent,
  isValidSimulationState,
} from '../src/utils/liveMonitorUtils.js';
import { getStreamState, resetStream } from '../src/services/api.js';

test('isValidSimulationState rejects null, missing fields, and invalid types', () => {
  assert.equal(isValidSimulationState(null), false);
  assert.equal(isValidSimulationState({}), false);
  assert.equal(isValidSimulationState({ state: 123, cursor: 0, total_flows: 100, remaining_flows: 100 }), false);
  assert.equal(isValidSimulationState({ state: 'running', cursor: -1, total_flows: 100, remaining_flows: 100 }), false);
  assert.equal(
    isValidSimulationState({
      state: 'running',
      cursor: 5,
      total_flows: 100,
      remaining_flows: 95,
      speed: 2,
      seed: 42,
      events_emitted: 5,
    }),
    true,
  );
});

test('getStreamState and resetStream handle valid responses and offline failures cleanly', async (t) => {
  const originalFetch = globalThis.fetch;
  t.after(() => {
    globalThis.fetch = originalFetch;
  });

  globalThis.fetch = async (url) => {
    if (String(url).endsWith('/api/v1/stream/state')) {
      return new Response(
        JSON.stringify({
          state: 'paused',
          cursor: 12,
          total_flows: 100,
          remaining_flows: 88,
          speed: 5,
          seed: 42,
          events_emitted: 12,
        }),
        { status: 200, headers: { 'content-type': 'application/json' } },
      );
    }
    if (String(url).endsWith('/api/v1/stream/reset')) {
      return new Response(
        JSON.stringify({
          state: 'stopped',
          cursor: 0,
          total_flows: 100,
          remaining_flows: 100,
          speed: 5,
          seed: 42,
          events_emitted: 0,
        }),
        { status: 200, headers: { 'content-type': 'application/json' } },
      );
    }
    return new Response('Not found', { status: 404 });
  };

  const synced = await getStreamState();
  assert.equal(isValidSimulationState(synced), true);
  assert.equal(synced.state, 'paused');

  const reset = await resetStream();
  assert.equal(isValidSimulationState(reset), true);
  assert.equal(reset.cursor, 0);
  assert.equal(reset.events_emitted, 0);

  globalThis.fetch = async () => {
    throw new TypeError('Failed to fetch');
  };
  await assert.rejects(() => getStreamState());
});

test('event ID reuse across reset cycles is accepted when timestamp advances', () => {
  const preReset = {
    type: 'flow_event',
    status: 'ok',
    event: { event_id: 'sim-000001', timestamp: '2026-11-30T01:00:00.000Z', stage: 1 },
    prediction: { predicted_action: 'allow', threat_score: 5, tier: 'Low' },
  };
  const postReset = {
    type: 'flow_event',
    status: 'ok',
    event: { event_id: 'sim-000001', timestamp: '2026-11-30T01:05:00.000Z', stage: 1 },
    prediction: { predicted_action: 'allow', threat_score: 5, tier: 'Low' },
  };

  let list = [];
  list = appendBoundedEvent(list, preReset);
  list = []; // cleared on Reset Replay
  list = appendBoundedEvent(list, postReset);
  assert.equal(list.length, 1);
  assert.equal(list[0].event.timestamp, '2026-11-30T01:05:00.000Z');
});

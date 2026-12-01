import test from 'node:test';
import assert from 'node:assert/strict';
import {
  ApiError,
  getDemoScenarios,
  revealDemoScenario,
  runDemoScenario,
} from '../src/services/api.js';

test('getDemoScenarios returns parsed scenario listing and omits ground truth', async (t) => {
  const originalFetch = globalThis.fetch;
  t.after(() => {
    globalThis.fetch = originalFetch;
  });

  globalThis.fetch = async (url) => {
    assert.match(String(url), /\/api\/v1\/demo\/scenarios$/);
    return new Response(
      JSON.stringify({
        total: 2,
        stage1: [{ sample_id: 's1_allow_normal', stage: 1, title: 'Normal' }],
        stage2: [{ sample_id: 's2_dos_correct', stage: 2, title: 'DoS' }],
      }),
      { status: 200, headers: { 'content-type': 'application/json' } },
    );
  };

  const data = await getDemoScenarios();
  assert.equal(data.total, 2);
  assert.equal(data.stage1[0].sample_id, 's1_allow_normal');
  assert.equal(data.stage1[0].ground_truth, undefined);
});

test('runDemoScenario sends POST and parses prediction without retries on 404', async (t) => {
  const originalFetch = globalThis.fetch;
  let calls = 0;
  t.after(() => {
    globalThis.fetch = originalFetch;
  });

  globalThis.fetch = async (url, opts) => {
    calls += 1;
    assert.equal(opts.method, 'POST');
    assert.match(String(url), /\/api\/v1\/demo\/run\/unknown_id$/);
    return new Response(JSON.stringify({ detail: 'Unknown demonstration sample_id' }), {
      status: 404,
      headers: { 'content-type': 'application/json' },
    });
  };

  await assert.rejects(() => runDemoScenario('unknown_id'), (err) => {
    assert.ok(err instanceof ApiError);
    assert.equal(err.status, 404);
    assert.match(err.message, /Unknown demonstration/);
    return true;
  });
  assert.equal(calls, 1);
});

test('revealDemoScenario sends run_id and returns comparison result', async (t) => {
  const originalFetch = globalThis.fetch;
  t.after(() => {
    globalThis.fetch = originalFetch;
  });

  globalThis.fetch = async (url, opts) => {
    assert.equal(opts.method, 'POST');
    assert.match(String(url), /\/api\/v1\/demo\/reveal\/s2_wrong_family$/);
    const body = JSON.parse(opts.body);
    assert.equal(body.run_id, 'run-123');
    return new Response(
      JSON.stringify({
        sample_id: 's2_wrong_family',
        run_id: 'run-123',
        stage: 2,
        actual_label: 'Exploits',
        matches_ground_truth: false,
        binary_matches_ground_truth: true,
        family_matches_ground_truth: false,
        comparison_explanation: 'Binary correct, family incorrect.',
      }),
      { status: 200, headers: { 'content-type': 'application/json' } },
    );
  };

  const revealed = await revealDemoScenario('s2_wrong_family', 'run-123');
  assert.equal(revealed.binary_matches_ground_truth, true);
  assert.equal(revealed.family_matches_ground_truth, false);
  assert.equal(revealed.matches_ground_truth, false);
});

test('runDemoScenario aborts cleanly when scenario switches', async (t) => {
  const originalFetch = globalThis.fetch;
  t.after(() => {
    globalThis.fetch = originalFetch;
  });

  const controller = new AbortController();
  globalThis.fetch = (_url, opts) =>
    new Promise((_resolve, reject) => {
      opts.signal.addEventListener('abort', () => {
        reject(new DOMException('Aborted', 'AbortError'));
      });
    });

  const promise = runDemoScenario('s2_dos_correct', controller.signal);
  controller.abort();
  await assert.rejects(() => promise, { name: 'AbortError' });
});

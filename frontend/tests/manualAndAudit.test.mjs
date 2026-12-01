import test from 'node:test';
import assert from 'node:assert/strict';
import {
  ApiError,
  auditLogs,
  classifyAttack,
  predictPolicy,
} from '../src/services/api.js';
import {
  STAGE1_ILLUSTRATIVE_DEFAULT,
  STAGE2_ILLUSTRATIVE_DEFAULT,
  buildStage1Payload,
  buildStage2Payload,
  parseManualJsonInput,
} from '../src/utils/manualTesterUtils.js';
import {
  MAX_CSV_UPLOAD_BYTES,
  summarizeAuditResults,
  validateCsvFileSelection,
} from '../src/utils/policyAuditorUtils.js';

test('buildStage1Payload validates required fields, port range, and negative values', () => {
  const ok = buildStage1Payload(STAGE1_ILLUSTRATIVE_DEFAULT);
  assert.equal(ok.valid, true);
  assert.equal(ok.payload.source_port, 57346);
  assert.equal(ok.payload.src_ip, undefined);

  const badPort = buildStage1Payload({ ...STAGE1_ILLUSTRATIVE_DEFAULT, destination_port: '70000' });
  assert.equal(badPort.valid, false);
  assert.match(badPort.errors.destination_port, /65535/);

  const badNeg = buildStage1Payload({ ...STAGE1_ILLUSTRATIVE_DEFAULT, bytes: '-5' });
  assert.equal(badNeg.valid, false);
  assert.match(badNeg.errors.bytes, /non-negative/);
});

test('buildStage2Payload preserves all 42 required UNSW-NB15 fields including stcpb and dtcpb', () => {
  const ok = buildStage2Payload(STAGE2_ILLUSTRATIVE_DEFAULT, '');
  assert.equal(ok.valid, true);
  assert.equal(Object.keys(ok.payload.features).length, 42);
  assert.equal(ok.payload.features.stcpb, 0);
  assert.equal(ok.payload.features.dtcpb, 0);

  const badInt = buildStage2Payload({ ...STAGE2_ILLUSTRATIVE_DEFAULT, spkts: '1.5' });
  assert.equal(badInt.valid, false);
  assert.match(badInt.errors.spkts, /whole integer/);
});

test('parseManualJsonInput rejects malformed JSON and missing keys', () => {
  const badSyntax = parseManualJsonInput('{bad json', 1);
  assert.equal(badSyntax.valid, false);
  assert.match(badSyntax.error, /Invalid JSON/);

  const missingKey = parseManualJsonInput('{"source_port": 80}', 1);
  assert.equal(missingKey.valid, false);
  assert.match(missingKey.error, /Missing required Stage 1/);

  const { payload } = buildStage2Payload(STAGE2_ILLUSTRATIVE_DEFAULT);
  const validS2 = parseManualJsonInput(JSON.stringify(payload), 2);
  assert.equal(validS2.valid, true);
  assert.equal(Object.keys(validS2.payload.features).length, 42);
});

test('validateCsvFileSelection enforces .csv extension, non-empty, and 5 MB limit', () => {
  assert.equal(validateCsvFileSelection({ name: 'logs.txt', size: 100 }).valid, false);
  assert.equal(validateCsvFileSelection({ name: 'empty.csv', size: 0 }).valid, false);
  assert.equal(
    validateCsvFileSelection({ name: 'huge.csv', size: MAX_CSV_UPLOAD_BYTES + 1 }).valid,
    false,
  );
  assert.equal(validateCsvFileSelection({ name: 'valid.csv', size: 2048 }).valid, true);
});

test('summarizeAuditResults derives action and severity counts strictly from backend mismatches', () => {
  const summary = summarizeAuditResults({
    total_scanned: 10,
    mismatch_count: 2,
    mismatches: [
      { row_index: 0, destination_port: 445, ai_predicted_action: 'drop', threat_score: 90 },
      { row_index: 3, destination_port: 22, ai_predicted_action: 'deny', threat_score: 70 },
    ],
  });
  assert.equal(summary.totalScanned, 10);
  assert.equal(summary.mismatchCount, 2);
  assert.deepEqual(summary.actionCounts, { drop: 1, deny: 1 });
  assert.deepEqual(summary.severityCounts, { Critical: 1, Medium: 1, Low: 0 });
});

test('predictPolicy, classifyAttack, and auditLogs handle JSON/CSV responses and errors', async (t) => {
  const originalFetch = globalThis.fetch;
  t.after(() => {
    globalThis.fetch = originalFetch;
  });

  globalThis.fetch = async (url) => {
    if (String(url).includes('predict-policy')) {
      return new Response(JSON.stringify({ predicted_action: 'allow', threat_score: 10 }), {
        status: 200,
        headers: { 'content-type': 'application/json' },
      });
    }
    if (String(url).includes('classify-attack')) {
      return new Response(JSON.stringify({ is_attack: true, attack_family: 'DoS', threat_score: 95 }), {
        status: 200,
        headers: { 'content-type': 'application/json' },
      });
    }
    if (String(url).includes('export_format=csv')) {
      return new Response('row_index,destination_port\n0,445\n', {
        status: 200,
        headers: { 'content-type': 'text/csv' },
      });
    }
    return new Response(JSON.stringify({ detail: 'Server error' }), {
      status: 500,
      headers: { 'content-type': 'application/json' },
    });
  };

  const p1 = await predictPolicy(buildStage1Payload(STAGE1_ILLUSTRATIVE_DEFAULT).payload);
  assert.equal(p1.predicted_action, 'allow');

  const p2 = await classifyAttack(buildStage2Payload(STAGE2_ILLUSTRATIVE_DEFAULT).payload);
  assert.equal(p2.attack_family, 'DoS');

  const csvOut = await auditLogs(new Blob(['a,b'], { type: 'text/csv' }), { exportFormat: 'csv' });
  assert.match(csvOut, /row_index,destination_port/);

  await assert.rejects(
    () => auditLogs(new Blob(['a,b'], { type: 'text/csv' }), { exportFormat: 'json' }),
    (err) => err instanceof ApiError && err.status === 500,
  );
});

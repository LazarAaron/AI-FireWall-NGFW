import test from 'node:test';
import assert from 'node:assert/strict';
import {
  extractPerClassMetrics,
  formatPct,
  formatSupport,
  normalizeConfusionMatrix,
} from '../src/utils/modelAnalyticsUtils.js';

const ACTUAL_SHAPE_FIXTURE = {
  official_test_metrics: {
    per_class_comparison: [
      { stage: 1, candidate: 'v1_stage1_baseline', class_name: 'allow', precision: 0.9997, recall: 0.9999, f1: 0.9998, support: 7488 },
      { stage: 1, candidate: 'v1_stage1_baseline', class_name: 'deny', precision: 0.9975, recall: 0.9944, f1: 0.996, support: 1608 },
      { stage: 1, candidate: 'v1_stage1_baseline', class_name: 'drop', precision: 0.9974, recall: 1.0, f1: 0.9987, support: 2327 },
      { stage: 1, candidate: 'v1_stage1_baseline', class_name: 'reset-both', precision: 0.8889, recall: 0.7273, f1: 0.8, support: 11 },
      { stage: 1, candidate: 'v2_stage1_full_15', class_name: 'allow', precision: 0.9997, recall: 0.9999, f1: 0.9998, support: 7488 },
      { stage: 1, candidate: 'v2_stage1_full_15', class_name: 'deny', precision: 0.9975, recall: 0.9944, f1: 0.996, support: 1608 },
      { stage: 1, candidate: 'v2_stage1_full_15', class_name: 'drop', precision: 0.9974, recall: 1.0, f1: 0.9987, support: 2327 },
      { stage: 1, candidate: 'v2_stage1_full_15', class_name: 'reset-both', precision: 0.8889, recall: 0.7273, f1: 0.8, support: 11 },
      { stage: 2, candidate: 'v1_stage2_baseline', class_name: 'Analysis', precision: 0.0328, recall: 0.1182, f1: 0.0514, support: 677 },
      { stage: 2, candidate: 'v2_stage2_B_tuned', class_name: 'Analysis', precision: 0.047, recall: 0.1137, f1: 0.0666, support: 677 },
      { stage: 2, candidate: 'v2_stage2_B_tuned', class_name: 'Normal', precision: 0.9371, recall: 0.8395, f1: 0.8856, support: 37000 },
      { stage: 2, candidate: 'v2_stage2_B_tuned', class_name: 'ZeroTest', precision: 0, recall: 0.0, f1: 0, support: 0 },
    ],
    confusion_matrices: {
      stage1: {
        v2_stage1_full_15: [
          [7487, 1, 0, 0],
          [2, 1599, 6, 1],
          [0, 0, 2327, 0],
          [0, 3, 0, 8],
        ],
      },
    },
  },
};

test('extractPerClassMetrics resolves integer stage 1 and stage 2 rows and v1/v2 candidates', () => {
  const s1 = extractPerClassMetrics(ACTUAL_SHAPE_FIXTURE, 'stage1', 'v2_stage1_full_15');
  assert.equal(s1.status, 'ok');
  assert.deepEqual(s1.candidates, ['v1_stage1_baseline', 'v2_stage1_full_15']);
  assert.equal(s1.rows.length, 4);
  assert.equal(s1.rows[3].class_name, 'reset-both');
  assert.equal(formatPct(s1.rows[0].precision), '99.97%');
  assert.equal(formatSupport(s1.rows[0].support), '7,488');

  const s1v1 = extractPerClassMetrics(ACTUAL_SHAPE_FIXTURE, 'stage1', 'v1_stage1_baseline');
  assert.equal(s1v1.activeCandidate, 'v1_stage1_baseline');
  assert.equal(s1v1.rows.length, 4);

  const s2 = extractPerClassMetrics(ACTUAL_SHAPE_FIXTURE, 'stage2', 'v2_stage2_B_tuned');
  assert.equal(s2.status, 'ok');
  assert.deepEqual(s2.candidates, ['v1_stage2_baseline', 'v2_stage2_B_tuned']);
  assert.equal(s2.rows.length, 3);
  assert.equal(formatPct(s2.rows[1].recall), '83.95%');
});

test('extractPerClassMetrics preserves zero-valued precision, recall, F1, and support', () => {
  const s2 = extractPerClassMetrics(ACTUAL_SHAPE_FIXTURE, 'stage2', 'v2_stage2_B_tuned');
  const zeroRow = s2.rows.find((r) => r.class_name === 'ZeroTest');
  assert.ok(zeroRow);
  assert.equal(zeroRow.precision, 0);
  assert.equal(formatPct(zeroRow.precision), '0.00%');
  assert.equal(formatPct(zeroRow.recall), '0.00%');
  assert.equal(formatPct(zeroRow.f1), '0.00%');
  assert.equal(formatSupport(zeroRow.support), '0');
});

test('extractPerClassMetrics handles nested object shape and missing/unexpected data explicitly', () => {
  const nested = {
    official_test_metrics: {
      per_class_comparison: {
        stage1: {
          v2_stage1_full_15: [{ class_name: 'allow', precision: 0.99, recall: 1, f1: 0.995, support: 100 }],
        },
      },
    },
  };
  const okNested = extractPerClassMetrics(nested, 'stage1', 'v2_stage1_full_15');
  assert.equal(okNested.status, 'ok');
  assert.equal(okNested.rows.length, 1);

  const missing = extractPerClassMetrics({ official_test_metrics: {} }, 'stage2', 'v2_stage2_B_tuned');
  assert.equal(missing.status, 'missing');
  assert.match(missing.message, /not present/);

  const badType = extractPerClassMetrics(
    { official_test_metrics: { per_class_comparison: 'invalid' } },
    'stage2',
    'v2_stage2_B_tuned',
  );
  assert.equal(badType.status, 'invalid');
});

test('normalizeConfusionMatrix handles 2D numeric arrays using fallback class labels', () => {
  const cm = normalizeConfusionMatrix(
    ACTUAL_SHAPE_FIXTURE.official_test_metrics.confusion_matrices.stage1.v2_stage1_full_15,
    ['allow', 'deny', 'drop', 'reset-both'],
  );
  assert.deepEqual(cm.labels, ['allow', 'deny', 'drop', 'reset-both']);
  assert.equal(cm.matrix.length, 4);
  assert.equal(cm.matrix[0][0], 7487);
});

export function normalizeStageNumber(stage) {
  if (stage === 1 || stage === '1' || stage === 'stage1') return 1;
  if (stage === 2 || stage === '2' || stage === 'stage2') return 2;
  return null;
}

export function formatPct(val, digits = 2) {
  if (typeof val !== 'number' || !Number.isFinite(val)) return '—';
  return `${(val * 100).toFixed(digits)}%`;
}

export function formatSupport(val) {
  if (typeof val !== 'number' || !Number.isFinite(val)) return '—';
  return Math.trunc(val).toLocaleString();
}

/**
 * Extract per-class official-test rows and available candidates from GET /api/v1/metrics.
 * Preserves zero-valued metrics (0 / 0.0) and reports missing/unexpected schemas explicitly.
 */
export function extractPerClassMetrics(metricsPayload, selectedStage, selectedCandidate) {
  const stageNum = normalizeStageNumber(selectedStage);
  if (stageNum === null) {
    return {
      status: 'invalid',
      candidates: [],
      activeCandidate: '',
      rows: [],
      message: `Unsupported stage selector: ${String(selectedStage)}`,
    };
  }

  const rawPerClass = metricsPayload?.official_test_metrics?.per_class_comparison;
  if (rawPerClass === undefined || rawPerClass === null) {
    if (import.meta?.env?.DEV) {
      console.warn('[ModelAnalytics] official_test_metrics.per_class_comparison is missing.');
    }
    return {
      status: 'missing',
      candidates: [],
      activeCandidate: '',
      rows: [],
      message: 'Per-class official test breakdown is not present in /api/v1/metrics.',
    };
  }

  let normalizedRecords = [];
  if (Array.isArray(rawPerClass)) {
    normalizedRecords = rawPerClass;
  } else if (typeof rawPerClass === 'object') {
    // Support nested object map { stage1: { candidate: [...] }, stage2: { ... } } if ever returned
    const stageKey = `stage${stageNum}`;
    const stageObj = rawPerClass[stageKey] || rawPerClass[String(stageNum)];
    if (stageObj && typeof stageObj === 'object') {
      for (const [cand, items] of Object.entries(stageObj)) {
        if (Array.isArray(items)) {
          for (const item of items) {
            normalizedRecords.push({ ...item, stage: stageNum, candidate: item.candidate || cand });
          }
        }
      }
    }
  } else {
    if (import.meta?.env?.DEV) {
      console.warn('[ModelAnalytics] Unexpected per_class_comparison type:', typeof rawPerClass);
    }
    return {
      status: 'invalid',
      candidates: [],
      activeCandidate: '',
      rows: [],
      message: 'Unexpected per-class metrics format returned by backend.',
    };
  }

  const stageRecords = normalizedRecords.filter(
    (r) => r && normalizeStageNumber(r.stage) === stageNum,
  );

  if (stageRecords.length === 0) {
    return {
      status: 'missing',
      candidates: [],
      activeCandidate: '',
      rows: [],
      message: `No per-class official test results are stored for Stage ${stageNum}.`,
    };
  }

  const candidates = Array.from(
    new Set(stageRecords.map((r) => String(r.candidate || '')).filter(Boolean)),
  );
  const activeCandidate = candidates.includes(selectedCandidate)
    ? selectedCandidate
    : candidates[0] || '';

  const rows = stageRecords
    .filter((r) => String(r.candidate || '') === activeCandidate)
    .map((r) => ({
      stage: stageNum,
      candidate: String(r.candidate),
      class_name: String(r.class_name ?? 'Unknown'),
      precision: typeof r.precision === 'number' && Number.isFinite(r.precision) ? r.precision : null,
      recall: typeof r.recall === 'number' && Number.isFinite(r.recall) ? r.recall : null,
      f1: typeof r.f1 === 'number' && Number.isFinite(r.f1) ? r.f1 : null,
      support: typeof r.support === 'number' && Number.isFinite(r.support) ? r.support : null,
    }));

  return {
    status: rows.length > 0 ? 'ok' : 'missing',
    candidates,
    activeCandidate,
    rows,
    message:
      rows.length > 0
        ? null
        : `Per-class results are unavailable for candidate '${activeCandidate}'.`,
  };
}

/**
 * Normalize confusion matrix entry (supports both raw 2D arrays and {labels, matrix} objects).
 */
export function normalizeConfusionMatrix(matrixEntry, fallbackLabels = []) {
  if (!matrixEntry) return null;

  if (Array.isArray(matrixEntry) && matrixEntry.length > 0 && Array.isArray(matrixEntry[0])) {
    const labels =
      fallbackLabels.length === matrixEntry.length
        ? fallbackLabels
        : matrixEntry.map((_, idx) => `Class ${idx}`);
    return { labels, matrix: matrixEntry };
  }

  if (typeof matrixEntry === 'object') {
    const matrix = matrixEntry.matrix || matrixEntry.counts || [];
    const labels = matrixEntry.labels || matrixEntry.classes || fallbackLabels;
    if (Array.isArray(matrix) && matrix.length > 0) {
      return {
        labels:
          Array.isArray(labels) && labels.length === matrix.length
            ? labels
            : matrix.map((_, idx) => `Class ${idx}`),
        matrix,
      };
    }
  }

  return null;
}

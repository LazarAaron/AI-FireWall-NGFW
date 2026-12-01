export const API_BASE_URL = (
  import.meta.env?.VITE_API_BASE_URL || 'http://127.0.0.1:8000'
).replace(/\/+$/, '');

export const WS_URL =
  import.meta.env?.VITE_WS_URL || 'ws://127.0.0.1:8000/ws/live-monitor';

export class ApiError extends Error {
  constructor(message, { status = 0, code = 'NETWORK_ERROR', details = null } = {}) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

function combineSignals(externalSignal, timeoutMs) {
  const controller = new AbortController();
  const timer = setTimeout(() => {
    controller.abort(new DOMException('Request timed out', 'TimeoutError'));
  }, timeoutMs);

  const onExternalAbort = () => {
    controller.abort(externalSignal.reason);
  };

  if (externalSignal) {
    if (externalSignal.aborted) {
      controller.abort(externalSignal.reason);
    } else {
      externalSignal.addEventListener('abort', onExternalAbort, { once: true });
    }
  }

  return {
    signal: controller.signal,
    cleanup: () => {
      clearTimeout(timer);
      if (externalSignal) {
        externalSignal.removeEventListener('abort', onExternalAbort);
      }
    },
  };
}

async function parseBody(response) {
  const contentType = response.headers.get('content-type') || '';
  if (contentType.includes('application/json')) {
    return response.json();
  }
  const text = await response.text();
  return text ? { detail: text } : null;
}

export async function apiRequest(
  path,
  { method = 'GET', body, signal, timeoutMs = 8000, retries } = {},
) {
  const maxRetries = retries ?? (method === 'GET' ? 1 : 0);
  const url = `${API_BASE_URL}${path.startsWith('/') ? path : `/${path}`}`;

  let lastError = null;
  for (let attempt = 0; attempt <= maxRetries; attempt += 1) {
    const { signal: mergedSignal, cleanup } = combineSignals(signal, timeoutMs);
    try {
      const response = await fetch(url, {
        method,
        headers: {
          Accept: 'application/json',
          ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
        },
        ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
        signal: mergedSignal,
      });

      const payload = await parseBody(response);

      if (!response.ok) {
        const message =
          (payload && (payload.detail || payload.message || payload.error)) ||
          `HTTP ${response.status} ${response.statusText}`;
        const err = new ApiError(message, {
          status: response.status,
          code: response.status >= 500 ? 'SERVER_ERROR' : 'HTTP_ERROR',
          details: payload,
        });
        if (response.status >= 500 && attempt < maxRetries) {
          lastError = err;
          continue;
        }
        throw err;
      }

      return payload;
    } catch (error) {
      if (error instanceof ApiError) {
        throw error;
      }
      if (signal?.aborted) {
        throw error;
      }
      const isTimeout = error?.name === 'TimeoutError';
      const wrapped = new ApiError(
        isTimeout
          ? `Backend request to ${path} timed out after ${timeoutMs} ms`
          : `Unable to reach backend at ${API_BASE_URL}. Ensure FastAPI is running on localhost.`,
        {
          status: 0,
          code: isTimeout ? 'TIMEOUT' : 'NETWORK_ERROR',
          details: error?.message || null,
        },
      );
      lastError = wrapped;
      if (attempt < maxRetries) {
        continue;
      }
      throw wrapped;
    } finally {
      cleanup();
    }
  }

  throw lastError;
}

export function getHealth(signal) {
  return apiRequest('/health', { signal });
}

export function getMetrics(signal) {
  return apiRequest('/api/v1/metrics', { signal });
}

export function getStreamState(signal) {
  return apiRequest('/api/v1/stream/state', { signal });
}

export function startStream(signal) {
  return apiRequest('/api/v1/stream/start', { method: 'POST', signal, retries: 0 });
}

export function pauseStream(signal) {
  return apiRequest('/api/v1/stream/pause', { method: 'POST', signal, retries: 0 });
}

export function resumeStream(signal) {
  return apiRequest('/api/v1/stream/resume', { method: 'POST', signal, retries: 0 });
}

export function stopStream(signal) {
  return apiRequest('/api/v1/stream/stop', { method: 'POST', signal, retries: 0 });
}

export function resetStream(signal) {
  return apiRequest('/api/v1/stream/reset', { method: 'POST', signal, retries: 0 });
}

export function setStreamSpeed(speed, signal) {
  return apiRequest('/api/v1/stream/speed', {
    method: 'POST',
    body: { speed },
    signal,
    retries: 0,
  });
}

export function simulateAttack(attackType, signal) {
  return apiRequest(`/api/v1/simulate-attack/${encodeURIComponent(attackType)}`, {
    method: 'POST',
    signal,
    timeoutMs: 12000,
    retries: 0,
  });
}

export function predictPolicy(payload, signal) {
  return apiRequest('/api/v1/predict-policy', {
    method: 'POST',
    body: payload,
    signal,
    timeoutMs: 12000,
    retries: 0,
  });
}

export function classifyAttack(payload, signal) {
  return apiRequest('/api/v1/classify-attack', {
    method: 'POST',
    body: payload,
    signal,
    timeoutMs: 12000,
    retries: 0,
  });
}

export async function auditLogs(file, { exportFormat = 'json', signal } = {}) {
  const format = exportFormat === 'csv' ? 'csv' : 'json';
  const formData = new FormData();
  formData.append('file', file);

  const url = `${API_BASE_URL}/api/v1/audit-logs?export_format=${format}`;
  const { signal: mergedSignal, cleanup } = combineSignals(signal, 30000);

  try {
    const response = await fetch(url, {
      method: 'POST',
      headers: {
        Accept: format === 'csv' ? 'text/csv' : 'application/json',
      },
      body: formData,
      signal: mergedSignal,
    });

    if (!response.ok) {
      const payload = await parseBody(response);
      const message =
        (payload && (payload.detail || payload.message || payload.error)) ||
        `HTTP ${response.status} ${response.statusText}`;
      throw new ApiError(message, {
        status: response.status,
        code: response.status >= 500 ? 'SERVER_ERROR' : 'HTTP_ERROR',
        details: payload,
      });
    }

    if (format === 'csv') {
      return response.text();
    }
    return response.json();
  } catch (error) {
    if (error instanceof ApiError) throw error;
    if (signal?.aborted) throw error;
    const isTimeout = error?.name === 'TimeoutError';
    throw new ApiError(
      isTimeout
        ? 'Audit request timed out after 30000 ms'
        : `Unable to reach backend at ${API_BASE_URL}. Ensure FastAPI is running on localhost.`,
      {
        status: 0,
        code: isTimeout ? 'TIMEOUT' : 'NETWORK_ERROR',
        details: error?.message || null,
      },
    );
  } finally {
    cleanup();
  }
}

export function getDemoScenarios(signal) {
  return apiRequest('/api/v1/demo/scenarios', { signal });
}

export function runDemoScenario(sampleId, signal) {
  return apiRequest(`/api/v1/demo/run/${encodeURIComponent(sampleId)}`, {
    method: 'POST',
    signal,
    timeoutMs: 12000,
    retries: 0,
  });
}

export function revealDemoScenario(sampleId, runId, signal) {
  return apiRequest(`/api/v1/demo/reveal/${encodeURIComponent(sampleId)}`, {
    method: 'POST',
    body: { run_id: runId },
    signal,
    timeoutMs: 8000,
    retries: 0,
  });
}

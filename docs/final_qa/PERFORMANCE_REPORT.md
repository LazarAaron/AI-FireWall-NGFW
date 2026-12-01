# Performance Report (`Phase 3D.6`)

## Frontend Bundle & Code Splitting (`npm run build`)
Route-level lazy loading (`React.lazy` + `Suspense`) was added in `frontend/src/App.jsx`, eliminating the Vite `> 500 kB` chunk warning:
- **Initial JS entry (`index-*.js`):** `287.65 kB` (`91.41 kB` gzip) — down from `805.67 kB`.
- **Lazy chart chunk (`BarChart-*.js`):** `396.20 kB` (`109.05 kB` gzip) — loaded only on `LiveMonitorPage` and `ModelAnalyticsPage`.
- **Page chunks:** `5.29 kB` (`OverviewPage`) to `32.12 kB` (`LiveMonitorPage`).
- **CSS bundle:** `32.52 kB` (`6.72 kB` gzip).

## Runtime & Memory Bounds
- **Live Monitor Buffer:** Bounded to `MAX_LIVE_HISTORY = 200` events with `(event_id, timestamp)` deduplication; `isAnimationActive={false}` disables chart re-animation overhead during high-speed replay.
- **Demo Run Store:** Bounded in backend memory (`MAX_RUN_RECORDS = 256`, `RUN_TTL_SECONDS = 3600`).

## Measured Backend Inference Latency (`tests.test_v2_integration.test_06`)
- **Stage 1 (`POST /api/v1/predict-policy`):** median `24.76 ms`, p95 `25.78 ms`, max `26.30 ms`
- **Stage 2 (`POST /api/v1/classify-attack`):** median `104.70 ms`, p95 `106.07 ms`, max `106.23 ms`
- **Synthetic Injection (`POST /api/v1/simulate-attack/{type}`):** median `26.86 ms`, max `104.50 ms`
- **Live WS Replay (`20x` speed):** `5` `flow_event`s delivered in `0.442 s` (~`11.3` events/s including SHAP).

import { Suspense, lazy } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import { Layout } from './components/Layout';
import { LoadingState } from './components/ui';
import { ErrorBoundary } from './components/ui/ErrorBoundary';
import { LiveMonitorProvider, useLiveMonitor } from './context/LiveMonitorContext';

const OverviewPage = lazy(() =>
  import('./pages/OverviewPage').then((m) => ({ default: m.OverviewPage })),
);
const LiveMonitorPage = lazy(() =>
  import('./pages/LiveMonitorPage').then((m) => ({ default: m.LiveMonitorPage })),
);
const InvestigationLabPage = lazy(() =>
  import('./pages/InvestigationLabPage').then((m) => ({ default: m.InvestigationLabPage })),
);
const ManualTesterPage = lazy(() =>
  import('./pages/ManualTesterPage').then((m) => ({ default: m.ManualTesterPage })),
);
const PolicyAuditorPage = lazy(() =>
  import('./pages/PolicyAuditorPage').then((m) => ({ default: m.PolicyAuditorPage })),
);
const ModelAnalyticsPage = lazy(() =>
  import('./pages/ModelAnalyticsPage').then((m) => ({ default: m.ModelAnalyticsPage })),
);

function AppRoutes() {
  const { systemStatus } = useLiveMonitor();

  return (
    <Suspense fallback={<LoadingState message="Loading Aurora Command workspace..." />}>
      <Routes>
        <Route element={<Layout systemStatus={systemStatus} />}>
          <Route path="/" element={<OverviewPage />} />
          <Route path="/live-monitor" element={<LiveMonitorPage />} />
          <Route path="/investigation" element={<InvestigationLabPage />} />
          <Route path="/manual-tester" element={<ManualTesterPage />} />
          <Route path="/policy-auditor" element={<PolicyAuditorPage systemStatus={systemStatus} />} />
          <Route path="/model-analytics" element={<ModelAnalyticsPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </Suspense>
  );
}

export default function App() {
  return (
    <ErrorBoundary>
      <LiveMonitorProvider>
        <AppRoutes />
      </LiveMonitorProvider>
    </ErrorBoundary>
  );
}

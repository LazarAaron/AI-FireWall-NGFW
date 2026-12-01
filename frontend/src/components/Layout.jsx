import { useEffect, useRef, useState } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import {
  Activity,
  BarChart3,
  FileSearch,
  FlaskConical,
  LayoutDashboard,
  Menu,
  RefreshCw,
  Shield,
  SlidersHorizontal,
  X,
} from 'lucide-react';
import {
  Button,
  ConnectionStatus,
  ModelVersionBadge,
  SimulationIndicator,
} from './ui';

const NAV_ITEMS = [
  { to: '/', label: 'Overview', icon: LayoutDashboard, end: true },
  { to: '/live-monitor', label: 'Live Monitor', icon: Activity },
  { to: '/investigation', label: 'Investigation Lab', icon: FlaskConical },
  { to: '/manual-tester', label: 'Manual Flow Tester', icon: SlidersHorizontal },
  { to: '/policy-auditor', label: 'Policy Log Auditor', icon: FileSearch },
  { to: '/model-analytics', label: 'Model Analytics', icon: BarChart3 },
];

export function Layout({ systemStatus }) {
  const [drawerOpen, setDrawerOpen] = useState(false);
  const location = useLocation();
  const mobileDrawerRef = useRef(null);
  const mobileCloseBtnRef = useRef(null);
  const menuBtnRef = useRef(null);

  const currentNav =
    NAV_ITEMS.find((item) =>
      item.end ? location.pathname === item.to : location.pathname.startsWith(item.to),
    ) || NAV_ITEMS[0];

  useEffect(() => {
    setDrawerOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    if (!drawerOpen) return undefined;
    mobileCloseBtnRef.current?.focus();
    const onKeyDown = (e) => {
      if (e.key === 'Escape') {
        setDrawerOpen(false);
        return;
      }
      if (e.key === 'Tab' && mobileDrawerRef.current) {
        const focusables = mobileDrawerRef.current.querySelectorAll(
          'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])',
        );
        if (focusables.length === 0) return;
        const first = focusables[0];
        const last = focusables[focusables.length - 1];
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => {
      window.removeEventListener('keydown', onKeyDown);
      menuBtnRef.current?.focus();
    };
  }, [drawerOpen]);

  const simState =
    systemStatus.connectionStatus === 'error'
      ? 'offline'
      : systemStatus.streamState?.state || systemStatus.health?.simulator_state?.state || 'stopped';

  const sidebarContent = (
    <div className="flex h-full flex-col bg-[#1C2949] text-white">
      <div className="flex items-center justify-between border-b border-white/10 px-5 py-5">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#2563EB] text-white shadow-sm">
            <Shield className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <p className="text-sm font-bold tracking-tight text-white">Aurora Command</p>
            <p className="text-xs text-[#C9E5F6]">AI-Driven NGFW</p>
          </div>
        </div>
        <button
          ref={mobileCloseBtnRef}
          type="button"
          onClick={() => setDrawerOpen(false)}
          aria-label="Close navigation menu"
          className="rounded-lg p-1.5 text-[#C9E5F6] hover:bg-white/10 hover:text-white lg:hidden"
        >
          <X className="h-5 w-5" aria-hidden="true" />
        </button>
      </div>

      <nav aria-label="Primary navigation" className="flex-1 space-y-1 px-3 py-4">
        {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            className={({ isActive }) =>
              `flex items-center gap-3 rounded-lg px-3.5 py-2.5 text-sm font-medium transition-colors ${
                isActive
                  ? 'bg-[#2E4375] text-white shadow-xs ring-1 ring-[#C9E5F6]/30'
                  : 'text-[#DCE6FA] hover:bg-[#25365F] hover:text-white'
              }`
            }
          >
            <Icon className="h-4 w-4 shrink-0 text-[#C9E5F6]" aria-hidden="true" />
            <span>{label}</span>
          </NavLink>
        ))}
      </nav>

      <div className="border-t border-white/10 p-4">
        <div className="rounded-lg bg-[#25365F]/80 p-3 text-xs leading-relaxed text-[#DCE6FA]">
          <p className="font-semibold text-white">Localhost Simulation Mode</p>
          <p className="mt-1 text-[#C9E5F6]/90">
            Advisory firewall rules only. No live packet blocking or external LLM calls.
          </p>
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-[#F3F6FF] text-[#18243B]">
      <a href="#main-content" className="skip-link">
        Skip to main content
      </a>

      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 lg:block">
        {sidebarContent}
      </aside>

      {drawerOpen && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label="Navigation menu">
          <div
            className="fixed inset-0 bg-[#18243B]/50 backdrop-blur-[1px]"
            onClick={() => setDrawerOpen(false)}
          />
          <aside ref={mobileDrawerRef} className="relative z-50 h-full w-72 max-w-[85vw] shadow-xl">
            {sidebarContent}
          </aside>
        </div>
      )}

      <div className="flex min-h-screen flex-col lg:pl-64">
        <header className="sticky top-0 z-20 border-b border-[#DBE3F4] bg-white/95 px-4 py-3 backdrop-blur-sm sm:px-6">
          <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <button
                ref={menuBtnRef}
                type="button"
                onClick={() => setDrawerOpen(true)}
                aria-label="Open navigation menu"
                aria-expanded={drawerOpen}
                className="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-[#DBE3F4] bg-white text-[#18243B] hover:bg-[#E8EDFF] lg:hidden"
              >
                <Menu className="h-5 w-5" aria-hidden="true" />
              </button>
              <nav aria-label="Breadcrumb" className="flex items-center gap-2 text-sm">
                <span className="hidden font-medium text-[#4C5D7A] sm:inline">Aurora Command</span>
                <span aria-hidden="true" className="hidden text-[#94A3B8] sm:inline">
                  /
                </span>
                <span className="font-semibold text-[#18243B]">{currentNav.label}</span>
              </nav>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <ConnectionStatus
                status={systemStatus.connectionStatus}
                engineLoaded={systemStatus.health?.engine_loaded}
              />
              <ModelVersionBadge version={systemStatus.health?.model_version} />
              <SimulationIndicator state={simState} />
              <Button
                variant="secondary"
                size="sm"
                onClick={systemStatus.refresh}
                disabled={systemStatus.loading}
                aria-label="Refresh backend status"
              >
                <RefreshCw
                  className={`h-3.5 w-3.5 ${systemStatus.loading ? 'animate-spin' : ''}`}
                  aria-hidden="true"
                />
                <span className="hidden sm:inline">Refresh</span>
              </Button>
            </div>
          </div>
        </header>

        <main id="main-content" tabIndex={-1} className="flex-1 px-4 py-6 sm:px-6">
          <div className="mx-auto max-w-7xl space-y-6">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}

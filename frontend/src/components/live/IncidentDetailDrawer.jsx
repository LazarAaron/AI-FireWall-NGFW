import { useEffect, useRef } from 'react';
import {
  AlertTriangle,
  Info,
  ShieldAlert,
  Sparkles,
  Terminal,
  X,
} from 'lucide-react';
import {
  getPredictedLabel,
  isDestructiveRecommendation,
} from '../../utils/liveMonitorUtils';
import { StatusBadge } from '../ui';

function tierTone(tier) {
  if (tier === 'Critical') return 'danger';
  if (tier === 'Medium') return 'warning';
  return 'success';
}

export function IncidentDetailDrawer({ item, onClose }) {
  const drawerRef = useRef(null);
  const closeBtnRef = useRef(null);
  const previousFocusRef = useRef(null);

  useEffect(() => {
    if (!item) return undefined;
    previousFocusRef.current = document.activeElement;
    closeBtnRef.current?.focus();

    const onKeyDown = (e) => {
      if (e.key === 'Escape') {
        onClose();
        return;
      }
      if (e.key === 'Tab' && drawerRef.current) {
        const focusables = drawerRef.current.querySelectorAll(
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
      if (previousFocusRef.current && typeof previousFocusRef.current.focus === 'function') {
        previousFocusRef.current.focus();
      }
    };
  }, [item, onClose]);

  if (!item) return null;

  const { event, prediction, mitigation } = item;
  const stage = event?.stage;
  const predLabel = getPredictedLabel(item);
  const recommendedAction = mitigation?.recommended_action;
  const destructive = isDestructiveRecommendation(recommendedAction);
  const shapTop3 = prediction?.shap_top3 || [];
  const features = event?.features || {};

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end"
      role="dialog"
      aria-modal="true"
      aria-labelledby="incident-drawer-title"
    >
      <div
        className="fixed inset-0 bg-[#18243B]/45 backdrop-blur-[1px]"
        onClick={onClose}
      />

      <aside
        ref={drawerRef}
        className="relative z-10 flex h-full w-full max-w-xl flex-col overflow-y-auto border-l border-[#DBE3F4] bg-white shadow-2xl"
      >
        <div className="sticky top-0 z-10 flex items-start justify-between gap-3 border-b border-[#DBE3F4] bg-[#F3F6FF] px-5 py-4">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <StatusBadge tone="dark">Stage {stage}</StatusBadge>
              <StatusBadge tone="info">
                {String(prediction?.model_version || 'v2').toUpperCase()}
              </StatusBadge>
              {event?.is_synthetic ? (
                <StatusBadge tone="warning">Synthetic Demonstration</StatusBadge>
              ) : (
                <StatusBadge tone="neutral">{event?.source || 'Replay'}</StatusBadge>
              )}
            </div>
            <h2
              id="incident-drawer-title"
              className="mt-2 text-lg font-bold text-[#18243B]"
            >
              Flow Event {event?.event_id}
            </h2>
            <p className="mt-0.5 font-mono-tabular text-xs text-[#4C5D7A]">
              {event?.timestamp}
            </p>
          </div>

          <button
            ref={closeBtnRef}
            type="button"
            onClick={onClose}
            aria-label="Close incident details"
            className="rounded-lg border border-[#DBE3F4] bg-white p-2 text-[#4C5D7A] hover:bg-[#E8EDFF] hover:text-[#18243B] cursor-pointer"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        <div className="space-y-5 p-5">
          {event?.is_synthetic && (
            <div
              role="note"
              className="flex items-start gap-2.5 rounded-lg border border-[#FDE68A] bg-[#FEF3C7]/70 p-3 text-xs text-[#78350F]"
            >
              <Info className="mt-0.5 h-4 w-4 shrink-0 text-[#B45309]" aria-hidden="true" />
              <span>
                {event.disclaimer ||
                  'Synthetic demonstration flow only; not a real network incident.'}{' '}
                Injected profile: <code className="font-mono-tabular">{event.attack_type}</code>.
              </span>
            </div>
          )}

          {/* Prediction Summary */}
          <section aria-label="Model prediction details" className="rounded-xl border border-[#DBE3F4] bg-[#F8FAFF] p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-semibold text-[#18243B]">Model Prediction</h3>
              <StatusBadge tone={tierTone(prediction?.tier)}>
                {prediction?.tier || 'Low'} · {prediction?.threat_score ?? 0}/100
              </StatusBadge>
            </div>

            <div className="mt-3 grid gap-3 sm:grid-cols-2">
              <div className="rounded-lg border border-[#DBE3F4] bg-white p-3">
                <p className="text-xs text-[#4C5D7A]">
                  {stage === 1 ? 'Predicted Action' : 'Predicted Classification'}
                </p>
                <p className="mt-1 font-mono-tabular text-base font-bold text-[#18243B]">
                  {predLabel}
                </p>
                {prediction?.feature_profile && (
                  <p className="mt-0.5 font-mono-tabular text-[11px] text-[#4C5D7A]">
                    Profile: {prediction.feature_profile}
                  </p>
                )}
              </div>

              {stage === 1 ? (
                <div className="rounded-lg border border-[#DBE3F4] bg-white p-3">
                  <p className="text-xs text-[#4C5D7A]">Isolation Forest Guard</p>
                  <p className="mt-1 text-sm font-bold text-[#18243B]">
                    {prediction?.is_zero_day_anomaly ? 'Outlier Flagged' : 'Within Baseline'}
                  </p>
                  <p className="mt-0.5 font-mono-tabular text-[11px] text-[#4C5D7A]">
                    Score: {prediction?.anomaly_score ?? '—'}
                  </p>
                </div>
              ) : (
                <div className="rounded-lg border border-[#DBE3F4] bg-white p-3">
                  <p className="text-xs text-[#4C5D7A]">Calibrated P(Attack)</p>
                  <p className="mt-1 font-mono-tabular text-base font-bold text-[#18243B]">
                    {typeof prediction?.calibrated_attack_probability === 'number'
                      ? `${(prediction.calibrated_attack_probability * 100).toFixed(2)}%`
                      : '—'}
                  </p>
                  <p className="mt-0.5 text-[11px] text-[#4C5D7A]">
                    Family score:{' '}
                    <span className="font-mono-tabular font-semibold text-[#18243B]">
                      {typeof prediction?.confidence === 'number'
                        ? `${(prediction.confidence * 100).toFixed(2)}%`
                        : '—'}
                    </span>{' '}
                    (uncalibrated)
                  </p>
                </div>
              )}
            </div>

            <p className="mt-3 text-xs leading-relaxed text-[#4C5D7A]">
              {stage === 1
                ? 'Note: Stage 1 evaluates post-firewall log features for audit/review and does not represent proven pre-decision packet enforcement.'
                : `Decision threshold τ = ${prediction?.decision_threshold ?? 0.7}. Family score is a conditional share and not independently calibrated.`}
            </p>
          </section>

          {/* SHAP Drivers */}
          <section aria-label="SHAP feature drivers" className="rounded-xl border border-[#DBE3F4] bg-white p-4">
            <h3 className="flex items-center gap-1.5 text-sm font-semibold text-[#18243B]">
              <Sparkles className="h-4 w-4 text-[#2563EB]" aria-hidden="true" />
              Top SHAP Feature Drivers
            </h3>
            {shapTop3.length === 0 ? (
              <p className="mt-2 text-xs text-[#4C5D7A]">
                No SHAP drivers were supplied for this event.
              </p>
            ) : (
              <ul className="mt-3 space-y-2">
                {shapTop3.map((driver, idx) => {
                  const impact = Number(driver.impact || 0);
                  return (
                    <li
                      key={`${driver.feature}-${idx}`}
                      className="flex items-center justify-between rounded-lg border border-[#EEF2FB] bg-[#F8FAFF] px-3 py-2 text-xs"
                    >
                      <span className="font-mono-tabular font-medium text-[#18243B]">
                        {driver.feature}
                      </span>
                      <StatusBadge tone={impact >= 0 ? 'info' : 'warning'}>
                        {impact >= 0 ? `+${impact.toFixed(4)}` : impact.toFixed(4)}
                      </StatusBadge>
                    </li>
                  );
                })}
              </ul>
            )}
          </section>

          {/* Advisory Mitigation */}
          <section aria-label="Advisory mitigation recommendation" className="rounded-xl border border-[#DBE3F4] bg-white p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="flex items-center gap-1.5 text-sm font-semibold text-[#18243B]">
                <ShieldAlert className="h-4 w-4 text-[#B45309]" aria-hidden="true" />
                Advisory Mitigation
              </h3>
              <StatusBadge tone={destructive ? 'warning' : 'neutral'}>
                Suggested: {recommendedAction || 'review'}
              </StatusBadge>
            </div>

            {destructive && (
              <div
                role="alert"
                className="mt-3 flex items-start gap-2.5 rounded-lg border border-[#FECACA] bg-[#FEF2F2] p-3 text-xs text-[#991B1B]"
              >
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#DC2626]" aria-hidden="true" />
                <span>
                  <strong>Human review required before enforcement.</strong> Destructive
                  recommendations (deny, drop, reset-both, quarantine) are advisory only and have
                  NOT been executed or approved.
                </span>
              </div>
            )}

            {mitigation?.reason && (
              <p className="mt-3 text-xs leading-relaxed text-[#4C5D7A]">{mitigation.reason}</p>
            )}

            {mitigation?.iptables_rule && (
              <div className="mt-3">
                <p className="mb-1 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#4C5D7A]">
                  <Terminal className="h-3.5 w-3.5 text-[#2563EB]" aria-hidden="true" />
                  NON-EXECUTABLE SUGGESTION
                </p>
                <pre className="overflow-x-auto rounded-lg bg-[#1C2949] p-3 font-mono-tabular text-xs text-[#E8EDFF]">
                  <code>{mitigation.iptables_rule}</code>
                </pre>
              </div>
            )}
          </section>

          {/* Flow Metadata */}
          <section aria-label="Original flow features" className="rounded-xl border border-[#DBE3F4] bg-white p-4">
            <h3 className="text-sm font-semibold text-[#18243B]">
              Observed Flow Features ({Object.keys(features).length})
            </h3>
            <div className="mt-3 grid max-h-56 grid-cols-2 gap-2 overflow-y-auto pr-1 sm:grid-cols-3">
              {Object.entries(features).map(([k, v]) => (
                <div key={k} className="rounded-md border border-[#EEF2FB] bg-[#F8FAFF] px-2.5 py-1.5">
                  <p className="truncate font-mono-tabular text-[11px] text-[#4C5D7A]">{k}</p>
                  <p className="truncate font-mono-tabular text-xs font-semibold text-[#18243B]">
                    {String(v)}
                  </p>
                </div>
              ))}
            </div>
          </section>
        </div>
      </aside>
    </div>
  );
}

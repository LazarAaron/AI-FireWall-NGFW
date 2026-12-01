import { AlertTriangle, ShieldAlert, Terminal } from 'lucide-react';
import { isDestructiveRecommendation } from '../../utils/liveMonitorUtils';
import { StatusBadge } from '../ui';

export function MitigationRecommendation({
  recommendedAction,
  reason,
  iptablesRule,
  disclaimer = 'Advisory recommendation only. Never automatically executed against host or network firewalls.',
}) {
  const destructive = isDestructiveRecommendation(recommendedAction);

  return (
    <div className="space-y-3.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-xs font-semibold text-[#18243B]">Suggested Policy Posture</span>
        <StatusBadge tone={destructive ? 'warning' : 'neutral'}>
          Suggested: {recommendedAction || 'review'}
        </StatusBadge>
      </div>

      {destructive && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-lg border border-[#FECACA] bg-[#FEF2F2] p-3 text-xs text-[#991B1B]"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#DC2626]" aria-hidden="true" />
          <span>
            <strong>Human review required before enforcement.</strong> Destructive recommendations
            (deny, drop, reset-both, quarantine) are advisory only and have NOT been executed.
          </span>
        </div>
      )}

      {reason && (
        <div className="rounded-lg border border-[#DBE3F4] bg-[#F8FAFF] p-3.5 text-xs leading-relaxed text-[#18243B]">
          <p className="font-semibold">Recommendation Rationale</p>
          <p className="mt-1 text-[#4C5D7A]">{reason}</p>
        </div>
      )}

      {iptablesRule && (
        <div>
          <p className="mb-1.5 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#4C5D7A]">
            <Terminal className="h-3.5 w-3.5 text-[#2563EB]" aria-hidden="true" />
            NON-EXECUTABLE SUGGESTION
          </p>
          <pre className="overflow-x-auto rounded-lg bg-[#1C2949] p-3 font-mono-tabular text-xs text-[#E8EDFF]">
            <code>{iptablesRule}</code>
          </pre>
        </div>
      )}

      <div
        role="note"
        className="flex items-start gap-2 rounded-lg border border-[#FDE68A] bg-[#FEF3C7]/70 p-3 text-xs text-[#78350F]"
      >
        <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-[#B45309]" aria-hidden="true" />
        <span>{disclaimer}</span>
      </div>
    </div>
  );
}

import { Info } from 'lucide-react';

export function UncertaintyNotice({ stage, decisionThreshold = 0.7 }) {
  return (
    <div
      role="note"
      className="flex items-start gap-2.5 rounded-lg border border-[#BAE6FD] bg-[#E0F2FE]/60 p-3 text-xs text-[#075985]"
    >
      <Info className="mt-0.5 h-4 w-4 shrink-0 text-[#0284C7]" aria-hidden="true" />
      <p className="leading-relaxed">
        {stage === 1
          ? 'Full-feature Stage 1 audits historical firewall log records and is not proven to make pre-connection packet decisions. An Isolation Forest anomaly flag recommends administrator review and is not proof of a zero-day exploit.'
          : `Stage 2 separates isotonic-calibrated P(Attack) against frozen threshold τ=${decisionThreshold} from the uncalibrated conditional attack-family score. Calibrated binary attack probability is not attack-family confidence.`}
      </p>
    </div>
  );
}

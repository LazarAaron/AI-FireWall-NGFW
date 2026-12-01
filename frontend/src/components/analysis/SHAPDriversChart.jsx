import { Sparkles } from 'lucide-react';
import { EmptyState, StatusBadge } from '../ui';

export function SHAPDriversChart({ drivers = [] }) {
  if (!drivers || drivers.length === 0) {
    return (
      <EmptyState
        icon={Sparkles}
        title="No SHAP attributions returned"
        description="Local SHAP values were unavailable for this prediction."
      />
    );
  }

  const maxAbs = Math.max(...drivers.map((d) => Math.abs(d.impact || 0)), 1e-6);

  return (
    <ul className="space-y-3" aria-label="Top SHAP feature attributions">
      {drivers.map((driver, idx) => {
        const impact = Number(driver.impact || 0);
        const isPositive = impact >= 0;
        const widthPct = Math.max(6, Math.round((Math.abs(impact) / maxAbs) * 100));

        return (
          <li
            key={`${driver.feature}-${idx}`}
            className="rounded-lg border border-[#DBE3F4] bg-[#F8FAFF] p-3.5"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="min-w-0">
                <p className="font-mono-tabular text-xs font-semibold text-[#18243B]">
                  {driver.feature}
                </p>
                {driver.value !== null && driver.value !== undefined && (
                  <p className="mt-0.5 text-xs text-[#4C5D7A]">
                    Input value:{' '}
                    <span className="font-mono-tabular font-medium text-[#18243B]">
                      {String(driver.value)}
                    </span>
                  </p>
                )}
              </div>
              <div className="flex items-center gap-2">
                <StatusBadge tone={isPositive ? 'info' : 'warning'}>
                  {isPositive ? 'Supports label (+)' : 'Opposes label (-)'}
                </StatusBadge>
                <span className="font-mono-tabular text-xs font-bold text-[#18243B]">
                  {impact >= 0 ? `+${impact.toFixed(4)}` : impact.toFixed(4)}
                </span>
              </div>
            </div>

            <div
              className="mt-2.5 h-2.5 w-full overflow-hidden rounded-full bg-[#E2E8F0]"
              role="img"
              aria-label={`${driver.feature} SHAP impact ${impact >= 0 ? 'positive' : 'negative'} ${Math.abs(impact).toFixed(4)}`}
            >
              <div
                className={`h-full rounded-full transition-all ${
                  isPositive ? 'bg-[#2563EB]' : 'bg-[#D97706]'
                }`}
                style={{ width: `${widthPct}%` }}
              />
            </div>
          </li>
        );
      })}
    </ul>
  );
}

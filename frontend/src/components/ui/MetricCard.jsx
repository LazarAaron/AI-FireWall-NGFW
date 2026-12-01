import { StatusBadge } from './StatusBadge';

export function MetricCard({
  label,
  value,
  sublabel,
  badgeText,
  badgeTone = 'neutral',
  icon: Icon,
  accent = 'blue',
  className = '',
}) {
  const accentStyles = {
    blue: 'bg-[#E8EDFF] text-[#2563EB]',
    teal: 'bg-[#CCFBF1] text-[#0D9488]',
    coral: 'bg-[#FEE2E2] text-[#B91C1C]',
    indigo: 'bg-[#1C2949] text-[#C9E5F6]',
    amber: 'bg-[#FEF3C7] text-[#B45309]',
  };

  return (
    <article
      className={`rounded-xl border border-[#DBE3F4] bg-white p-5 shadow-xs transition-shadow hover:shadow-sm ${className}`}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-xs font-semibold uppercase tracking-wider text-[#4C5D7A]">{label}</p>
          <p className="mt-2 font-mono-tabular text-2xl font-bold tracking-tight text-[#18243B]">
            {value}
          </p>
        </div>
        {Icon && (
          <div
            aria-hidden="true"
            className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-lg ${accentStyles[accent] || accentStyles.blue}`}
          >
            <Icon className="h-5 w-5" />
          </div>
        )}
      </div>
      {(sublabel || badgeText) && (
        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-[#EEF2FB] pt-3">
          {sublabel && <p className="text-xs text-[#4C5D7A]">{sublabel}</p>}
          {badgeText && <StatusBadge tone={badgeTone}>{badgeText}</StatusBadge>}
        </div>
      )}
    </article>
  );
}

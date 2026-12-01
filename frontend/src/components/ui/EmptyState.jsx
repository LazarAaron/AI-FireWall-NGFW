import { Inbox } from 'lucide-react';

export function EmptyState({
  title,
  description,
  icon: Icon = Inbox,
  action,
  badge,
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-[#B9C8EA] bg-[#F8FAFF] px-6 py-10 text-center">
      <div
        aria-hidden="true"
        className="flex h-12 w-12 items-center justify-center rounded-full bg-[#E8EDFF] text-[#2563EB]"
      >
        <Icon className="h-6 w-6" />
      </div>
      {badge && <div className="mt-3">{badge}</div>}
      <h3 className="mt-3 text-base font-semibold text-[#18243B]">{title}</h3>
      {description && (
        <p className="mt-1.5 max-w-xl text-sm leading-relaxed text-[#4C5D7A]">{description}</p>
      )}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

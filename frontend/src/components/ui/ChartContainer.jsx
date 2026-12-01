import { SectionCard } from './SectionCard';

export function ChartContainer({
  title,
  subtitle,
  action,
  heightClass = 'h-72',
  ariaLabel,
  children,
  footer,
}) {
  return (
    <SectionCard title={title} subtitle={subtitle} action={action}>
      <div
        role="region"
        aria-label={ariaLabel || title}
        className={`w-full ${heightClass}`}
      >
        {children}
      </div>
      {footer && (
        <div className="mt-3 border-t border-[#EEF2FB] pt-3 text-xs text-[#4C5D7A]">
          {footer}
        </div>
      )}
    </SectionCard>
  );
}

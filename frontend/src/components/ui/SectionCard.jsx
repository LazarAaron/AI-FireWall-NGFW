export function SectionCard({
  title,
  subtitle,
  action,
  children,
  className = '',
  bodyClassName = '',
}) {
  return (
    <section
      className={`min-w-0 rounded-xl border border-[#DBE3F4] bg-white shadow-xs ${className}`}
    >
      {(title || subtitle || action) && (
        <div className="flex flex-col gap-2 border-b border-[#EEF2FB] px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            {title && <h2 className="text-base font-semibold text-[#18243B]">{title}</h2>}
            {subtitle && <p className="mt-0.5 text-xs text-[#4C5D7A]">{subtitle}</p>}
          </div>
          {action && <div className="shrink-0">{action}</div>}
        </div>
      )}
      <div className={`p-5 ${bodyClassName}`}>{children}</div>
    </section>
  );
}

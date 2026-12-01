const TONE_CLASSES = {
  neutral: 'bg-[#E8EDFF] text-[#1C2949] border-[#CBD5F0]',
  info: 'bg-[#E0F2FE] text-[#075985] border-[#BAE6FD]',
  success: 'bg-[#CCFBF1] text-[#115E59] border-[#99F6E4]',
  warning: 'bg-[#FEF3C7] text-[#92400E] border-[#FDE68A]',
  danger: 'bg-[#FEE2E2] text-[#991B1B] border-[#FECACA]',
  dark: 'bg-[#1C2949] text-white border-[#1C2949]',
};

export function StatusBadge({ children, tone = 'neutral', dot = false, className = '' }) {
  const dotColors = {
    neutral: 'bg-[#4C5D7A]',
    info: 'bg-[#0284C7]',
    success: 'bg-[#0D9488]',
    warning: 'bg-[#D97706]',
    danger: 'bg-[#DC2626]',
    dark: 'bg-[#C9E5F6]',
  };

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-semibold leading-tight ${TONE_CLASSES[tone] || TONE_CLASSES.neutral} ${className}`}
    >
      {dot && (
        <span
          aria-hidden="true"
          className={`h-1.5 w-1.5 rounded-full ${dotColors[tone] || dotColors.neutral}`}
        />
      )}
      {children}
    </span>
  );
}

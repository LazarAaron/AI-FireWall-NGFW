export function Button({
  children,
  variant = 'primary',
  size = 'md',
  type = 'button',
  disabled = false,
  className = '',
  ...props
}) {
  const base =
    'inline-flex items-center justify-center gap-2 rounded-lg font-medium transition-colors cursor-pointer disabled:cursor-not-allowed disabled:opacity-55';

  const variants = {
    primary: 'bg-[#2563EB] text-white hover:bg-[#1D4ED8] shadow-xs',
    secondary:
      'bg-white text-[#18243B] border border-[#CBD5E1] hover:bg-[#F3F6FF] hover:border-[#94A3B8]',
    subtle: 'bg-[#E8EDFF] text-[#1C2949] hover:bg-[#DCE4FF]',
    danger: 'bg-[#DC2626] text-white hover:bg-[#B91C1C]',
    ghost: 'bg-transparent text-[#4C5D7A] hover:bg-[#E8EDFF] hover:text-[#18243B]',
  };

  const sizes = {
    sm: 'px-3 py-1.5 text-xs min-h-[32px]',
    md: 'px-4 py-2 text-sm min-h-[38px]',
    lg: 'px-5 py-2.5 text-sm min-h-[42px]',
  };

  return (
    <button
      type={type}
      disabled={disabled}
      className={`${base} ${variants[variant] || variants.primary} ${sizes[size] || sizes.md} ${className}`}
      {...props}
    >
      {children}
    </button>
  );
}

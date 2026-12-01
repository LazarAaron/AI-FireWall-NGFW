import { Loader2 } from 'lucide-react';

export function LoadingState({ message = 'Loading telemetry from localhost backend...' }) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="flex flex-col items-center justify-center gap-3 rounded-xl border border-[#DBE3F4] bg-white p-10 text-center shadow-xs"
    >
      <Loader2 className="h-7 w-7 animate-spin text-[#2563EB]" aria-hidden="true" />
      <p className="text-sm font-medium text-[#18243B]">{message}</p>
    </div>
  );
}

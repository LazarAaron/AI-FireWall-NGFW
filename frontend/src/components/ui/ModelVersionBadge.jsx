import { Cpu } from 'lucide-react';
import { StatusBadge } from './StatusBadge';

export function ModelVersionBadge({ version }) {
  const display = version ? `${version.toUpperCase()} Inference` : 'Model Unknown';
  return (
    <StatusBadge tone={version ? 'info' : 'neutral'}>
      <Cpu className="h-3 w-3" aria-hidden="true" />
      <span>{display}</span>
    </StatusBadge>
  );
}

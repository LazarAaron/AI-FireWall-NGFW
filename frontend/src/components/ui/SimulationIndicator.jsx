import { Radio } from 'lucide-react';
import { StatusBadge } from './StatusBadge';

export function SimulationIndicator({ state = 'stopped' }) {
  const toneMap = {
    running: 'success',
    paused: 'warning',
    completed: 'info',
    stopped: 'neutral',
    offline: 'danger',
  };

  const labelMap = {
    running: 'Sim Running',
    paused: 'Sim Paused',
    completed: 'Sim Completed',
    stopped: 'Sim Stopped',
    offline: 'Sim Unavailable',
  };

  return (
    <StatusBadge tone={toneMap[state] || 'neutral'}>
      <Radio className="h-3 w-3" aria-hidden="true" />
      <span>{labelMap[state] || `Sim: ${state}`}</span>
    </StatusBadge>
  );
}

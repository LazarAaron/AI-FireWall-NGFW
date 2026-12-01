import { StatusBadge } from './StatusBadge';

export function ConnectionStatus({ status, engineLoaded }) {
  if (status === 'loading') {
    return (
      <StatusBadge tone="neutral" dot>
        Checking API
      </StatusBadge>
    );
  }
  if (status === 'error') {
    return (
      <StatusBadge tone="danger" dot>
        Backend Offline
      </StatusBadge>
    );
  }
  if (status === 'degraded' || engineLoaded === false) {
    return (
      <StatusBadge tone="warning" dot>
        API Degraded
      </StatusBadge>
    );
  }
  return (
    <StatusBadge tone="success" dot>
      API Connected
    </StatusBadge>
  );
}

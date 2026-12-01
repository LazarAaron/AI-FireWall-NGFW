import { useState } from 'react';
import { FlaskConical, Info, Zap } from 'lucide-react';
import { simulateAttack } from '../../services/api';
import { Button, ErrorState, SectionCard, StatusBadge } from '../ui';

const ATTACK_SCENARIOS = [
  {
    type: 'dos',
    label: 'Inject Synthetic DoS',
    stageHint: 'Stage 1 profile',
  },
  {
    type: 'port_scan',
    label: 'Inject Synthetic Port Scan',
    stageHint: 'Stage 1 profile',
  },
  {
    type: 'exfiltration',
    label: 'Inject Synthetic Exfiltration',
    stageHint: 'Stage 1 profile',
  },
  {
    type: 'backdoor',
    label: 'Inject Synthetic Backdoor',
    stageHint: 'Stage 2 profile',
  },
];

export function SimulationLabPanel({ onInjected }) {
  const [loadingType, setLoadingType] = useState(null);
  const [lastResult, setLastResult] = useState(null);
  const [error, setError] = useState(null);

  const handleInject = async (attackType) => {
    if (loadingType) return;
    setLoadingType(attackType);
    setError(null);
    try {
      const res = await simulateAttack(attackType);
      setLastResult(res);
      onInjected?.(res);
    } catch (err) {
      setError(err);
    } finally {
      setLoadingType(null);
    }
  };

  const pred = lastResult?.prediction;
  const actualModelOutput = pred
    ? lastResult.stage === 1
      ? pred.is_zero_day_anomaly
        ? `${pred.predicted_action} (Anomaly Flagged)`
        : pred.predicted_action
      : pred.is_attack
        ? pred.attack_family
        : 'Normal'
    : null;

  return (
    <SectionCard
      title="Simulation Lab — Synthetic Attack Injection"
      subtitle="Inject deterministic synthetic demonstration flows via POST /api/v1/simulate-attack/{attack_type}"
      action={<StatusBadge tone="warning">Synthetic Demo Only</StatusBadge>}
    >
      <div className="space-y-4">
        <div
          role="note"
          className="flex items-start gap-2.5 rounded-lg border border-[#BAE6FD] bg-[#E0F2FE]/60 p-3 text-xs text-[#075985]"
        >
          <Info className="mt-0.5 h-4 w-4 shrink-0 text-[#0284C7]" aria-hidden="true" />
          <span>
            All scenarios below generate synthetic demonstration flows and display the{' '}
            <strong>actual unforced ML prediction</strong>. If the model classifies a synthetic
            scenario as <code className="font-mono-tabular">Normal</code> or{' '}
            <code className="font-mono-tabular">allow</code>, that honest output is shown verbatim.
          </span>
        </div>

        <div className="grid gap-2.5 sm:grid-cols-2 xl:grid-cols-4">
          {ATTACK_SCENARIOS.map((item) => (
            <Button
              key={item.type}
              variant="secondary"
              size="md"
              onClick={() => handleInject(item.type)}
              disabled={Boolean(loadingType)}
              className="justify-between"
            >
              <span className="flex items-center gap-2">
                <Zap className="h-3.5 w-3.5 text-[#D97706]" aria-hidden="true" />
                <span>{loadingType === item.type ? 'Injecting...' : item.label}</span>
              </span>
              <span className="text-[11px] text-[#4C5D7A]">{item.stageHint}</span>
            </Button>
          ))}
        </div>

        {error && (
          <ErrorState
            title="Synthetic injection failed"
            message={error.message}
          />
        )}

        {lastResult && pred && (
          <div className="rounded-xl border border-[#DBE3F4] bg-[#F8FAFF] p-3.5 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <FlaskConical className="h-4 w-4 text-[#2563EB]" aria-hidden="true" />
                <span className="font-semibold text-[#18243B]">
                  Last Injected:{' '}
                  <code className="font-mono-tabular">{lastResult.attack_type}</code> (Stage{' '}
                  {lastResult.stage})
                </span>
              </div>
              <StatusBadge tone="info">Synthetic Demonstration</StatusBadge>
            </div>
            <div className="mt-2 flex flex-wrap items-center gap-4 text-[#4C5D7A]">
              <span>
                Actual Model Prediction:{' '}
                <strong className="font-mono-tabular text-[#18243B]">{actualModelOutput}</strong>
              </span>
              <span>
                Threat Score:{' '}
                <strong className="font-mono-tabular text-[#18243B]">
                  {pred.threat_score}/100 ({pred.tier})
                </strong>
              </span>
            </div>
          </div>
        )}
      </div>
    </SectionCard>
  );
}

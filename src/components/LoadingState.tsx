import { LoaderCircle } from 'lucide-react';

export function LoadingState({ label = 'Loading…' }: { label?: string }) {
  return (
    <div className="loading-state">
      <LoaderCircle className="spin" size={20} />
      <span>{label}</span>
    </div>
  );
}

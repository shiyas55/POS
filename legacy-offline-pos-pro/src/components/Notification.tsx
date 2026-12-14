export function Notification({
  text,
  error = false,
  onClose,
}: {
  text: string;
  error?: boolean;
  onClose: () => void;
}) {
  if (!text) return null;
  return (
    <div role="status" className={`toast ${error ? 'error' : ''}`}>
      <span>{error ? '!' : '✓'}</span>
      {text}
      <button onClick={onClose} aria-label="Dismiss notification">
        ×
      </button>
    </div>
  );
}

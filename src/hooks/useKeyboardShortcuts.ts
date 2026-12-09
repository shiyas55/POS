import { useEffect } from 'react';

export function useKeyboardShortcuts(
  enabled: boolean,
  handlers: Record<string, (event: KeyboardEvent) => void>
) {
  useEffect(() => {
    if (!enabled) return;
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const inInput = target ? ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName) : false;
      const fn = handlers[e.key];
      if (!fn) return;
      if (e.key === 'Delete' && inInput) return;
      fn(e);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [enabled, handlers]);
}

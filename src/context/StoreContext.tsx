import { createContext, useContext, useState, useCallback, useEffect, type ReactNode } from 'react';
import { api, setToken, type Row } from '../services/api';
import { Notification } from '../components/Notification';

export type Store = {
  data: Row | null;
  status: Row | null;
  error: string;
  busy: boolean;
  menuOpen: boolean;
  setMenuOpen: (open: boolean) => void;
  refresh: () => Promise<void>;
  loadStatus: () => Promise<void>;
  login: (username: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  act: (command: string, args?: Row, message?: string) => Promise<any>;
  notify: (text: string, error?: boolean) => void;
};

const Context = createContext<Store>(null!);

export function Provider({ children }: { children: ReactNode }) {
  const [data, setData] = useState<Row | null>(null);
  const [status, setStatus] = useState<Row | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [toast, setToast] = useState({ text: '', error: false });

  const notify = useCallback((text: string, error = false) => setToast({ text, error }), []);

  useEffect(() => {
    if (toast.text) {
      const t = setTimeout(() => setToast({ text: '', error: false }), 6000);
      return () => clearTimeout(t);
    }
  }, [toast]);

  const refresh = useCallback(async () => {
    setData(await api('snapshot'));
  }, []);

  const loadStatus = useCallback(async () => {
    try {
      setStatus(await api('status'));
      setError('');
    } catch (e) {
      setError(String(e));
    }
  }, []);

  useEffect(() => {
    loadStatus();
    if (sessionStorage.getItem('pos-session')) {
      refresh().catch(() => setToken(''));
    }
  }, [loadStatus, refresh]);

  const login = async (username: string, password: string) => {
    const r = await api('login', { username, password });
    setToken(r.token);
    await refresh();
  };

  const logout = async () => {
    setMenuOpen(false);
    await api('logout').catch(() => {});
    setToken('');
    setData(null);
    await loadStatus();
  };

  const act = async (command: string, args: Row = {}, message = 'Changes saved') => {
    setBusy(true);
    try {
      const result = await api(command, args);
      if (command !== 'restore') {
        await refresh().catch(() =>
          notify('Saved successfully. Refresh the screen to update the displayed data.', true)
        );
      }
      if (message) notify(message);
      return result;
    } catch (e) {
      notify(e instanceof Error ? e.message : String(e), true);
      throw e;
    } finally {
      setBusy(false);
    }
  };

  return (
    <Context.Provider
      value={{
        data,
        status,
        error,
        busy,
        menuOpen,
        setMenuOpen,
        refresh,
        loadStatus,
        login,
        logout,
        act,
        notify,
      }}
    >
      {children}
      <Notification
        text={toast.text}
        error={toast.error}
        onClose={() => setToast({ text: '', error: false })}
      />
    </Context.Provider>
  );
}

export const useStore = () => useContext(Context);

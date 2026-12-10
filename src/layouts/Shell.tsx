import { useEffect } from 'react';
import { Outlet, useLocation } from 'react-router-dom';
import { WifiOff, X, LogOut } from 'lucide-react';
import { useStore } from '../context/StoreContext';
import { NavigationMenu, NAV_ITEMS } from '../components/NavigationMenu';

export default function Shell() {
  const { data, logout, menuOpen, setMenuOpen } = useStore();
  const loc = useLocation();

  useEffect(() => {
    document.documentElement.dataset.theme = data?.settings.theme || 'dark';
  }, [data?.settings.theme]);

  useEffect(() => {
    if (data?.settings.startup_fullscreen && !document.fullscreenElement) {
      document.documentElement.requestFullscreen().catch(() => {});
    }
  }, [data?.settings.startup_fullscreen]);

  useEffect(() => {
    setMenuOpen(false);
  }, [loc.pathname, setMenuOpen]);

  useEffect(() => {
    if (!menuOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setMenuOpen(false);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [menuOpen, setMenuOpen]);

  const currentLabel = NAV_ITEMS.find((x) => x.path === loc.pathname)?.label || 'Workspace';

  return (
    <div className="app-shell">
      <div className="window-bar">
        <div className="brand-mark tiny">p</div>
        <b>{data!.settings.business_name || 'Offline POS Pro'}</b>
        {data!.settings.shop_id && (
          <>
            <span className="window-separator" />
            <span className="mono">{data!.settings.shop_id}</span>
          </>
        )}
        <span className="window-separator" />
        <span>{currentLabel}</span>
        <span className="window-right">
          <WifiOff size={12} />
          Offline · {data!.database}
        </span>
      </div>

      <main>
        {!data!.license.active && (
          <div className="license-banner">
            Licence inactive. Historical records remain available. Activate a key in Settings to
            continue trading.
          </div>
        )}
        <Outlet />
      </main>

      <div className="status-bar">
        <span>
          <span className="status-dot" />
          All changes saved locally
        </span>
        <span>{data!.settings.business_name}</span>
        <span>
          {data!.license.mode === 'trial'
            ? `${data!.license.days_remaining} days left in trial`
            : data!.license.permanent
            ? 'Lifetime licence'
            : 'Activated licence'}
          <i />
          v1.0.0
        </span>
      </div>

      {menuOpen && (
        <div className="manage-backdrop" onClick={() => setMenuOpen(false)}>
          <aside
            className="manage-drawer"
            role="dialog"
            aria-modal="true"
            aria-label="Management menu"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="manage-drawer-head">
              <div className="manage-drawer-brand">
                <div className="brand-mark">
                  p<span />
                </div>
                <div>
                  <b>{data!.settings.business_name || 'Offline POS Pro'}</b>
                  <small>
                    {data!.user.name} · {data!.user.role}
                  </small>
                </div>
              </div>
              <button
                type="button"
                className="icon-button"
                onClick={() => setMenuOpen(false)}
                aria-label="Close menu"
              >
                <X size={18} />
              </button>
            </div>
            <div className="manage-drawer-nav">
              <NavigationMenu user={data!.user} onNavigate={() => setMenuOpen(false)} />
            </div>
            <button type="button" className="manage-drawer-logout" onClick={logout}>
              <LogOut size={18} />
              <span>Lock / Sign out</span>
            </button>
          </aside>
        </div>
      )}
    </div>
  );
}

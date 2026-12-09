import { useEffect, useState } from 'react';
import { Outlet } from 'react-router-dom';
import { WifiOff } from 'lucide-react';
import { useStore } from '../context/StoreContext';
import { AppSidebar } from '../components/AppSidebar';

export default function Shell() {
  const { data, logout } = useStore();
  const [expanded, setExpanded] = useState(false);

  useEffect(() => {
    document.documentElement.dataset.theme = data?.settings.theme || 'dark';
  }, [data?.settings.theme]);

  useEffect(() => {
    if (data?.settings.startup_fullscreen && !document.fullscreenElement) {
      document.documentElement.requestFullscreen().catch(() => {});
    }
  }, [data?.settings.startup_fullscreen]);

  return (
    <div className={`app-shell ${expanded ? 'expanded' : ''}`}>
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
        Retail workspace
        <span className="window-right">
          <WifiOff size={12} />
          Offline · {data!.database}
        </span>
      </div>

      <AppSidebar
        user={data!.user}
        expanded={expanded}
        onToggle={() => setExpanded(!expanded)}
        onLogout={logout}
      />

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
    </div>
  );
}

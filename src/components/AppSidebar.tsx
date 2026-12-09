import { PanelLeftClose, PanelLeftOpen, LogOut } from 'lucide-react';
import type { Row } from '../services/api';
import { NavigationMenu } from './NavigationMenu';

export function AppSidebar({
  user,
  expanded,
  onToggle,
  onLogout,
}: {
  user: Row;
  expanded: boolean;
  onToggle: () => void;
  onLogout: () => void;
}) {
  return (
    <aside className="sidebar">
      <button className="brand-home" onClick={onToggle} title="Toggle navigation">
        <div className="brand-mark">
          p<span />
        </div>
        {expanded && (
          <b>
            POS <em>PRO</em>
          </b>
        )}
      </button>
      <NavigationMenu user={user} />
      <div className="sidebar-footer">
        <button
          title="Lock / sign out"
          className="sidebar-toggle"
          onClick={onLogout}
        >
          <LogOut size={18} />
          {expanded && <span>Lock / Sign out</span>}
        </button>
        <button title="Toggle sidebar" className="sidebar-toggle" onClick={onToggle}>
          {expanded ? <PanelLeftClose size={18} /> : <PanelLeftOpen size={18} />}
        </button>
      </div>
    </aside>
  );
}

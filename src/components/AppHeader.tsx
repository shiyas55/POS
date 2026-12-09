import { ChevronRight, LogOut } from 'lucide-react';
import { useLocation } from 'react-router-dom';
import type { Row } from '../services/api';
import { NAV_ITEMS } from './NavigationMenu';

export function AppHeader({
  user,
  clock,
  onLogout,
}: {
  user: Row;
  clock: Date;
  onLogout: () => void;
}) {
  const loc = useLocation();
  const roleLabel =
    user.role === 'admin'
      ? 'Administrator'
      : user.role === 'technician'
      ? 'Technician'
      : user.role;

  return (
    <header className="app-header">
      <div className="breadcrumb">
        <span>{loc.pathname === '/' ? 'Register' : 'Management'}</span>
        <ChevronRight size={14} />
        <strong>{NAV_ITEMS.find((x) => x.path === loc.pathname)?.label || 'Workspace'}</strong>
      </div>
      <div className="header-right">
        <span className="register-badge">
          <span className="status-dot" />
          REGISTER 01
        </span>
        <span className="header-date">
          {clock.toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' })}
          <i /> {clock.toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' })}
        </span>
        <div className="user-avatar">{user.name.charAt(0)}</div>
        <div className="user-label">
          <b>{user.name}</b>
          <small>{roleLabel}</small>
        </div>
        <button className="icon-button" title="Lock / sign out" onClick={onLogout}>
          <LogOut size={17} />
        </button>
      </div>
    </header>
  );
}

import { NavLink } from 'react-router-dom';
import {
  LayoutDashboard,
  ShoppingCart,
  Receipt,
  Package,
  FolderTree,
  Boxes,
  Truck,
  Users,
  Contact,
  ScanBarcode,
  Printer,
  Wallet,
  ChartNoAxesCombined,
  Shield,
  Settings,
  DatabaseBackup,
} from 'lucide-react';
import { hasPermission } from '../utils/format';
import type { Row } from '../services/api';

export const NAV_ITEMS = [
  { path: '/', label: 'Point of sale', icon: ShoppingCart, permission: 'sale' },
  { path: '/dashboard', label: 'Dashboard', icon: LayoutDashboard, permission: 'view_reports' },
  { path: '/sales', label: 'Sales & returns', icon: Receipt, permission: 'view_sales' },
  { path: '/products', label: 'Products', icon: Package, permission: 'view_products' },
  { path: '/categories', label: 'Categories', icon: FolderTree, permission: 'edit_products' },
  { path: '/inventory', label: 'Inventory', icon: Boxes, permission: 'inventory' },
  { path: '/purchases', label: 'Purchases', icon: Truck, permission: 'purchases' },
  { path: '/customers', label: 'Customers', icon: Users, permission: 'customers' },
  { path: '/suppliers', label: 'Suppliers', icon: Contact, permission: 'purchases' },
  { path: '/barcodes', label: 'Price tags', icon: ScanBarcode, permission: 'print' },
  { path: '/receipts', label: 'Receipts', icon: Printer, permission: 'view_sales' },
  { path: '/expenses', label: 'Expenses', icon: Wallet, permission: 'expenses' },
  { path: '/reports', label: 'Reports', icon: ChartNoAxesCombined, permission: 'view_reports' },
  { path: '/users', label: 'Users & roles', icon: Shield, permission: 'manage_users' },
  { path: '/settings', label: 'Settings', icon: Settings, permission: 'configure_settings' },
  { path: '/backup', label: 'Database backup', icon: DatabaseBackup, permission: 'backup' },
] as const;

export function NavigationMenu({
  user,
  onNavigate,
}: {
  user: Row;
  onNavigate?: () => void;
}) {
  const allowed = NAV_ITEMS.filter(
    (item) => item.path === '/' || hasPermission(user, item.permission)
  );
  return (
    <nav>
      {allowed.map((item, i) => {
        const Icon = item.icon;
        return (
          <NavLink
            key={item.path}
            to={item.path}
            end={item.path === '/'}
            title={item.label}
            onClick={onNavigate}
            className={({ isActive }) => `${isActive ? 'active' : ''} ${i === 1 ? 'nav-divider' : ''}`}
          >
            <Icon size={20} />
            <span>{item.label}</span>
          </NavLink>
        );
      })}
    </nav>
  );
}

import { Routes, Route, Navigate } from 'react-router-dom';
import { useStore } from './context/StoreContext';
import { hasPermission } from './utils/format';
import Shell from './layouts/Shell';
import Auth from './pages/Auth';
import POS from './pages/POS';
import Products from './pages/Products';
import Dashboard from './pages/Dashboard';
import Categories from './pages/Categories';
import Inventory from './pages/Inventory';
import Purchases from './pages/Purchases';
import Sales from './pages/Sales';
import Contacts from './pages/Contacts';
import Expenses from './pages/Expenses';
import Users from './pages/Users';
import Settings from './pages/Settings';
import Backup from './pages/Backup';
import Reports from './pages/Reports';
import Barcodes from './pages/Barcodes';

export default function App() {
  const { data } = useStore();
  if (!data) return <Auth />;

  const user = data.user;
  const can = (perm: string) => hasPermission(user, perm);

  return (
    <Routes>
      <Route element={<Shell />}>
        <Route index element={<POS />} />
        {can('view_products') && <Route path="products" element={<Products />} />}
        {can('view_sales') && (
          <>
            <Route path="sales" element={<Sales />} />
            <Route path="receipts" element={<Sales receipts />} />
          </>
        )}
        {can('customers') && <Route path="customers" element={<Contacts kind="customers" />} />}
        {can('print') && <Route path="barcodes" element={<Barcodes />} />}
        {can('view_reports') && (
          <>
            <Route path="dashboard" element={<Dashboard />} />
            <Route path="reports" element={<Reports />} />
          </>
        )}
        {can('edit_products') && <Route path="categories" element={<Categories />} />}
        {can('inventory') && <Route path="inventory" element={<Inventory />} />}
        {can('purchases') && (
          <>
            <Route path="purchases" element={<Purchases />} />
            <Route path="suppliers" element={<Contacts kind="suppliers" />} />
          </>
        )}
        {can('expenses') && <Route path="expenses" element={<Expenses />} />}
        {can('backup') && <Route path="backup" element={<Backup />} />}
        {can('manage_users') && <Route path="users" element={<Users />} />}
        {can('configure_settings') && <Route path="settings" element={<Settings />} />}
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}

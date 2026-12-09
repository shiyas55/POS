import { useState } from 'react';
import { Plus, Pencil, ShieldCheck, Wrench } from 'lucide-react';
import { Page, Modal, Form, Field, Submit, Badge } from '../components/ui';
import { useStore } from '../context/StoreContext';
import type { Row } from '../services/api';

const ROLE_DEFAULTS: Record<string, string[]> = {
  admin: [
    'view_products', 'add_products', 'edit_products', 'delete_products', 'view_sales',
    'sale', 'hold', 'apply_discounts', 'change_prices', 'refund_sales', 'void_sales',
    'inventory', 'purchases', 'customers', 'expenses', 'view_reports', 'print',
    'manage_users', 'configure_settings', 'license', 'backup', 'restore',
  ],
  technician: [
    'view_products', 'add_products', 'edit_products', 'view_sales', 'sale', 'hold',
    'apply_discounts', 'change_prices', 'view_reports', 'print', 'manage_users',
    'configure_settings', 'license', 'backup', 'restore', 'inventory', 'customers',
  ],
  manager: [
    'view_products', 'add_products', 'edit_products', 'delete_products', 'view_sales',
    'sale', 'hold', 'apply_discounts', 'change_prices', 'refund_sales', 'void_sales',
    'inventory', 'purchases', 'customers', 'expenses', 'view_reports', 'print', 'backup',
  ],
  cashier: ['view_products', 'view_sales', 'sale', 'hold', 'customers', 'print'],
};

export default function Users() {
  const { data, act } = useStore();
  const [edit, setEdit] = useState<Row | null>(null);
  const [role, setRole] = useState('cashier');
  const [customPerms, setCustomPerms] = useState(false);
  const [selectedPerms, setSelectedPerms] = useState<string[]>([]);

  function openEdit(u: Row) {
    const initialRole = u.role || 'cashier';
    setRole(initialRole);
    setCustomPerms(!!u.custom_permissions);
    setSelectedPerms(u.permissions || ROLE_DEFAULTS[initialRole] || []);
    setEdit(u);
  }

  function handleRoleChange(nextRole: string) {
    setRole(nextRole);
    if (!customPerms) {
      setSelectedPerms(ROLE_DEFAULTS[nextRole] || []);
    }
  }

  return (
    <Page
      title="Users & roles"
      subtitle="Local accounts with role and per-user permission checks enforced in the backend."
      actions={
        <button className="button primary" onClick={() => openEdit({})}>
          <Plus size={16} />
          New user
        </button>
      }
    >
      <section className="panel">
        <table className="data-table">
          <thead>
            <tr>
              <th>Name</th>
              <th>Username</th>
              <th>Role</th>
              <th>Permissions</th>
              <th>Status</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {data!.users.map((u: Row) => (
              <tr key={u.id}>
                <td>
                  <b>{u.name}</b>
                </td>
                <td>{u.username}</td>
                <td className="capitalize">
                  {u.role === 'admin'
                    ? 'Administrator'
                    : u.role === 'technician'
                    ? 'Technician'
                    : u.role}
                </td>
                <td>
                  <Badge tone={u.custom_permissions ? 'blue' : 'gray'}>
                    {u.custom_permissions ? 'Custom' : 'Role default'} ·{' '}
                    {(u.permissions || []).length}
                  </Badge>
                </td>
                <td>
                  <Badge tone={u.active ? 'green' : 'gray'}>
                    {u.active ? 'Active' : 'Disabled'}
                  </Badge>
                </td>
                <td>
                  <button className="icon-button" title="Edit user" onClick={() => openEdit(u)}>
                    <Pencil size={16} />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <div className="role-cards">
        {[
          [
            'Administrator',
            'All store operations, user management, settings, licences and restore.',
            ShieldCheck,
          ],
          [
            'Technician',
            'Hardware setup, printers, SQL Server/backups, licence activation, support diagnostics and POS testing.',
            Wrench,
          ],
          [
            'Manager',
            'Sales, discounts, price changes, voids, returns, products, purchasing, reports and backup.',
            ShieldCheck,
          ],
          [
            'Cashier',
            'Standard-price sales, held orders, customers, receipts and product lookup.',
            ShieldCheck,
          ],
        ].map(([name, text, Icon]: any) => (
          <section className="panel" key={name}>
            <Icon size={24} />
            <h3>{name}</h3>
            <p>{text}</p>
          </section>
        ))}
      </div>

      {edit && (
        <Modal title={edit.id ? 'Edit user' : 'New user'} onClose={() => setEdit(null)} wide>
          <Form
            onSubmit={async (f) => {
              await act(
                'save_user',
                {
                  ...Object.fromEntries(f),
                  id: edit.id || '',
                  role,
                  active: !!f.get('active'),
                  ...(customPerms
                    ? { permissions: selectedPerms }
                    : { reset_permissions: true }),
                },
                'User saved'
              );
              setEdit(null);
            }}
          >
            <div className="modal-body">
              <div className="form-grid">
                <Field label="Full name">
                  <input name="name" defaultValue={edit.name} required autoFocus />
                </Field>
                <Field label="Username">
                  <input
                    name="username"
                    defaultValue={edit.username}
                    required
                    autoComplete="off"
                  />
                </Field>
                <Field
                  label={
                    edit.id ? 'New password (leave blank to keep existing)' : 'Password'
                  }
                >
                  <input
                    type="password"
                    name="password"
                    minLength={8}
                    required={!edit.id}
                    autoComplete="new-password"
                  />
                </Field>
                <Field label="Role">
                  <select
                    name="role"
                    value={role}
                    onChange={(e) => handleRoleChange(e.target.value)}
                  >
                    <option value="cashier">Cashier</option>
                    <option value="manager">Manager</option>
                    <option value="technician">Technician</option>
                    <option value="admin">Administrator</option>
                  </select>
                </Field>
              </div>
              <label className="toggle-field">
                <input
                  name="active"
                  type="checkbox"
                  defaultChecked={edit.active === undefined || !!edit.active}
                />
                <span />
                Active account
              </label>

              <label className="toggle-field">
                <input
                  type="checkbox"
                  checked={customPerms}
                  onChange={(e) => {
                    const checked = e.target.checked;
                    setCustomPerms(checked);
                    if (!checked) setSelectedPerms(ROLE_DEFAULTS[role] || []);
                  }}
                />
                <span />
                Customize individual permissions for this user
              </label>

              <div className="perm-grid">
                {(data!.all_permissions || []).map((p: Row) => (
                  <label className="check" key={p.id}>
                    <input
                      type="checkbox"
                      disabled={!customPerms}
                      checked={selectedPerms.includes(p.id)}
                      onChange={() =>
                        setSelectedPerms((cur) =>
                          cur.includes(p.id)
                            ? cur.filter((x) => x !== p.id)
                            : [...cur, p.id]
                        )
                      }
                    />
                    <span>{p.name}</span>
                  </label>
                ))}
              </div>
            </div>
            <footer>
              <button type="button" className="button" onClick={() => setEdit(null)}>
                Cancel
              </button>
              <Submit>Save user</Submit>
            </footer>
          </Form>
        </Modal>
      )}
    </Page>
  );
}

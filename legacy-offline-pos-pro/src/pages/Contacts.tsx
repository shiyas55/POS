import { useState } from 'react';
import { Plus, Pencil, Download, Wallet, History } from 'lucide-react';
import { Page, SearchBox, Modal, Form, Field, Submit, Empty } from '../components/ui';
import { useStore } from '../context/StoreContext';
import type { Row } from '../services/api';
import { money, minor, date, exportCSV } from '../utils/format';
import { CustomerForm } from '../modules/customers/CustomerForm';
import { SupplierForm } from '../modules/suppliers/SupplierForm';

export default function Contacts({ kind }: { kind: 'customers' | 'suppliers' }) {
  const { data, act } = useStore();
  const [search, setSearch] = useState('');
  const [edit, setEdit] = useState<Row | null>(null);
  const [history, setHistory] = useState<Row | null>(null);
  const [payment, setPayment] = useState<Row | null>(null);

  const customer = kind === 'customers';
  const singular = customer ? 'customer' : 'supplier';
  const title = customer ? 'Customers' : 'Suppliers';
  const symbol = data!.settings.currency_symbol;

  const rows = data![kind].filter((c: Row) =>
    [c.name, c.phone, c.email].join(' ').toLowerCase().includes(search.toLowerCase())
  );

  const documents = (contact: Row) =>
    data![customer ? 'sales' : 'purchases'].filter(
      (s: Row) => s[customer ? 'customer_id' : 'supplier_id'] === contact.id
    );

  return (
    <Page
      title={title}
      subtitle={
        customer
          ? 'Build customer relationships and manage credit balances.'
          : 'Manage vendors, purchases and supplier balances.'
      }
      actions={
        <>
          <button className="button" onClick={() => exportCSV(kind, rows)}>
            <Download size={16} />
            Export
          </button>
          <button className="button primary" onClick={() => setEdit({})}>
            <Plus size={16} />
            New {singular}
          </button>
        </>
      }
    >
      <section className="panel">
        <div className="table-toolbar">
          <SearchBox value={search} onChange={setSearch} placeholder={`Search ${kind}…`} />
          <span className="muted">{rows.length} records</span>
        </div>
        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                <th>Name</th>
                <th>Phone</th>
                <th>Email</th>
                <th>Tax number</th>
                {customer && <th className="num">Credit limit</th>}
                <th className="num">Outstanding</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {rows.map((c: Row) => (
                <tr key={c.id}>
                  <td>
                    <b>{c.name}</b>
                    <small>{c.address}</small>
                  </td>
                  <td>{c.phone || '—'}</td>
                  <td>{c.email || '—'}</td>
                  <td>{c.tax_number || '—'}</td>
                  {customer && <td className="num">{money(c.credit_limit, symbol)}</td>}
                  <td className={`num ${c.balance ? 'text-warning' : ''}`}>
                    {money(c.balance, symbol)}
                  </td>
                  <td>
                    <div className="row-actions">
                      <button title="History" onClick={() => setHistory(c)}>
                        <History size={16} />
                      </button>
                      <button
                        title="Record payment"
                        disabled={!c.balance}
                        onClick={() => setPayment(c)}
                      >
                        <Wallet size={16} />
                      </button>
                      <button title="Edit" onClick={() => setEdit(c)}>
                        <Pencil size={16} />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {!rows.length && (
          <Empty
            title={`No ${kind} yet`}
            text={`Add a ${singular} to keep contact and transaction details together.`}
          />
        )}
      </section>

      {edit &&
        (customer ? (
          <CustomerForm value={edit} onClose={() => setEdit(null)} />
        ) : (
          <SupplierForm value={edit} onClose={() => setEdit(null)} />
        ))}

      {history && (
        <Modal title={`${history.name} · Transaction history`} onClose={() => setHistory(null)} wide>
          <div className="modal-body">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Document</th>
                  <th>Date</th>
                  <th>Status</th>
                  <th className="num">Total</th>
                  <th className="num">Paid</th>
                </tr>
              </thead>
              <tbody>
                {documents(history).map((s: Row) => (
                  <tr key={s.id}>
                    <td>{s.invoice || s.number}</td>
                    <td>{date(s.created_at)}</td>
                    <td>{s.status}</td>
                    <td className="num">{money(s.total, symbol)}</td>
                    <td className="num">{money(s.paid, symbol)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {!documents(history).length && (
              <Empty
                title="No transactions"
                text="Documents linked to this contact appear here."
              />
            )}
          </div>
        </Modal>
      )}

      {payment && (
        <Modal
          title={`Record ${customer ? 'customer' : 'supplier'} payment`}
          onClose={() => setPayment(null)}
        >
          <Form
            onSubmit={async (f) => {
              await act(
                `${singular}_payment`,
                {
                  contact_id: payment.id,
                  document_id: f.get('document_id'),
                  amount: minor(String(f.get('amount'))),
                  method: f.get('method'),
                },
                'Payment recorded'
              );
              setPayment(null);
            }}
          >
            <div className="modal-body">
              <Field label="Outstanding invoice">
                <select required name="document_id">
                  {documents(payment)
                    .filter((d: Row) => d.total - (d.refunded || 0) > d.paid)
                    .map((d: Row) => (
                      <option key={d.id} value={d.id}>
                        {d.invoice || d.number} ·{' '}
                        {money(d.total - (d.refunded || 0) - d.paid, symbol)}
                      </option>
                    ))}
                </select>
              </Field>
              <Field label="Amount">
                <input
                  name="amount"
                  type="number"
                  min="0.01"
                  max={payment.balance / 100}
                  step="0.01"
                  required
                />
              </Field>
              <Field label="Method">
                <select name="method">
                  {['Cash', 'Card', 'UPI', 'Bank transfer', 'Other'].map((m) => (
                    <option key={m}>{m}</option>
                  ))}
                </select>
              </Field>
            </div>
            <footer>
              <Submit>Record payment</Submit>
            </footer>
          </Form>
        </Modal>
      )}
    </Page>
  );
}

import { useState } from 'react';
import {
  Plus,
  History,
  Download,
  Boxes,
  TriangleAlert,
  PackageCheck,
  Layers,
} from 'lucide-react';
import {
  Page,
  SearchBox,
  Modal,
  Form,
  Field,
  Submit,
  Empty,
  Badge,
} from '../components/ui';
import { useStore } from '../context/StoreContext';
import { api, type Row } from '../services/api';
import { money, qty, quantity, date, exportCSV } from '../utils/format';
import { BulkStockDialog } from '../modules/products/BulkStockDialog';

export default function Inventory() {
  const { data, act, notify } = useStore();
  const [search, setSearch] = useState('');
  const [low, setLow] = useState(false);
  const [adjust, setAdjust] = useState<Row | null>(null);
  const [history, setHistory] = useState<Row | null>(null);
  const [bulk, setBulk] = useState(false);

  const rows = data!.products.filter(
    (p: Row) =>
      p.active &&
      !p.service &&
      (!low || p.stock <= p.min_stock) &&
      [p.name, p.sku].join(' ').toLowerCase().includes(search.toLowerCase())
  );

  async function show(p: Row) {
    try {
      setHistory({ product: p, rows: await api('stock_history', { id: p.id }) });
    } catch (e) {
      notify(String(e), true);
    }
  }

  return (
    <Page
      title="Inventory"
      subtitle="Live stock balances with a traceable movement history."
      actions={
        <>
          <button className="button" onClick={() => setBulk(true)}>
            <Layers size={16} />
            Bulk stock update
          </button>
          <button
            className="button"
            onClick={() =>
              exportCSV(
                'inventory',
                rows.map((p: Row) => ({
                  sku: p.sku,
                  name: p.name,
                  stock: p.stock / 1000,
                  unit: p.unit,
                  cost: p.cost / 100,
                  value: Math.round((p.stock * p.cost) / 1000) / 100,
                }))
              )
            }
          >
            <Download size={16} />
            Export stock
          </button>
        </>
      }
    >
      <div className="summary-strip">
        <div>
          <Boxes size={23} />
          <span>
            Stocked products
            <b>{rows.length}</b>
          </span>
        </div>
        <div>
          <PackageCheck size={23} />
          <span>
            Inventory value (cost)
            <b>
              {money(
                rows.reduce((n: number, p: Row) => n + Math.round((p.cost * p.stock) / 1000), 0),
                data!.settings.currency_symbol
              )}
            </b>
          </span>
        </div>
        <div>
          <TriangleAlert size={23} />
          <span>
            Low-stock alerts
            <b className="text-warning">
              {
                data!.products.filter(
                  (p: Row) => p.active && !p.service && p.stock <= p.min_stock
                ).length
              }
            </b>
          </span>
        </div>
      </div>

      <section className="panel">
        <div className="table-toolbar">
          <SearchBox value={search} onChange={setSearch} placeholder="Search inventory…" />
          <label className="check">
            <input type="checkbox" checked={low} onChange={(e) => setLow(e.target.checked)} />
            Low stock only
          </label>
        </div>
        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                <th>SKU</th>
                <th>Product name</th>
                <th>Group</th>
                <th className="num">In stock</th>
                <th className="num">Minimum</th>
                <th className="num">Stock value</th>
                <th>Status</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {rows.map((p: Row) => (
                <tr key={p.id}>
                  <td className="mono">{p.sku}</td>
                  <td>
                    <b>{p.name}</b>
                  </td>
                  <td>{p.category || '—'}</td>
                  <td className="num strong">
                    {qty(p.stock)} <small className="inline">{p.unit}</small>
                  </td>
                  <td className="num">{qty(p.min_stock)}</td>
                  <td className="num">
                    {money(
                      Math.round((p.stock * p.cost) / 1000),
                      data!.settings.currency_symbol
                    )}
                  </td>
                  <td>
                    <Badge tone={p.stock <= p.min_stock ? 'orange' : 'green'}>
                      {p.stock <= 0
                        ? 'Out of stock'
                        : p.stock <= p.min_stock
                        ? 'Low stock'
                        : 'In stock'}
                    </Badge>
                  </td>
                  <td>
                    <div className="row-actions">
                      <button title="Stock history" onClick={() => show(p)}>
                        <History size={17} />
                      </button>
                      <button title="Adjust stock" onClick={() => setAdjust(p)}>
                        <Plus size={17} />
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
            title="No inventory records"
            text="Add stock-tracked products to start managing inventory."
          />
        )}
      </section>

      {adjust && (
        <Modal title={`Adjust stock · ${adjust.name}`} onClose={() => setAdjust(null)}>
          <Form
            onSubmit={async (f) => {
              await act(
                'adjust_stock',
                {
                  product_id: adjust.id,
                  quantity: quantity(String(f.get('quantity'))),
                  reason: f.get('reason'),
                },
                'Stock adjustment recorded'
              );
              setAdjust(null);
            }}
          >
            <div className="modal-body">
              <p>
                Current balance:{' '}
                <b>
                  {qty(adjust.stock)} {adjust.unit}
                </b>
              </p>
              <Field
                label="Quantity change"
                hint="Positive to add stock, negative to remove stock."
              >
                <input name="quantity" type="number" step="0.001" required autoFocus />
              </Field>
              <Field label="Reason">
                <input
                  name="reason"
                  required
                  placeholder="Stock count, damage, opening balance…"
                  maxLength={255}
                />
              </Field>
            </div>
            <footer>
              <Submit>Save adjustment</Submit>
            </footer>
          </Form>
        </Modal>
      )}

      {history && (
        <Modal
          title={`${history.product.name} · Stock history`}
          onClose={() => setHistory(null)}
          wide
        >
          <div className="modal-body">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Document type</th>
                  <th>Document</th>
                  <th>User</th>
                  <th>Date</th>
                  <th className="num">Quantity</th>
                  <th className="num">In stock</th>
                  <th>Unit of measure</th>
                  <th>Reason</th>
                </tr>
              </thead>
              <tbody>
                {history.rows.map((m: Row) => (
                  <tr key={m.id}>
                    <td className="capitalize">{m.kind}</td>
                    <td>{m.reference || '—'}</td>
                    <td>{m.user_name || '—'}</td>
                    <td>{date(m.created_at, true)}</td>
                    <td className={`num ${m.quantity < 0 ? 'text-danger' : 'text-success'}`}>
                      {m.quantity > 0 ? '+' : ''}
                      {qty(m.quantity)}
                    </td>
                    <td className="num">{qty(m.balance)}</td>
                    <td>{m.unit || history.product.unit}</td>
                    <td>{m.reason}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {!history.rows.length && (
              <Empty
                title="No stock movements"
                text="Opening stock, purchases, sales and adjustments are recorded here."
              />
            )}
          </div>
        </Modal>
      )}

      {bulk && <BulkStockDialog onClose={() => setBulk(false)} />}
    </Page>
  );
}

import { useState } from 'react';
import { Plus, Trash2, Download, PackagePlus } from 'lucide-react';
import { Page, SearchBox, Modal, Form, Field, Submit, Empty, Badge } from '../components/ui';
import { useStore } from '../context/StoreContext';
import type { Row } from '../services/api';
import { money, minor, quantity, date, exportCSV } from '../utils/format';
import { ProductForm } from '../modules/products/ProductForm';

export default function Purchases() {
  const { data } = useStore();
  const [search, setSearch] = useState('');
  const [create, setCreate] = useState(false);

  const rows = data!.purchases.filter((p: Row) =>
    [p.number, p.supplier_name, p.payment_method]
      .join(' ')
      .toLowerCase()
      .includes(search.toLowerCase())
  );

  return (
    <Page
      title="Purchases"
      subtitle="Receive products from suppliers, pay via Cash / GPay or Supplier Credit."
      actions={
        <>
          <button
            className="button"
            onClick={() =>
              exportCSV(
                'purchases',
                rows.map((p: Row) => ({
                  number: p.number,
                  date: p.created_at,
                  supplier: p.supplier_name,
                  method: p.payment_method || 'Cash',
                  total: p.total / 100,
                  paid: p.paid / 100,
                  status: p.status,
                }))
              )
            }
          >
            <Download size={16} />
            Export
          </button>
          <button className="button primary" onClick={() => setCreate(true)}>
            <Plus size={16} />
            New purchase
          </button>
        </>
      }
    >
      <section className="panel">
        <div className="table-toolbar">
          <SearchBox
            value={search}
            onChange={setSearch}
            placeholder="Search purchase number or supplier…"
          />
        </div>
        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                <th>Purchase number</th>
                <th>Supplier</th>
                <th>Date</th>
                <th>Method</th>
                <th>Status</th>
                <th className="num">Total</th>
                <th className="num">Paid</th>
                <th className="num">Credit / Balance</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((p: Row) => (
                <tr key={p.id}>
                  <td className="mono">
                    <b>{p.number}</b>
                  </td>
                  <td>{p.supplier_name}</td>
                  <td>{date(p.created_at, true)}</td>
                  <td>{p.payment_method || 'Cash'}</td>
                  <td>
                    <Badge tone={p.status === 'paid' ? 'green' : 'orange'}>{p.status}</Badge>
                  </td>
                  <td className="num">{money(p.total, data!.settings.currency_symbol)}</td>
                  <td className="num">{money(p.paid, data!.settings.currency_symbol)}</td>
                  <td className="num">
                    {money(p.total - p.paid, data!.settings.currency_symbol)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {!rows.length && (
          <Empty
            title="No purchases yet"
            text="Create a purchase to receive stock and record supplier payments or credit."
          />
        )}
      </section>
      {create && <PurchaseForm onClose={() => setCreate(false)} />}
    </Page>
  );
}

function PurchaseForm({ onClose }: { onClose: () => void }) {
  const { data, act } = useStore();
  const [supplierId, setSupplierId] = useState('');
  const [lines, setLines] = useState<Row[]>([]);
  const [paymentMethod, setPaymentMethod] = useState('Cash');
  const [paidAmount, setPaidAmount] = useState('0');
  const [addingProduct, setAddingProduct] = useState(false);
  const [request] = useState(() => crypto.randomUUID());

  const total = lines.reduce((n, l) => {
    const net = Math.round(Number(l.cost) * 100 * Number(l.quantity));
    return n + net + Math.round((net * Number(l.tax)) / 100);
  }, 0);

  function update(index: number, key: string, value: string) {
    setLines((a) => a.map((l, i) => (i === index ? { ...l, [key]: value } : l)));
  }

  function handleMethodChange(method: string) {
    setPaymentMethod(method);
    if (method === 'Credit') {
      setPaidAmount('0');
    } else if (total > 0 && Number(paidAmount) === 0) {
      setPaidAmount((total / 100).toFixed(2));
    }
  }

  return (
    <>
      <Modal title="New purchase" onClose={onClose} wide>
        <Form
          onSubmit={async (f) => {
            await act(
              'purchase',
              {
                request_id: request,
                supplier_id: supplierId,
                payment_method: paymentMethod,
                paid: paymentMethod === 'Credit' ? 0 : minor(paidAmount || '0'),
                note: f.get('note'),
                items: lines.map((l) => ({
                  product_id: l.product_id,
                  quantity: quantity(l.quantity),
                  cost: minor(l.cost),
                  tax_bp: minor(l.tax),
                })),
              },
              'Purchase received and stock updated'
            );
            onClose();
          }}
        >
          <div className="modal-body">
            <div className="form-grid">
              <Field label="Supplier">
                <select
                  name="supplier_id"
                  value={supplierId}
                  onChange={(e) => setSupplierId(e.target.value)}
                  required
                >
                  <option value="">Select supplier</option>
                  {data!.suppliers.map((s: Row) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Add product">
                <div className="input-action">
                  <select
                    aria-label="Add product"
                    value=""
                    onChange={(e) => {
                      const p = data!.products.find((x: Row) => x.id === e.target.value);
                      if (p) {
                        setLines((a) => [
                          ...a,
                          {
                            product_id: p.id,
                            name: p.name,
                            quantity: '1',
                            cost: String(p.cost / 100),
                            tax: String(p.tax_bp / 100),
                          },
                        ]);
                      }
                    }}
                  >
                    <option value="">Choose a product…</option>
                    {data!.products
                      .filter((p: Row) => p.active)
                      .map((p: Row) => (
                        <option key={p.id} value={p.id}>
                          {p.name} · {p.sku}
                        </option>
                      ))}
                  </select>
                  <button
                    type="button"
                    className="button"
                    title="Quick add new product"
                    onClick={() => setAddingProduct(true)}
                  >
                    <PackagePlus size={16} />
                    New product
                  </button>
                </div>
              </Field>
            </div>

            <table className="data-table purchase-lines">
              <thead>
                <tr>
                  <th>Product</th>
                  <th>Quantity</th>
                  <th>Cost (excl. tax)</th>
                  <th>Tax %</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {lines.map((l, i) => (
                  <tr key={i}>
                    <td>{l.name}</td>
                    <td>
                      <input
                        aria-label={`Purchase quantity ${i + 1}`}
                        type="number"
                        min="0.001"
                        step="0.001"
                        value={l.quantity}
                        onChange={(e) => update(i, 'quantity', e.target.value)}
                        required
                      />
                    </td>
                    <td>
                      <input
                        aria-label={`Purchase cost ${i + 1}`}
                        type="number"
                        min="0"
                        step="0.01"
                        value={l.cost}
                        onChange={(e) => update(i, 'cost', e.target.value)}
                        required
                      />
                    </td>
                    <td>
                      <input
                        aria-label={`Purchase tax ${i + 1}`}
                        type="number"
                        min="0"
                        max="100"
                        step="0.01"
                        value={l.tax}
                        onChange={(e) => update(i, 'tax', e.target.value)}
                        required
                      />
                    </td>
                    <td>
                      <button
                        type="button"
                        className="icon-button"
                        aria-label="Remove purchase item"
                        onClick={() => setLines((a) => a.filter((_, j) => i !== j))}
                      >
                        <Trash2 size={16} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>

            {!lines.length && (
              <Empty
                title="Add products to this purchase"
                text="Select existing products or click New product to add one directly."
              />
            )}

            <div className="purchase-total">
              <span>Purchase total</span>
              <strong>{money(total, data!.settings.currency_symbol)}</strong>
            </div>

            <div className="form-grid">
              <Field label="Payment method">
                <select
                  name="payment_method"
                  value={paymentMethod}
                  onChange={(e) => handleMethodChange(e.target.value)}
                >
                  <option value="Cash">Cash</option>
                  <option value="GPay">GPay / UPI</option>
                  <option value="Bank transfer">Bank transfer</option>
                  <option value="Card">Card</option>
                  <option value="Credit">Supplier Credit (Unpaid)</option>
                  <option value="Other">Other</option>
                </select>
              </Field>
              <Field
                label="Amount paid"
                hint={
                  paymentMethod === 'Credit'
                    ? 'Entire amount recorded as supplier credit.'
                    : 'Any unpaid remainder is added to supplier credit.'
                }
              >
                <div className="input-action">
                  <input
                    name="paid"
                    aria-label="Amount paid"
                    type="number"
                    min="0"
                    max={total / 100}
                    step="0.01"
                    value={paymentMethod === 'Credit' ? '0' : paidAmount}
                    readOnly={paymentMethod === 'Credit'}
                    onChange={(e) => setPaidAmount(e.target.value)}
                    required
                  />
                  {paymentMethod !== 'Credit' && total > 0 && (
                    <button
                      type="button"
                      className="button"
                      onClick={() => setPaidAmount((total / 100).toFixed(2))}
                    >
                      Pay full
                    </button>
                  )}
                </div>
              </Field>
            </div>
            <Field label="Reference / note">
              <input name="note" placeholder="Supplier invoice or reference" />
            </Field>
          </div>
          <footer>
            <button className="button" type="button" onClick={onClose}>
              Cancel
            </button>
            <Submit>Confirm purchase</Submit>
          </footer>
        </Form>
      </Modal>
      {addingProduct && (
        <ProductForm
          value={{ supplier_id: supplierId }}
          onClose={() => setAddingProduct(false)}
          onSaved={(savedId, formSnapshot) => {
            setLines((a) => [
              ...a,
              {
                product_id: savedId,
                name: formSnapshot.name,
                quantity: '1',
                cost: String((formSnapshot.cost || 0) / 100),
                tax: String((formSnapshot.tax_bp || 0) / 100),
              },
            ]);
          }}
        />
      )}
    </>
  );
}

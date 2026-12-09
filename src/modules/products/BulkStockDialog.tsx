import { useState } from 'react';
import { useStore } from '../../context/StoreContext';
import type { Row } from '../../services/api';
import { Modal, Field, Form, Submit } from '../../components/ui';
import { qty, quantity } from '../../utils/format';

export function BulkStockDialog({ onClose }: { onClose: () => void }) {
  const { data, act, notify } = useStore();
  const stocked = data!.products.filter((p: Row) => p.active && !p.service);
  const [mode, setMode] = useState<'set' | 'delta'>('set');
  const [values, setValues] = useState<Record<string, string>>({});

  return (
    <Modal title="Bulk stock update" onClose={onClose} wide>
      <Form
        onSubmit={async (f) => {
          const items = stocked
            .filter((p: Row) => values[p.id] !== undefined && values[p.id] !== '')
            .map((p: Row) => ({
              product_id: p.id,
              quantity: quantity(values[p.id]),
            }));
          if (!items.length) {
            notify('Enter at least one stock quantity to update', true);
            return;
          }
          await act(
            'bulk_stock',
            {
              mode,
              reason: String(f.get('reason')),
              items,
            },
            'Bulk stock update recorded'
          );
          onClose();
        }}
      >
        <div className="modal-body">
          <div className="form-grid">
            <Field label="Update mode">
              <select value={mode} onChange={(e) => setMode(e.target.value as 'set' | 'delta')}>
                <option value="set">Set new stock balance</option>
                <option value="delta">Add / subtract delta</option>
              </select>
            </Field>
            <Field label="Audit reason">
              <input
                name="reason"
                required
                defaultValue="Bulk stock count"
                placeholder="Stock take, cycle count…"
                maxLength={255}
              />
            </Field>
          </div>
          <div className="table-scroll" style={{ maxHeight: '42vh' }}>
            <table className="data-table">
              <thead>
                <tr>
                  <th>SKU</th>
                  <th>Product</th>
                  <th className="num">Current stock</th>
                  <th>{mode === 'set' ? 'New balance' : 'Quantity change'}</th>
                </tr>
              </thead>
              <tbody>
                {stocked.map((p: Row) => (
                  <tr key={p.id}>
                    <td className="mono">{p.sku}</td>
                    <td>{p.name}</td>
                    <td className="num">
                      {qty(p.stock)} {p.unit}
                    </td>
                    <td>
                      <input
                        type="number"
                        step="0.001"
                        min={mode === 'set' ? '0' : undefined}
                        placeholder={mode === 'set' ? String(p.stock / 1000) : '0'}
                        value={values[p.id] ?? ''}
                        onChange={(e) => setValues({ ...values, [p.id]: e.target.value })}
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
        <footer>
          <button type="button" className="button" onClick={onClose}>
            Cancel
          </button>
          <Submit>Apply bulk update</Submit>
        </footer>
      </Form>
    </Modal>
  );
}

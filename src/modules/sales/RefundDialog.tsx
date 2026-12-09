import { useState } from 'react';
import { useStore } from '../../context/StoreContext';
import type { Row } from '../../services/api';
import { Modal, Field, Form, Submit } from '../../components/ui';
import { qty, quantity } from '../../utils/format';

export function RefundDialog({
  detail,
  overrideToken = '',
  onClose,
}: {
  detail: Row;
  overrideToken?: string;
  onClose: () => void;
}) {
  const { act, data } = useStore();
  const [request] = useState(() => crypto.randomUUID());
  const [amounts, setAmounts] = useState<Record<string, string>>({});

  return (
    <Modal title={`Return items · ${detail.sale.invoice}`} onClose={onClose} wide>
      <Form
        onSubmit={async (f) => {
          const items = detail.items
            .filter((i: Row) => Number(amounts[i.id] || 0) > 0)
            .map((i: Row) => ({
              sale_item_id: i.id,
              quantity: quantity(amounts[i.id]),
            }));
          await act(
            'refund',
            {
              request_id: request,
              sale_id: detail.sale.id,
              items,
              method: f.get('method'),
              reason: f.get('reason'),
              override_token: overrideToken || undefined,
            },
            'Return recorded and inventory restored'
          );
          onClose();
        }}
      >
        <div className="modal-body">
          <div className="info-box">
            Select the quantities to return. The original price and discount are preserved.
            Returned stock is added back automatically.
          </div>
          <table className="data-table">
            <thead>
              <tr>
                <th>Product</th>
                <th className="num">Available to return</th>
                <th>Return quantity</th>
              </tr>
            </thead>
            <tbody>
              {detail.items.map((i: Row) => (
                <tr key={i.id}>
                  <td>{i.name}</td>
                  <td className="num">{qty(i.quantity - i.refunded_qty)}</td>
                  <td>
                    <input
                      type="number"
                      min="0"
                      max={(i.quantity - i.refunded_qty) / 1000}
                      step="0.001"
                      value={amounts[i.id] || '0'}
                      onChange={(e) =>
                        setAmounts({ ...amounts, [i.id]: e.target.value })
                      }
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <button
            className="text-button"
            type="button"
            onClick={() =>
              setAmounts(
                Object.fromEntries(
                  detail.items.map((i: Row) => [
                    i.id,
                    String((i.quantity - i.refunded_qty) / 1000),
                  ])
                )
              )
            }
          >
            Select all remaining items
          </button>
          <div className="form-grid">
            <Field label="Refund method">
              <select name="method">
                {['Cash', 'Card', 'UPI', 'Bank transfer', 'Gift Card', 'Other', 'Credit'].map(
                  (m) => (
                    <option key={m}>{m}</option>
                  )
                )}
              </select>
            </Field>
            <Field label="Reason">
              <input name="reason" required placeholder="Reason for return" maxLength={255} />
            </Field>
          </div>
          <small className="muted">
            Returns are permanent accounting records and cannot be silently deleted.{' '}
            {data!.settings.currency}
          </small>
        </div>
        <footer>
          <button type="button" className="button" onClick={onClose}>
            Cancel
          </button>
          <Submit>Confirm return</Submit>
        </footer>
      </Form>
    </Modal>
  );
}

import { useStore } from '../../context/StoreContext';
import type { Row } from '../../services/api';
import { Modal, Field, Form, Submit } from '../../components/ui';

export function VoidSaleDialog({
  detail,
  overrideToken = '',
  onClose,
}: {
  detail: Row;
  overrideToken?: string;
  onClose: () => void;
}) {
  const { act } = useStore();
  return (
    <Modal title={`Void sale · ${detail.sale.invoice}`} onClose={onClose}>
      <Form
        onSubmit={async (f) => {
          await act(
            'void_sale',
            {
              sale_id: detail.sale.id,
              reason: String(f.get('reason')),
              override_token: overrideToken || undefined,
            },
            'Sale voided and stock restored'
          );
          onClose();
        }}
      >
        <div className="modal-body">
          <div className="alert warning">
            Voiding preserves the invoice in audit history, marks it voided, restores item
            stock, and reverses any unpaid credit balance.
          </div>
          <Field label="Void reason">
            <input
              name="reason"
              required
              autoFocus
              placeholder="Duplicate entry, cancelled order…"
              maxLength={255}
            />
          </Field>
        </div>
        <footer>
          <button type="button" className="button" onClick={onClose}>
            Cancel
          </button>
          <Submit>Void sale</Submit>
        </footer>
      </Form>
    </Modal>
  );
}

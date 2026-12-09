import { useStore } from '../../context/StoreContext';
import type { Row } from '../../services/api';
import { Modal, Field, Form, Submit } from '../../components/ui';
import { minor } from '../../utils/format';

export function CustomerForm({ value, onClose }: { value: Row; onClose: () => void }) {
  const { act } = useStore();
  return (
    <Modal title={`${value.id ? 'Edit' : 'New'} customer`} onClose={onClose}>
      <Form
        onSubmit={async (f) => {
          await act(
            'save_customer',
            {
              ...Object.fromEntries(f),
              id: value.id || '',
              credit_limit: minor(String(f.get('credit_limit'))),
            },
            'Customer saved'
          );
          onClose();
        }}
      >
        <div className="modal-body">
          <Field label="Name">
            <input name="name" required defaultValue={value.name} autoFocus />
          </Field>
          <div className="form-grid">
            <Field label="Phone">
              <input name="phone" defaultValue={value.phone} />
            </Field>
            <Field label="Email">
              <input type="email" name="email" defaultValue={value.email} />
            </Field>
          </div>
          <Field label="Address">
            <textarea name="address" defaultValue={value.address} />
          </Field>
          <Field label="Tax registration number">
            <input name="tax_number" defaultValue={value.tax_number} />
          </Field>
          <Field label="Credit limit">
            <input
              type="number"
              name="credit_limit"
              min="0"
              step="0.01"
              defaultValue={(value.credit_limit || 0) / 100}
              required
            />
          </Field>
        </div>
        <footer>
          <button type="button" className="button" onClick={onClose}>
            Cancel
          </button>
          <Submit />
        </footer>
      </Form>
    </Modal>
  );
}

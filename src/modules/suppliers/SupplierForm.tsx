import { useStore } from '../../context/StoreContext';
import type { Row } from '../../services/api';
import { Modal, Field, Form, Submit } from '../../components/ui';

export function SupplierForm({ value, onClose }: { value: Row; onClose: () => void }) {
  const { act } = useStore();
  return (
    <Modal title={`${value.id ? 'Edit' : 'New'} supplier`} onClose={onClose}>
      <Form
        onSubmit={async (f) => {
          await act(
            'save_supplier',
            {
              ...Object.fromEntries(f),
              id: value.id || '',
            },
            'Supplier saved'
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

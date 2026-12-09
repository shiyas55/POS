import { useState } from 'react';
import { ScanBarcode } from 'lucide-react';
import { useStore } from '../../context/StoreContext';
import type { Row } from '../../services/api';
import { Modal, Field, Form, Submit } from '../../components/ui';
import { minor, quantity, makeEAN13 } from '../../utils/format';

export function ProductForm({
  value,
  onClose,
  onSaved,
}: {
  value: Row;
  onClose: () => void;
  onSaved?: (savedProductId: string, formSnapshot: Row) => void;
}) {
  const { data, act } = useStore();
  const [tab, setTab] = useState('Details');
  const [barcode, setBarcode] = useState(value.barcode || '');
  const [image, setImage] = useState(value.image || '');
  const [useDefaultQty, setUseDefaultQty] = useState(
    value.default_quantity === undefined ? true : Number(value.default_quantity) > 0
  );
  const [form, setForm] = useState<Row>({
    ...value,
    name: value.name || '',
    sku: value.sku || `SKU-${Date.now().toString().slice(-6)}`,
    unit: value.unit || 'pcs',
    category_id: value.category_id || '',
    description: value.description || '',
    comments: value.comments || '',
    price: (value.price || 0) / 100,
    cost: (value.cost || 0) / 100,
    tax: (value.tax_bp || 0) / 100,
    stock: (value.stock || 0) / 1000,
    min_stock: (value.min_stock || 0) / 1000,
    default_quantity: (value.default_quantity || 1000) / 1000,
    age_restriction: value.age_restriction || 0,
    brand: value.brand || '',
    supplier_id: value.supplier_id || '',
    color: value.color || '#219dd3',
    active: value.active === undefined ? true : !!value.active,
    service: !!value.service,
  });

  const input = (key: string, type = 'text', extra: Row = {}) => (
    <input
      name={key}
      type={type}
      value={form[key]}
      onChange={(e) => setForm({ ...form, [key]: e.target.value })}
      {...extra}
    />
  );

  return (
    <Modal title={value.id ? 'Edit product' : 'New product'} onClose={onClose} wide>
      <Form
        onSubmit={async () => {
          const payload = {
            ...form,
            barcode,
            image,
            price: minor(form.price),
            cost: minor(form.cost),
            tax_bp: minor(form.tax),
            stock: quantity(form.stock),
            min_stock: quantity(form.min_stock),
            default_quantity: useDefaultQty ? quantity(form.default_quantity || '1') : 1000,
            age_restriction: Math.max(0, Math.min(120, Math.round(Number(form.age_restriction || 0)))),
          };
          const res = await act('save_product', payload, 'Product saved');
          if (onSaved) onSaved(res.id, payload);
          onClose();
        }}
      >
        <div className="tabs">
          {['Details', 'Price & tax', 'Stock & supplier', 'Comments', 'Image & colour'].map(
            (t) => (
              <button
                type="button"
                className={tab === t ? 'active' : ''}
                onClick={() => setTab(t)}
                key={t}
              >
                {t}
              </button>
            )
          )}
        </div>
        <div className="modal-body product-form">
          <div hidden={tab !== 'Details'}>
            <Field label="Product name *">{input('name', 'text', { required: true, maxLength: 255 })}</Field>
            <div className="form-grid">
              <Field label="Code (SKU) *">{input('sku', 'text', { required: true, maxLength: 100 })}</Field>
              <Field label="Unit of measurement *">{input('unit', 'text', { required: true })}</Field>
            </div>
            <Field label="Barcode">
              <div className="input-action">
                <input
                  value={barcode}
                  onChange={(e) => setBarcode(e.target.value)}
                  maxLength={100}
                />
                <button
                  type="button"
                  className="button"
                  onClick={() => setBarcode(makeEAN13())}
                >
                  <ScanBarcode size={16} />
                  Generate
                </button>
              </div>
            </Field>
            <div className="form-grid">
              <Field label="Group">
                <select
                  value={form.category_id}
                  onChange={(e) => setForm({ ...form, category_id: e.target.value })}
                >
                  <option value="">Uncategorised</option>
                  {data!.categories.map((c: Row) => (
                    <option value={c.id} key={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Supplier">
                <select
                  value={form.supplier_id}
                  onChange={(e) => setForm({ ...form, supplier_id: e.target.value })}
                >
                  <option value="">No preferred supplier</option>
                  {data!.suppliers.map((s: Row) => (
                    <option value={s.id} key={s.id}>
                      {s.name}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Age restriction (years)" hint="0 means no age restriction">
                {input('age_restriction', 'number', { min: 0, max: 120, step: 1 })}
              </Field>
            </div>
            <label className="toggle-field">
              <input
                type="checkbox"
                checked={form.active}
                onChange={(e) => setForm({ ...form, active: e.target.checked })}
              />
              <span />
              Active product
            </label>
            <label className="toggle-field">
              <input
                type="checkbox"
                checked={useDefaultQty}
                onChange={(e) => setUseDefaultQty(e.target.checked)}
              />
              <span />
              Default quantity ({form.default_quantity || 1} {form.unit})
            </label>
            {useDefaultQty && (
              <Field label="Quantity added per scan">
                {input('default_quantity', 'number', { min: 0.001, step: '0.001' })}
              </Field>
            )}
            <label className="toggle-field">
              <input
                type="checkbox"
                checked={form.service}
                onChange={(e) => setForm({ ...form, service: e.target.checked })}
              />
              <span />
              Service (does not use stock)
            </label>
            <Field label="Description">
              <textarea
                value={form.description}
                onChange={(e) => setForm({ ...form, description: e.target.value })}
              />
            </Field>
          </div>

          <div hidden={tab !== 'Price & tax'}>
            <div className="form-grid">
              <Field label="Purchase cost (before tax)">
                {input('cost', 'number', { required: true, min: 0, step: '0.01' })}
              </Field>
              <Field label="Selling price (including tax)">
                {input('price', 'number', { required: true, min: 0, step: '0.01' })}
              </Field>
            </div>
            <Field label="Tax rate (%)">
              {input('tax', 'number', { required: true, min: 0, max: 100, step: '0.01' })}
            </Field>
            <div className="info-box">
              Tax mode follows your Store Settings ({data!.settings.tax_mode || 'inclusive'}). The
              receipt separates taxable value and tax after discounts. Purchase costs exclude tax.
            </div>
          </div>

          <div hidden={tab !== 'Stock & supplier'}>
            <div className="form-grid">
              <Field
                label={value.id ? 'Current stock' : 'Opening stock'}
                hint={value.id ? 'Use Inventory or Bulk Stock to adjust stock with an audit trail.' : undefined}
              >
                {input('stock', 'number', { readOnly: !!value.id, min: 0, step: '0.001' })}
              </Field>
              <Field label="Low-stock threshold">
                {input('min_stock', 'number', { min: 0, step: '0.001' })}
              </Field>
            </div>
            <Field label="Brand">
              <input
                name="brand"
                list="brand-list"
                value={form.brand}
                onChange={(e) => setForm({ ...form, brand: e.target.value })}
              />
              <datalist id="brand-list">
                {(data!.brands || []).map((b: Row) => (
                  <option key={b.id} value={b.name} />
                ))}
              </datalist>
            </Field>
            <Field label="Supplier">
              <select
                value={form.supplier_id}
                onChange={(e) => setForm({ ...form, supplier_id: e.target.value })}
              >
                <option value="">No preferred supplier</option>
                {data!.suppliers.map((s: Row) => (
                  <option value={s.id} key={s.id}>
                    {s.name}
                  </option>
                ))}
              </select>
            </Field>
          </div>

          <div hidden={tab !== 'Comments'}>
            <Field
              label="Internal / cashier comments"
              hint="Visible to staff when editing or reviewing this product."
            >
              <textarea
                rows={5}
                value={form.comments}
                onChange={(e) => setForm({ ...form, comments: e.target.value })}
                placeholder="Handling notes, shelf location, or supplier remarks…"
              />
            </Field>
          </div>

          <div hidden={tab !== 'Image & colour'}>
            <Field label="Product tile colour">
              <input
                type="color"
                value={form.color}
                onChange={(e) => setForm({ ...form, color: e.target.value })}
              />
            </Field>
            <Field label="Product image (PNG or JPEG, up to 1 MB)">
              <input
                type="file"
                accept="image/png,image/jpeg"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (!f) return;
                  if (f.size > 1_000_000) {
                    e.target.setCustomValidity('Select an image smaller than 1 MB');
                    e.target.reportValidity();
                    return;
                  }
                  e.target.setCustomValidity('');
                  const r = new FileReader();
                  r.onload = () => setImage(String(r.result));
                  r.readAsDataURL(f);
                }}
              />
            </Field>
            {image && (
              <>
                <img className="product-image-preview" src={image} alt="Product preview" />
                <button className="text-button" type="button" onClick={() => setImage('')}>
                  Remove image
                </button>
              </>
            )}
          </div>
        </div>
        <footer>
          <button className="button" type="button" onClick={onClose}>
            Cancel
          </button>
          <Submit>Save product</Submit>
        </footer>
      </Form>
    </Modal>
  );
}

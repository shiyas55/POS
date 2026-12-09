import { useState, useRef } from 'react';
import {
  Plus,
  Download,
  Upload,
  Pencil,
  Archive,
  Trash2,
  ScanBarcode,
  Package,
  Tags,
  Boxes,
  Layers,
} from 'lucide-react';
import Papa from 'papaparse';
import { useNavigate } from 'react-router-dom';
import { useStore } from '../context/StoreContext';
import type { Row } from '../services/api';
import { Page, SearchBox, Empty, Badge, Confirm } from '../components/ui';
import { money, qty, minor, quantity, exportCSV, hasPermission } from '../utils/format';
import { ProductForm } from '../modules/products/ProductForm';
import { BulkStockDialog } from '../modules/products/BulkStockDialog';

export default function Products() {
  const { data, act, notify } = useStore();
  const nav = useNavigate();
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('');
  const [brand, setBrand] = useState('');
  const [archived, setArchived] = useState(false);
  const [edit, setEdit] = useState<Row | null>(null);
  const [archive, setArchive] = useState<Row | null>(null);
  const [del, setDel] = useState<Row | null>(null);
  const [bulk, setBulk] = useState(false);
  const file = useRef<HTMLInputElement>(null);

  const canAdd = hasPermission(data!.user, 'add_products');
  const canEdit = hasPermission(data!.user, 'edit_products');
  const canDelete = hasPermission(data!.user, 'delete_products');
  const canInventory = hasPermission(data!.user, 'inventory');

  const products = data!.products.filter(
    (p: Row) =>
      (archived || p.active) &&
      (!category || p.category_id === category) &&
      (!brand || p.brand === brand) &&
      [p.name, p.sku, p.barcode, p.brand].join(' ').toLowerCase().includes(search.toLowerCase())
  );

  async function importFile(f: File) {
    try {
      const text = await f.text();
      const r = Papa.parse<Row>(text, { header: true, skipEmptyLines: 'greedy' });
      if (r.errors.length) throw new Error(r.errors[0].message);
      const rows = r.data.map((p) => ({
        ...p,
        price: minor(p.price),
        cost: minor(p.cost || '0'),
        tax_bp: minor(p.tax || '0'),
        stock: quantity(p.stock || '0'),
        min_stock: quantity(p.min_stock || '0'),
        unit: p.unit || 'pcs',
        active: true,
        service: p.service === 'true',
        color: p.color || '#219dd3',
        category_id: data!.categories.find((c: Row) => c.name === p.category)?.id || '',
      }));
      await act('import_products', { rows }, `${rows.length} products imported`);
    } catch (e) {
      notify(String(e), true);
    }
  }

  return (
    <Page
      title="Products"
      subtitle="Manage your catalogue, prices and product details."
      actions={
        <>
          <button
            className="button"
            onClick={() =>
              exportCSV(
                'products',
                products.map((p: Row) => ({
                  name: p.name,
                  sku: p.sku,
                  barcode: p.barcode || '',
                  category: p.category || '',
                  price: (p.price / 100).toFixed(2),
                  cost: ((p.cost || 0) / 100).toFixed(2),
                  tax: p.tax_bp / 100,
                  stock: p.stock / 1000,
                  min_stock: p.min_stock / 1000,
                  unit: p.unit,
                  description: p.description,
                  brand: p.brand,
                  service: !!p.service,
                }))
              )
            }
          >
            <Download size={16} />
            Export
          </button>
          {canInventory && (
            <button className="button" onClick={() => setBulk(true)}>
              <Layers size={16} />
              Bulk stock
            </button>
          )}
          {canAdd && (
            <>
              <button className="button" onClick={() => file.current?.click()}>
                <Upload size={16} />
                Import CSV
              </button>
              <button className="button primary" onClick={() => setEdit({})}>
                <Plus size={17} />
                New product
              </button>
              <input
                hidden
                ref={file}
                type="file"
                accept=".csv"
                onChange={(e) => {
                  if (e.target.files?.[0]) importFile(e.target.files[0]);
                  e.target.value = '';
                }}
              />
            </>
          )}
        </>
      }
    >
      <div className="summary-strip">
        <div>
          <Package size={21} />
          <span>
            Active products
            <b>{data!.products.filter((p: Row) => p.active).length}</b>
          </span>
        </div>
        <div>
          <Tags size={21} />
          <span>
            Product groups
            <b>{data!.categories.length}</b>
          </span>
        </div>
        <div>
          <Boxes size={21} />
          <span>
            Low-stock products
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
          <SearchBox
            value={search}
            onChange={setSearch}
            placeholder="Search name, SKU or barcode…"
          />
          <select value={category} onChange={(e) => setCategory(e.target.value)}>
            <option value="">All categories</option>
            {data!.categories.map((c: Row) => (
              <option value={c.id} key={c.id}>
                {c.name}
              </option>
            ))}
          </select>
          <select value={brand} onChange={(e) => setBrand(e.target.value)}>
            <option value="">All brands</option>
            {(data!.brands || []).map((b: Row) => (
              <option value={b.name} key={b.id}>
                {b.name}
              </option>
            ))}
          </select>
          <label className="check">
            <input
              type="checkbox"
              checked={archived}
              onChange={(e) => setArchived(e.target.checked)}
            />
            Show archived
          </label>
          <span className="muted">{products.length} products</span>
        </div>

        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                <th>Product</th>
                <th>SKU / Barcode</th>
                <th>Category</th>
                <th>Unit</th>
                <th className="num">Selling price</th>
                <th className="num">Tax</th>
                <th className="num">In stock</th>
                <th>Status</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {products.map((p: Row) => (
                <tr key={p.id}>
                  <td>
                    <div className="table-product">
                      <div
                        className="product-initial"
                        style={{ color: p.color, background: `${p.color}19` }}
                      >
                        {p.image ? <img src={p.image} alt="" /> : <Package size={20} />}
                      </div>
                      <div>
                        <b>{p.name}</b>
                        <small>{p.brand || p.description || '—'}</small>
                      </div>
                    </div>
                  </td>
                  <td>
                    <b className="mono">{p.sku}</b>
                    <small className="mono">{p.barcode || 'No barcode'}</small>
                  </td>
                  <td>
                    {p.category || 'Uncategorised'}
                    {p.supplier_id && (
                      <small>
                        {data!.suppliers.find((s: Row) => s.id === p.supplier_id)?.name || ''}
                      </small>
                    )}
                  </td>
                  <td>{p.unit}</td>
                  <td className="num strong">
                    {money(p.price, data!.settings.currency_symbol)}
                  </td>
                  <td className="num">{p.tax_bp / 100}%</td>
                  <td className={`num ${p.stock <= p.min_stock ? 'text-warning' : ''}`}>
                    {p.service ? 'Service' : qty(p.stock)}
                  </td>
                  <td>
                    <Badge tone={p.active ? 'green' : 'gray'}>
                      {p.active ? 'Active' : 'Archived'}
                    </Badge>
                  </td>
                  <td>
                    <div className="row-actions">
                      <button
                        title="Print labels"
                        onClick={() => nav(`/barcodes?product=${p.id}`)}
                      >
                        <ScanBarcode size={16} />
                      </button>
                      {canEdit && (
                        <button title={`Edit ${p.name}`} onClick={() => setEdit(p)}>
                          <Pencil size={16} />
                        </button>
                      )}
                      {canDelete && p.active === 1 && (
                        <button title={`Archive ${p.name}`} onClick={() => setArchive(p)}>
                          <Archive size={16} />
                        </button>
                      )}
                      {canDelete && (
                        <button title={`Delete ${p.name}`} onClick={() => setDel(p)}>
                          <Trash2 size={16} />
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {!products.length && (
          <Empty
            title="Your product catalogue starts here"
            text="Add a product, import a CSV, or load the optional demo catalogue in Settings."
            action={
              canAdd ? (
                <button className="button primary" onClick={() => setEdit({})}>
                  <Plus size={16} />
                  Add product
                </button>
              ) : undefined
            }
          />
        )}

        <div className="table-footer">
          {products.length} records · Tax mode: {data!.settings.tax_mode || 'inclusive'}
          <span>Double-check SKU and barcode before saving.</span>
        </div>
      </section>

      {edit && <ProductForm value={edit} onClose={() => setEdit(null)} />}
      {bulk && <BulkStockDialog onClose={() => setBulk(false)} />}
      {archive && (
        <Confirm
          title="Archive product"
          text={`Archive “${archive.name}”? Historical sales and stock records will be preserved.`}
          onConfirm={() => act('archive_product', { id: archive.id }, 'Product archived')}
          onClose={() => setArchive(null)}
        />
      )}
      {del && (
        <Confirm
          title="Delete product"
          text={`Permanently delete “${del.name}”? Products with existing sales, purchases, or stock movements cannot be deleted and should be archived.`}
          danger
          onConfirm={() => act('delete_product', { id: del.id }, 'Product deleted')}
          onClose={() => setDel(null)}
        />
      )}
    </Page>
  );
}

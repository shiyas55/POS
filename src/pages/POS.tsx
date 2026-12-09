import { useState, useRef, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Search,
  Plus,
  X,
  ShoppingBasket,
  Percent,
  MessageSquare,
  Archive,
  Save,
  Undo2,
  Lock,
  Trash2,
  MoreHorizontal,
  Monitor,
  Hand,
  Minus,
  ArrowRight,
  Maximize,
  Keyboard,
  ArrowLeftRight,
  Wallet,
} from 'lucide-react';
import { useStore } from '../context/StoreContext';
import { api, type Row } from '../services/api';
import { qty, quantity, minor, hasPermission } from '../utils/format';
import { Modal, Field, Form, Submit, Empty, Confirm } from '../components/ui';
import { useKeyboardShortcuts } from '../hooks/useKeyboardShortcuts';
import { BarcodeInput } from '../modules/pos/BarcodeInput';
import { ShoppingCart } from '../modules/pos/ShoppingCart';
import { ProductGrid } from '../modules/pos/ProductGrid';
import { ManagerOverrideDialog } from '../modules/pos/ManagerOverrideDialog';
import Payment from '../modules/Payment';
import Receipt from '../modules/Receipt';

type Dialog = 'quantity' | 'discount' | 'comment' | 'hold' | 'held' | 'void' | 'line' | '';

export default function POS() {
  const { data, act, notify, logout } = useStore();
  const navigate = useNavigate();
  const symbol = data!.settings.currency_symbol;
  const user = data!.user;
  const taxMode = (data!.settings.tax_mode || 'inclusive') as 'inclusive' | 'exclusive';
  const defaultDiscountBp = Number(data!.settings.default_discount_bp || 0);

  const empty = () => ({
    items: [] as Row[],
    discount_bp: defaultDiscountBp,
    customer_id: '',
    note: '',
    held_id: '',
    request_id: crypto.randomUUID(),
  });

  const key = `pos-cart-${user.id}`;
  const [cart, setCart] = useState<Row>(() => {
    try {
      return JSON.parse(localStorage.getItem(key) || 'null') || empty();
    } catch {
      return empty();
    }
  });
  const [selected, setSelected] = useState('');
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('');
  const [layout, setLayout] = useState(data!.settings.layout || 'desktop');
  const [dialog, setDialog] = useState<Dialog>('');
  const [payment, setPayment] = useState('');
  const [receipt, setReceipt] = useState<Row | null>(null);
  const [mode, setMode] = useState('all');
  const [overrideTokens, setOverrideTokens] = useState<Record<string, string>>({});
  const [overrideRequest, setOverrideRequest] = useState<{
    permission: string;
    label: string;
    next: () => void;
  } | null>(null);

  const searchRef = useRef<HTMLInputElement>(null);
  const products = data!.products.filter((p: Row) => p.active);
  const matches = products.filter(
    (p: Row) =>
      (!category || p.category_id === category) &&
      (!search ||
        (mode === 'barcode'
          ? p.barcode
          : mode === 'sku'
          ? p.sku
          : mode === 'name'
          ? p.name
          : [p.name, p.sku, p.barcode].join(' ')
        )
          ?.toLowerCase()
          .includes(search.toLowerCase()))
  );
  const selectedItem = cart.items.find((i: Row) => i.product_id === selected);

  useEffect(() => {
    localStorage.setItem(key, JSON.stringify(cart));
  }, [cart, key]);

  function add(p: Row) {
    const defaultQty = p.default_quantity > 0 ? p.default_quantity : 1000;
    if (p.age_restriction > 0) {
      notify(`Age check required: ${p.name} (${p.age_restriction}+ years)`);
    }
    setCart((c: Row) => ({
      ...c,
      items: c.items.some((i: Row) => i.product_id === p.id)
        ? c.items.map((i: Row) =>
            i.product_id === p.id ? { ...i, quantity: i.quantity + defaultQty } : i
          )
        : [
            ...c.items,
            {
              product_id: p.id,
              name: p.name,
              sku: p.sku,
              barcode: p.barcode,
              price: p.price,
              tax_bp: p.tax_bp,
              quantity: defaultQty,
              discount_bp: 0,
              unit: p.unit,
            },
          ],
    }));
    setSelected(p.id);
    setSearch('');
    searchRef.current?.focus();
  }

  function change(q: number) {
    if (!selectedItem) {
      notify('Select a cart item first', true);
      return;
    }
    if (q <= 0) {
      remove();
      return;
    }
    setCart((c: Row) => ({
      ...c,
      items: c.items.map((i: Row) => (i.product_id === selected ? { ...i, quantity: q } : i)),
    }));
  }

  function remove() {
    if (!selected) return;
    setCart((c: Row) => ({
      ...c,
      items: c.items.filter((i: Row) => i.product_id !== selected),
    }));
    setSelected('');
  }

  function reset() {
    setCart(empty());
    setSelected('');
    setSearch('');
    setOverrideTokens({});
  }

  function pay(method = 'Cash') {
    if (!cart.items.length) {
      notify('Add a product before taking payment', true);
      return;
    }
    setPayment(method);
  }

  function requirePerm(permission: string, label: string, next: () => void) {
    if (hasPermission(user, permission) || overrideTokens[permission]) {
      next();
    } else {
      setOverrideRequest({ permission, label, next });
    }
  }

  async function openCashDrawer() {
    if (!data!.settings.receipt_printer) {
      notify('Configure a receipt printer in Settings to open the cash drawer', true);
      return;
    }
    try {
      await api('open_drawer', { printer: data!.settings.receipt_printer });
      notify('Cash drawer pulse sent');
    } catch (e) {
      notify(String(e), true);
    }
  }

  function handleTransfer() {
    if (cart.items.length) {
      setDialog('hold');
    } else {
      setDialog('held');
    }
  }

  useKeyboardShortcuts(!payment && !dialog && !receipt && !overrideRequest, {
    F3: (e) => {
      e.preventDefault();
      searchRef.current?.focus();
    },
    F10: (e) => {
      e.preventDefault();
      pay('Cash');
    },
    F12: (e) => {
      e.preventDefault();
      pay('Cash');
    },
    F9: (e) => {
      e.preventDefault();
      setDialog('hold');
    },
    F7: (e) => {
      e.preventDefault();
      handleTransfer();
    },
    F4: (e) => {
      e.preventDefault();
      if (selectedItem) setDialog('quantity');
    },
    F2: (e) => {
      e.preventDefault();
      requirePerm('apply_discounts', 'Apply invoice discount', () => setDialog('discount'));
    },
    F8: (e) => {
      e.preventDefault();
      cart.items.length ? setDialog('void') : reset();
    },
    Delete: (e) => {
      e.preventDefault();
      remove();
    },
  });

  async function hold(f: FormData) {
    await act('hold', { ...cart, name: f.get('name') }, 'Sale held');
    reset();
    setDialog('');
  }

  async function resume(id: string) {
    if (cart.items.length) {
      notify('Hold or clear the current sale before resuming another', true);
      return;
    }
    try {
      const r = await api('resume', { id });
      setCart({ ...r.cart, held_id: r.id });
      setDialog('');
    } catch (e) {
      notify(String(e), true);
    }
  }

  const canDiscount = hasPermission(user, 'apply_discounts') || !!overrideTokens.apply_discounts;
  const canPrice = hasPermission(user, 'change_prices') || !!overrideTokens.change_prices;

  const Action = ({
    icon: Icon,
    label,
    shortcut,
    onClick,
    tone = '',
    wide = false,
    disabled = false,
    badge,
  }: {
    icon: any;
    label: string;
    shortcut?: string;
    onClick: () => void;
    tone?: string;
    wide?: boolean;
    disabled?: boolean;
    badge?: number;
  }) => (
    <button
      className={`action-tile ${tone} ${wide ? 'span-2' : ''}`}
      onClick={onClick}
      disabled={disabled}
    >
      <span className="shortcut">{shortcut}</span>
      {!!badge && <span className="tile-badge">{badge}</span>}
      <Icon strokeWidth={1.7} />
      <span>{label}</span>
    </button>
  );

  return (
    <div className="pos-page">
      <div className="pos-topbar">
        <BarcodeInput
          searchRef={searchRef}
          search={search}
          onSearchChange={setSearch}
          mode={mode}
          onModeChange={setMode}
          products={products}
          matches={matches}
          suffix={data!.settings.scanner_suffix}
          symbol={symbol}
          onAdd={add}
          onNotify={notify}
        />
        <div className="layout-switch">
          <button
            className={layout === 'desktop' ? 'active' : ''}
            onClick={() => setLayout('desktop')}
          >
            <Monitor size={16} />
            <span>Desktop</span>
          </button>
          <button
            className={layout === 'touch' ? 'active' : ''}
            onClick={() => setLayout('touch')}
          >
            <Hand size={16} />
            <span>Touch</span>
          </button>
        </div>
        <button
          className="icon-button"
          title="Full screen"
          onClick={() => {
            if (document.fullscreenElement) {
              document.exitFullscreen().catch(() => {});
            } else {
              document.documentElement
                .requestFullscreen()
                .catch(() => notify('Use your operating system full-screen shortcut'));
            }
          }}
        >
          <Maximize size={17} />
        </button>
      </div>

      <div className={`pos-workspace ${layout}`}>
        <ShoppingCart
          cart={cart}
          selected={selected}
          onSelect={setSelected}
          onEditLine={() => setDialog('line')}
          onCustomerChange={(customer_id) => setCart({ ...cart, customer_id })}
          onOpenHeld={() => setDialog('held')}
          onEditComment={() => setDialog('comment')}
          onGoProducts={() => navigate('/products')}
          customers={data!.customers}
          heldCount={data!.held_sales.length}
          hasProducts={products.length > 0}
          currency={data!.settings.currency}
          symbol={symbol}
          taxMode={taxMode}
        />

        <section className="actions-pane">
          {layout === 'touch' ? (
            <ProductGrid
              categories={data!.categories}
              activeCategory={category}
              onCategoryChange={setCategory}
              products={matches}
              symbol={symbol}
              onSelect={add}
            />
          ) : (
            <>
              <div className="action-grid top-actions">
                <Action icon={X} label="Delete" onClick={remove} tone="red" disabled={!selectedItem} />
                <Action
                  icon={Search}
                  label="Search"
                  shortcut="F3"
                  onClick={() => searchRef.current?.focus()}
                />
                <Action
                  icon={ShoppingBasket}
                  label="Quantity"
                  shortcut="F4"
                  onClick={() => {
                    if (selectedItem) setDialog('quantity');
                    else notify('Select a cart item first', true);
                  }}
                />
                <Action
                  icon={Plus}
                  label="New sale"
                  shortcut="F8"
                  onClick={() => (cart.items.length ? setDialog('void') : reset())}
                />
              </div>
              <div className="quick-payments">
                {['Cash', 'Card', 'UPI', 'Other'].map((m, i) => (
                  <button key={m} onClick={() => pay(m)} className={i === 0 ? 'cash' : ''}>
                    {i === 0 && <small>F12</small>}
                    {m}
                  </button>
                ))}
              </div>
              <div className="pos-watermark">
                <div className="brand-mark watermark">
                  p<span />
                </div>
                <span>
                  offline<span>pos</span>
                </span>
                <small>BUILT FOR YOUR BUSINESS</small>
              </div>
            </>
          )}

          <div className="action-grid lower-actions">
            <Action
              icon={Percent}
              label="Discount"
              shortcut="F2"
              onClick={() =>
                requirePerm('apply_discounts', 'Apply invoice discount', () =>
                  setDialog('discount')
                )
              }
            />
            <Action icon={MessageSquare} label="Comment" onClick={() => setDialog('comment')} />
            <Action
              icon={Wallet}
              label="Cash drawer"
              onClick={openCashDrawer}
            />
            <Action
              icon={Archive}
              label="Held sales"
              badge={data!.held_sales.length}
              onClick={() => setDialog('held')}
            />
            <Action
              icon={Save}
              label="Save sale"
              shortcut="F9"
              onClick={() =>
                cart.items.length
                  ? setDialog('hold')
                  : notify('Add products before holding a sale', true)
              }
            />
            <Action icon={Undo2} label="Refund" onClick={() => navigate('/sales')} />
            <button className="action-tile payment span-2" onClick={() => pay()}>
              <span className="payment-key">F10</span>
              <span>
                Payment
                <ArrowRight size={18} />
              </span>
            </button>
            <Action icon={Lock} label="Lock" onClick={logout} />
            <Action
              icon={ArrowLeftRight}
              label="Transfer"
              shortcut="F7"
              onClick={handleTransfer}
            />
            <Action
              icon={Trash2}
              label="Void order"
              tone="red"
              onClick={() => setDialog('void')}
              disabled={!cart.items.length}
            />
            <Action
              icon={MoreHorizontal}
              label="Manage"
              onClick={() =>
                navigate(hasPermission(user, 'view_reports') ? '/dashboard' : '/products')
              }
            />
          </div>
        </section>
      </div>

      <div className="pos-shortcuts">
        <span>
          <Keyboard size={14} />
          Keyboard ready
        </span>
        <span>
          <kbd>F3</kbd>Search
        </span>
        <span>
          <kbd>F4</kbd>Quantity
        </span>
        <span>
          <kbd>F7</kbd>Transfer
        </span>
        <span>
          <kbd>F9</kbd>Hold sale
        </span>
        <span>
          <kbd>F10</kbd>Payment
        </span>
        <span className="shortcut-right">
          {taxMode === 'exclusive' ? 'Tax added at checkout' : 'Prices include tax'}
        </span>
      </div>

      {dialog === 'void' && (
        <Confirm
          title="Void current order"
          text="Clear all items from this unfinished sale? Completed sales are preserved."
          danger
          onConfirm={async () => {
            if (cart.held_id) {
              await act('discard_hold', { id: cart.held_id }, 'Held sale removed');
            }
            reset();
          }}
          onClose={() => setDialog('')}
        />
      )}

      {['quantity', 'discount', 'comment', 'hold', 'line'].includes(dialog) && (
        <Modal
          title={
            {
              quantity: 'Change quantity',
              discount: 'Invoice discount',
              comment: 'Sale comment',
              hold: 'Hold sale',
              line: 'Edit sale item',
            }[dialog as 'quantity'] || 'Edit'
          }
          onClose={() => setDialog('')}
        >
          <Form
            onSubmit={async (f) => {
              if (dialog === 'hold') return hold(f);
              if (dialog === 'quantity') {
                change(quantity(String(f.get('quantity'))));
              }
              if (dialog === 'discount') {
                setCart({ ...cart, discount_bp: minor(String(f.get('discount'))) });
              }
              if (dialog === 'comment') {
                setCart({ ...cart, note: f.get('note') });
              }
              if (dialog === 'line') {
                setCart({
                  ...cart,
                  items: cart.items.map((i: Row) =>
                    i.product_id === selected
                      ? {
                          ...i,
                          quantity: quantity(String(f.get('quantity'))),
                          price: minor(String(f.get('price'))),
                          discount_bp: minor(String(f.get('discount'))),
                        }
                      : i
                  ),
                });
              }
              setDialog('');
            }}
          >
            <div className="modal-body">
              {(dialog === 'quantity' || dialog === 'line') && (
                <Field label="Quantity">
                  <input
                    name="quantity"
                    type="number"
                    min="0.001"
                    max="1000000"
                    step="0.001"
                    required
                    autoFocus
                    defaultValue={selectedItem?.quantity / 1000}
                  />
                </Field>
              )}
              {dialog === 'line' && (
                <>
                  <Field label="Unit price">
                    <div className="input-action">
                      <input
                        name="price"
                        type="number"
                        min="0"
                        step="0.01"
                        required
                        defaultValue={selectedItem?.price / 100}
                        readOnly={!canPrice}
                      />
                      {!canPrice && (
                        <button
                          type="button"
                          className="button"
                          onClick={() =>
                            setOverrideRequest({
                              permission: 'change_prices',
                              label: 'Change unit price',
                              next: () => {},
                            })
                          }
                        >
                          Authorize
                        </button>
                      )}
                    </div>
                  </Field>
                  <Field label="Item discount (%)">
                    <div className="input-action">
                      <input
                        name="discount"
                        type="number"
                        min="0"
                        max="100"
                        step="0.01"
                        defaultValue={selectedItem?.discount_bp / 100}
                        readOnly={!canDiscount}
                        required
                      />
                      {!canDiscount && (
                        <button
                          type="button"
                          className="button"
                          onClick={() =>
                            setOverrideRequest({
                              permission: 'apply_discounts',
                              label: 'Apply item discount',
                              next: () => {},
                            })
                          }
                        >
                          Authorize
                        </button>
                      )}
                    </div>
                  </Field>
                </>
              )}
              {dialog === 'discount' && (
                <Field label="Invoice discount (%)">
                  <input
                    name="discount"
                    type="number"
                    step="0.01"
                    min="0"
                    max="100"
                    defaultValue={cart.discount_bp / 100}
                    required
                    autoFocus
                  />
                </Field>
              )}
              {dialog === 'comment' && (
                <Field label="Comment printed on receipt">
                  <textarea
                    name="note"
                    defaultValue={cart.note}
                    maxLength={1000}
                    autoFocus
                  />
                </Field>
              )}
              {dialog === 'hold' && (
                <Field label="Name this sale">
                  <input
                    name="name"
                    placeholder="Customer name, table or order"
                    required
                    maxLength={255}
                    autoFocus
                  />
                </Field>
              )}
            </div>
            <footer>
              <button className="button" type="button" onClick={() => setDialog('')}>
                Cancel
              </button>
              <Submit />
            </footer>
          </Form>
        </Modal>
      )}

      {dialog === 'held' && (
        <Modal title="Held sales" onClose={() => setDialog('')}>
          <div className="modal-body">
            {!data!.held_sales.length ? (
              <Empty
                title="No held sales"
                text="Save a current sale with F9 to return to it later."
              />
            ) : (
              data!.held_sales.map((h: Row) => (
                <button className="held-row" key={h.id} onClick={() => resume(h.id)}>
                  <Archive size={20} />
                  <b>{h.name}</b>
                  <span>
                    {new Date(h.created_at).toLocaleTimeString('en-IN', {
                      hour: '2-digit',
                      minute: '2-digit',
                    })}
                  </span>
                  <ArrowRight size={18} />
                </button>
              ))
            )}
          </div>
        </Modal>
      )}

      {overrideRequest && (
        <ManagerOverrideDialog
          permission={overrideRequest.permission}
          actionLabel={overrideRequest.label}
          onAuthorized={(tok, by) => {
            setOverrideTokens((prev) => ({ ...prev, [overrideRequest.permission]: tok }));
            notify(`Authorized by ${by}`);
            const fn = overrideRequest.next;
            setOverrideRequest(null);
            fn();
          }}
          onClose={() => setOverrideRequest(null)}
        />
      )}

      {payment && (
        <Payment
          cart={cart}
          initialMethod={payment}
          overrideToken={
            overrideTokens.apply_discounts || overrideTokens.change_prices || ''
          }
          onClose={() => setPayment('')}
          onComplete={(v) => {
            setPayment('');
            reset();
            setReceipt(v);
          }}
        />
      )}

      {receipt && <Receipt completed detail={receipt} onClose={() => setReceipt(null)} />}
    </div>
  );
}

import { useState } from 'react';
import {
  Banknote,
  CreditCard,
  Smartphone,
  Landmark,
  Gift,
  CircleEllipsis,
  Plus,
  Trash2,
  Check,
  X,
  ArrowRight,
  Wallet,
  Layers,
  Percent,
} from 'lucide-react';
import { useStore } from '../context/StoreContext';
import type { Row } from '../services/api';
import { money, minor, qty, totals, hasPermission } from '../utils/format';

const methods = [
  ['Cash', Banknote],
  ['Card', CreditCard],
  ['UPI', Smartphone],
  ['Bank transfer', Landmark],
  ['Gift Card', Gift],
  ['Other', CircleEllipsis],
  ['Credit', Wallet],
] as const;

export default function Payment({
  cart,
  initialMethod = 'Cash',
  overrideToken = '',
  onClose,
  onComplete,
}: {
  cart: Row;
  initialMethod?: string;
  overrideToken?: string;
  onClose: () => void;
  onComplete: (v: Row) => void;
}) {
  const { data, act, busy, notify } = useStore();
  const taxMode = (data!.settings.tax_mode || 'inclusive') as 'inclusive' | 'exclusive';
  const [discountBp, setDiscountBp] = useState<number>(cart.discount_bp || 0);
  const [rounded, setRounded] = useState(false);
  const [editingDiscount, setEditingDiscount] = useState(false);

  const rawSum = totals(cart.items, discountBp, taxMode);
  const roundedTotal = Math.round(rawSum.total / 100) * 100;
  const roundingDelta = rounded ? Math.max(-100, Math.min(100, roundedTotal - rawSum.total)) : 0;
  const payableTotal = Math.max(0, rawSum.total + roundingDelta);

  const symbol = data!.settings.currency_symbol;
  const [payments, setPayments] = useState([
    { method: initialMethod, amount: (payableTotal / 100).toFixed(2) },
  ]);
  const [active, setActive] = useState(0);
  const [customer, setCustomer] = useState(cart.customer_id || '');
  const [request] = useState(() => cart.request_id || crypto.randomUUID());

  const paid = payments.reduce(
    (n, p) => n + (Number.isFinite(Number(p.amount)) ? Math.round(Number(p.amount) * 100) : 0),
    0
  );
  const cash = payments
    .filter((p) => p.method === 'Cash')
    .reduce((n, p) => n + Math.round(Number(p.amount) * 100), 0);

  function change(amount: string) {
    setPayments((p) => p.map((x, i) => (i === active ? { ...x, amount } : x)));
  }

  function toggleRound() {
    const nextRounded = !rounded;
    const nextDelta = nextRounded
      ? Math.max(-100, Math.min(100, roundedTotal - rawSum.total))
      : 0;
    const nextTotal = Math.max(0, rawSum.total + nextDelta);
    setRounded(nextRounded);
    if (payments.length === 1) {
      setPayments([{ ...payments[0], amount: (nextTotal / 100).toFixed(2) }]);
    }
  }

  async function complete() {
    if (busy) return;
    try {
      const result = await act(
        'checkout',
        {
          ...cart,
          discount_bp: discountBp,
          rounding: roundingDelta,
          override_token: overrideToken || undefined,
          customer_id: customer,
          payments: payments.map((p) => ({ ...p, amount: minor(p.amount) })),
          request_id: request,
        },
        'Sale completed and stock updated'
      );
      onComplete(result);
    } catch (e) {
      notify(e instanceof Error ? e.message : String(e), true);
    }
  }

  const canDiscount = hasPermission(data!.user, 'apply_discounts') || !!overrideToken;

  return (
    <div className="checkout-backdrop" role="dialog" aria-modal="true" aria-label="Payment">
      <div className="checkout">
        <header>
          <div>
            <span className="eyebrow">COMPLETE SALE</span>
            <h1>Payment</h1>
          </div>
          <div className="checkout-header-actions">
            <button
              type="button"
              className={`button ${editingDiscount ? 'primary' : ''}`}
              disabled={!canDiscount}
              onClick={() => setEditingDiscount(!editingDiscount)}
            >
              <Percent size={15} />
              Discount
            </button>
            <button
              type="button"
              className={`button ${rounded ? 'primary' : ''}`}
              onClick={toggleRound}
            >
              <Layers size={15} />
              Rounds
            </button>
            <button className="icon-button" onClick={onClose} aria-label="Close payment">
              <X />
            </button>
          </div>
        </header>

        <div className="checkout-body">
          <aside className="checkout-items">
            <h3>
              Order summary <span>{cart.items.length} items</span>
            </h3>
            {cart.items.map((i: Row) => (
              <div key={i.product_id}>
                <b>{i.name}</b>
                <span>
                  {qty(i.quantity)} × {money(i.price, symbol)}
                </span>
                <strong>{money(totals([i], discountBp, taxMode).total, symbol)}</strong>
              </div>
            ))}
            <label className="field">
              <span>Customer</span>
              <select value={customer} onChange={(e) => setCustomer(e.target.value)}>
                <option value="">Walk-in customer</option>
                {data!.customers.map((c: Row) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </label>
            {editingDiscount && (
              <label className="field">
                <span>Invoice discount (%)</span>
                <input
                  type="number"
                  min="0"
                  max="100"
                  step="0.01"
                  value={discountBp / 100}
                  onChange={(e) => {
                    const v = Math.max(0, Math.min(100, Number(e.target.value) || 0));
                    const bp = Math.round(v * 100);
                    setDiscountBp(bp);
                    const nextSum = totals(cart.items, bp, taxMode);
                    if (payments.length === 1) {
                      setPayments([{ ...payments[0], amount: (nextSum.total / 100).toFixed(2) }]);
                    }
                  }}
                />
              </label>
            )}
            <div className="checkout-notice">
              {taxMode === 'exclusive'
                ? 'Tax is added to unit prices.'
                : 'Prices include applicable tax.'}
              <br />
              {taxMode === 'exclusive' ? 'Added tax' : 'Included tax'}:{' '}
              {money(rawSum.tax, symbol)}
              {roundingDelta !== 0 && (
                <>
                  <br />
                  Rounding adjustment: {roundingDelta > 0 ? '+' : ''}
                  {money(roundingDelta, symbol)}
                </>
              )}
            </div>
          </aside>

          <div className="checkout-main">
            <div className="payment-amount">
              <span>Total amount</span>
              <strong>{money(payableTotal, symbol)}</strong>
            </div>

            <div className="payment-methods">
              {methods.map(([method, Icon]) => (
                <button
                  key={method}
                  className={payments[active]?.method === method ? 'selected' : ''}
                  onClick={() =>
                    setPayments((p) => p.map((x, i) => (i === active ? { ...x, method } : x)))
                  }
                >
                  <Icon size={22} />
                  {method}
                </button>
              ))}
            </div>

            <div className="payment-lines">
              {payments.map((p, i) => (
                <div key={i} className={i === active ? 'active' : ''}>
                  <label>
                    <span>{p.method} payment</span>
                    <input
                      aria-label={`${p.method} amount ${i + 1}`}
                      type="number"
                      min="0"
                      step="0.01"
                      value={p.amount}
                      onFocus={() => setActive(i)}
                      onChange={(e) =>
                        setPayments((a) =>
                          a.map((x, j) => (i === j ? { ...x, amount: e.target.value } : x))
                        )
                      }
                    />
                  </label>
                  {payments.length > 1 && (
                    <button
                      className="icon-button"
                      aria-label="Remove payment"
                      onClick={() => {
                        setPayments((p) => p.filter((_, j) => j !== i));
                        setActive(0);
                      }}
                    >
                      <Trash2 size={18} />
                    </button>
                  )}
                </div>
              ))}
            </div>

            <button
              className="text-button"
              onClick={() => {
                setActive(payments.length);
                setPayments((p) => [
                  ...p,
                  { method: 'Card', amount: (Math.max(0, payableTotal - paid) / 100).toFixed(2) },
                ]);
              }}
              disabled={payments.length >= 10}
            >
              <Plus size={16} />
              Split payment
            </button>

            <div className="payment-bottom">
              <div className="keypad">
                {['7', '8', '9', '4', '5', '6', '1', '2', '3', 'C', '0', '.'].map((n) => (
                  <button
                    key={n}
                    onClick={() =>
                      change(
                        n === 'C'
                          ? ''
                          : n === '.' && payments[active].amount.includes('.')
                          ? payments[active].amount
                          : payments[active].amount + n
                      )
                    }
                  >
                    {n}
                  </button>
                ))}
              </div>
              <div className="payment-totals">
                <div>
                  <span>Total paid</span>
                  <b>{money(paid, symbol)}</b>
                </div>
                <div className={paid < payableTotal ? 'text-danger' : 'text-success'}>
                  <span>{paid < payableTotal ? 'Remaining' : 'Change to return'}</span>
                  <strong>{money(Math.abs(payableTotal - paid), symbol)}</strong>
                </div>
                <button
                  className="button"
                  onClick={() =>
                    change(
                      (
                        Math.max(
                          0,
                          payableTotal - (paid - Math.round(Number(payments[active].amount) * 100))
                        ) / 100
                      ).toFixed(2)
                    )
                  }
                >
                  <Check size={16} />
                  Exact amount
                </button>
                <button
                  className="button success complete-payment"
                  disabled={
                    busy ||
                    paid < payableTotal ||
                    paid - payableTotal > cash ||
                    payments.some((p) => !p.amount || Number(p.amount) < 0)
                  }
                  onClick={complete}
                >
                  {busy ? 'Saving sale…' : 'Complete payment'}
                  <ArrowRight size={20} />
                </button>
                <small>Stock updates after payment is saved.</small>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

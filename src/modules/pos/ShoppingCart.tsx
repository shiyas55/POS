import {
  Plus,
  ShoppingBasket,
  Archive,
  ChevronDown,
  ScanBarcode,
  ArrowRight,
  UserRound,
  MessageSquare,
} from 'lucide-react';
import type { Row } from '../../services/api';
import { money, qty, totals } from '../../utils/format';

export function ShoppingCart({
  cart,
  selected,
  onSelect,
  onEditLine,
  onCustomerChange,
  onOpenHeld,
  onEditComment,
  onGoProducts,
  customers,
  heldCount,
  hasProducts,
  currency,
  symbol,
  taxMode,
}: {
  cart: Row;
  selected: string;
  onSelect: (id: string) => void;
  onEditLine: (id: string) => void;
  onCustomerChange: (id: string) => void;
  onOpenHeld: () => void;
  onEditComment: () => void;
  onGoProducts: () => void;
  customers: Row[];
  heldCount: number;
  hasProducts: boolean;
  currency: string;
  symbol: string;
  taxMode: 'inclusive' | 'exclusive';
}) {
  const sum = totals(cart.items, cart.discount_bp, taxMode);

  return (
    <section className="cart-pane">
      <div className="cart-caption">
        <span>
          Current sale <b>{cart.held_id ? 'RESUMED' : 'NEW'}</b>
        </span>
        <button onClick={onOpenHeld}>
          <Archive size={14} />
          {heldCount} held sales
          <ChevronDown size={14} />
        </button>
      </div>
      <div className="cart-table">
        <table>
          <thead>
            <tr>
              <th>Product name</th>
              <th>Quantity</th>
              <th>Price</th>
              <th>Amount</th>
            </tr>
          </thead>
          <tbody>
            {cart.items.map((i: Row) => (
              <tr
                key={i.product_id}
                className={i.product_id === selected ? 'selected' : ''}
                onClick={() => onSelect(i.product_id)}
                onDoubleClick={() => {
                  onSelect(i.product_id);
                  onEditLine(i.product_id);
                }}
              >
                <td>
                  <Plus size={17} />
                  <div>
                    <b>{i.name}</b>
                    <small>
                      SKU: {i.sku}
                      {i.discount_bp > 0 ? ` · ${i.discount_bp / 100}% discount` : ''}
                    </small>
                  </div>
                </td>
                <td>{qty(i.quantity)}</td>
                <td>{money(i.price, '')}</td>
                <td>{money(totals([i], cart.discount_bp, taxMode).total, '')}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {!cart.items.length && (
          <div className="cart-empty">
            <div className="empty-cart-icon">
              <ShoppingBasket size={40} strokeWidth={1.2} />
              <span>+</span>
            </div>
            <h2>Ready for your next sale</h2>
            <p>
              Scan a barcode or search for a product
              <br />
              to start adding items.
            </p>
            <div className="scanner-tip">
              <ScanBarcode size={17} />
              Your barcode scanner is ready
            </div>
            {!hasProducts && (
              <button className="button primary" onClick={onGoProducts}>
                Add your first product
                <ArrowRight size={16} />
              </button>
            )}
          </div>
        )}
      </div>
      <div className="cart-bottom">
        <div className="cart-customer">
          <UserRound size={17} />
          <select
            aria-label="Sale customer"
            value={cart.customer_id}
            onChange={(e) => onCustomerChange(e.target.value)}
          >
            <option value="">Walk-in customer</option>
            {customers.map((c: Row) => (
              <option value={c.id} key={c.id}>
                {c.name}
              </option>
            ))}
          </select>
          <span>
            {cart.items.length} lines ·{' '}
            {qty(cart.items.reduce((n: number, i: Row) => n + i.quantity, 0))} items
          </span>
        </div>
        <div className="totals-area">
          <div className="sale-note">
            <MessageSquare size={16} />
            <span>{cart.note || 'No note added to this sale'}</span>
            <button onClick={onEditComment}>Edit</button>
          </div>
          <dl>
            <div>
              <dt>Subtotal</dt>
              <dd>{money(sum.net, symbol)}</dd>
            </div>
            <div>
              <dt>
                Tax <span>({taxMode === 'exclusive' ? 'added' : 'included'})</span>
              </dt>
              <dd>{money(sum.tax, symbol)}</dd>
            </div>
            {sum.discount > 0 && (
              <div>
                <dt>Discount</dt>
                <dd className="text-success">−{money(sum.discount, symbol)}</dd>
              </div>
            )}
            <div className="grand-total">
              <dt>Total</dt>
              <dd>
                <small>{currency}</small>
                {money(sum.total, '')}
              </dd>
            </div>
          </dl>
        </div>
      </div>
    </section>
  );
}

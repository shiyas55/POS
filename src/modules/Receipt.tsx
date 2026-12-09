import { Printer, CheckCircle2 } from 'lucide-react';
import { Modal } from '../components/ui';
import { useStore } from '../context/StoreContext';
import { api, type Row } from '../services/api';
import { money, qty, date } from '../utils/format';

export default function Receipt({
  detail,
  onClose,
  completed = false,
}: {
  detail: Row;
  onClose: () => void;
  completed?: boolean;
}) {
  const { data, notify } = useStore();
  const s = data!.settings;
  const sale = detail.sale;

  async function direct() {
    try {
      const lines = [
        s.business_name,
        s.shop_id ? `Shop ID: ${s.shop_id}` : '',
        s.business_tagline || '',
        s.address,
        s.phone,
        s.tax_number,
        `${sale.invoice}  ${date(sale.created_at, true)}`,
        '--------------------------------',
        ...detail.items.map(
          (i: Row) =>
            `${i.name}\n${qty(i.quantity)} x ${(i.price / 100).toFixed(2)}  ${(
              i.total / 100
            ).toFixed(2)}`
        ),
        '--------------------------------',
        `TOTAL: ${s.currency} ${(sale.total / 100).toFixed(2)}`,
        `Tax included: ${(sale.tax / 100).toFixed(2)}`,
        s.receipt_footer,
      ]
        .filter(Boolean)
        .join('\n');
      await api('print_raw', {
        printer: s.receipt_printer,
        protocol: 'ESC/POS',
        text: lines,
        drawer: s.cash_drawer,
      });
      notify('Receipt sent to printer');
    } catch (e) {
      notify(String(e), true);
    }
  }

  return (
    <Modal title={completed ? 'Sale completed' : 'Receipt preview'} onClose={onClose}>
      {completed && (
        <div className="payment-success">
          <CheckCircle2 size={24} />
          <div>
            <b>Payment recorded</b>
            <span>Change to return: {money(sale.change_due, s.currency_symbol)}</span>
          </div>
        </div>
      )}
      <div className="receipt-wrap">
        <div className="receipt-paper print-area" style={{ width: `${s.receipt_width}mm` }}>
          {s.business_logo && (
            <img className="receipt-logo" src={s.business_logo} alt={s.business_name} />
          )}
          <h2>{s.business_name}</h2>
          {s.business_tagline && <p>{s.business_tagline}</p>}
          <p>
            {s.shop_id && (
              <>
                Shop ID: {s.shop_id}
                <br />
              </>
            )}
            {s.address}
            {s.address && <br />}
            {s.phone}
            {s.tax_number && (
              <>
                <br />
                Tax ID: {s.tax_number}
              </>
            )}
          </p>
          <div className="receipt-rule" />
          <div className="receipt-meta">
            <span>{sale.invoice}</span>
            <span>{date(sale.created_at, true)}</span>
            <span>Cashier: {sale.cashier}</span>
            <span>Customer: {sale.customer_name || 'Walk-in customer'}</span>
          </div>
          <div className="receipt-rule" />
          {detail.items.map((i: Row) => (
            <div className="receipt-item" key={i.id}>
              <b>{i.name}</b>
              <div>
                <span>
                  {qty(i.quantity)} × {money(i.price, s.currency_symbol)}
                </span>
                <span>{money(i.total, s.currency_symbol)}</span>
              </div>
              {i.refunded_qty > 0 && <small>Returned: {qty(i.refunded_qty)}</small>}
            </div>
          ))}
          <div className="receipt-rule" />
          <div className="receipt-row">
            <span>Subtotal before tax</span>
            <span>{money(sale.total - sale.tax, s.currency_symbol)}</span>
          </div>
          <div className="receipt-row">
            <span>Included tax</span>
            <span>{money(sale.tax, s.currency_symbol)}</span>
          </div>
          {sale.discount > 0 && (
            <div className="receipt-row">
              <span>Discount</span>
              <span>{money(sale.discount, s.currency_symbol)}</span>
            </div>
          )}
          <div className="receipt-row total">
            <b>TOTAL</b>
            <b>{money(sale.total, s.currency_symbol)}</b>
          </div>
          {detail.payments.map((p: Row) => (
            <div className="receipt-row" key={p.id}>
              <span>{p.method}</span>
              <span>{money(p.amount, s.currency_symbol)}</span>
            </div>
          ))}
          {sale.refunded > 0 && (
            <div className="receipt-row">
              <span>Refunded</span>
              <span>{money(sale.refunded, s.currency_symbol)}</span>
            </div>
          )}
          {sale.note && <p>{sale.note}</p>}
          <div className="receipt-rule" />
          <p>{s.receipt_footer}</p>
        </div>
      </div>
      <footer>
        <button className="button" onClick={onClose}>
          Close
        </button>
        {s.receipt_printer && (
          <button className="button" onClick={direct}>
            Thermal print
          </button>
        )}
        <button className="button primary" onClick={() => window.print()}>
          <Printer size={16} />
          Print / Save PDF
        </button>
      </footer>
    </Modal>
  );
}

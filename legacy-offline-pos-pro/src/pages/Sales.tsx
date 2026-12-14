import { useState, useEffect } from 'react';
import { Printer, Download, Undo2, Eye, Search, Ban } from 'lucide-react';
import { Page, SearchBox, Badge, Empty, Field } from '../components/ui';
import { useStore } from '../context/StoreContext';
import { api, type Row } from '../services/api';
import { money, qty, date, exportCSV, hasPermission } from '../utils/format';
import { ManagerOverrideDialog } from '../modules/pos/ManagerOverrideDialog';
import { RefundDialog } from '../modules/sales/RefundDialog';
import { VoidSaleDialog } from '../modules/sales/VoidSaleDialog';
import Receipt from '../modules/Receipt';

export default function Sales({ receipts = false }: { receipts?: boolean }) {
  const { data, notify } = useStore();
  const [search, setSearch] = useState('');
  const [start, setStart] = useState('');
  const [end, setEnd] = useState('');
  const [status, setStatus] = useState('');
  const [selected, setSelected] = useState('');
  const [detail, setDetail] = useState<Row | null>(null);
  const [receipt, setReceipt] = useState(false);
  const [refund, setRefund] = useState(false);
  const [voiding, setVoiding] = useState(false);
  const [overrideToken, setOverrideToken] = useState('');
  const [overrideReq, setOverrideReq] = useState<{
    permission: string;
    label: string;
    action: 'refund' | 'void';
  } | null>(null);

  const symbol = data!.settings.currency_symbol;
  const user = data!.user;
  const canRefund = hasPermission(user, 'refund_sales');
  const canVoid = hasPermission(user, 'void_sales');

  const rows = data!.sales.filter(
    (s: Row) =>
      [s.invoice, s.customer_name, s.cashier]
        .join(' ')
        .toLowerCase()
        .includes(search.toLowerCase()) &&
      (!start || s.created_at.slice(0, 10) >= start) &&
      (!end || s.created_at.slice(0, 10) <= end) &&
      (!status || s.status === status)
  );

  useEffect(() => {
    let canceled = false;
    if (!selected) {
      setDetail(null);
      return;
    }
    api('sale_detail', { id: selected })
      .then((d) => {
        if (!canceled) setDetail(d);
      })
      .catch((e) => notify(String(e), true));
    return () => {
      canceled = true;
    };
  }, [selected, data, notify]);

  function openRefund() {
    if (canRefund) {
      setOverrideToken('');
      setRefund(true);
    } else {
      setOverrideReq({
        permission: 'refund_sales',
        label: 'Return / refund items',
        action: 'refund',
      });
    }
  }

  function openVoid() {
    if (canVoid) {
      setOverrideToken('');
      setVoiding(true);
    } else {
      setOverrideReq({
        permission: 'void_sales',
        label: 'Void completed sale',
        action: 'void',
      });
    }
  }

  return (
    <Page
      title={receipts ? 'Receipts' : 'Sales & returns'}
      subtitle={
        receipts
          ? 'Find a completed sale and print a receipt or save it as PDF.'
          : 'A complete record of sales, payments, voids and item returns.'
      }
      actions={
        <>
          <button className="button" disabled={!detail} onClick={() => setReceipt(true)}>
            <Printer size={16} />
            Print / Preview
          </button>
          <button
            className="button"
            onClick={() =>
              exportCSV(
                'sales',
                rows.map((s: Row) => ({
                  invoice: s.invoice,
                  date: s.created_at,
                  customer: s.customer_name || 'Walk-in',
                  cashier: s.cashier,
                  total: s.total / 100,
                  tax: s.tax / 100,
                  discount: s.discount / 100,
                  paid: s.paid / 100,
                  refunded: s.refunded / 100,
                  status: s.status,
                }))
              )
            }
          >
            <Download size={16} />
            Export
          </button>
          <button
            className="button"
            disabled={!detail || ['refunded', 'voided'].includes(detail.sale.status)}
            onClick={openRefund}
          >
            <Undo2 size={16} />
            Return items
          </button>
          <button
            className="button"
            disabled={
              !detail ||
              detail.sale.status === 'voided' ||
              detail.sale.refunded > 0
            }
            onClick={openVoid}
          >
            <Ban size={16} />
            Void sale
          </button>
        </>
      }
    >
      <section className="panel">
        <div className="filter-grid">
          <SearchBox
            value={search}
            onChange={setSearch}
            placeholder="Invoice, customer or cashier…"
          />
          <Field label="From">
            <input type="date" value={start} onChange={(e) => setStart(e.target.value)} />
          </Field>
          <Field label="To">
            <input type="date" value={end} onChange={(e) => setEnd(e.target.value)} />
          </Field>
          <Field label="Payment status">
            <select value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="">All transactions</option>
              {['paid', 'unpaid', 'partially refunded', 'refunded', 'voided'].map((s) => (
                <option key={s}>{s}</option>
              ))}
            </select>
          </Field>
          <button
            className="button"
            onClick={() => {
              setSearch('');
              setStart('');
              setEnd('');
              setStatus('');
            }}
          >
            Clear
          </button>
        </div>

        <div className="section-label">Documents ({rows.length})</div>

        <div className="table-scroll sales-scroll">
          <table className="data-table">
            <thead>
              <tr>
                <th>Invoice number</th>
                <th>Date & time</th>
                <th>Customer</th>
                <th>Cashier</th>
                <th>Status</th>
                <th className="num">Discount</th>
                <th className="num">Tax</th>
                <th className="num">Total</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {rows.map((s: Row) => (
                <tr
                  key={s.id}
                  onClick={() => setSelected(s.id)}
                  className={selected === s.id ? 'selected' : ''}
                >
                  <td className="mono">
                    <b>{s.invoice}</b>
                  </td>
                  <td>{date(s.created_at, true)}</td>
                  <td>{s.customer_name || 'Walk-in customer'}</td>
                  <td>{s.cashier}</td>
                  <td>
                    <Badge
                      tone={
                        s.status === 'paid'
                          ? 'green'
                          : s.status === 'unpaid'
                          ? 'orange'
                          : s.status === 'voided'
                          ? 'gray'
                          : 'blue'
                      }
                    >
                      {s.status}
                    </Badge>
                  </td>
                  <td className="num">{money(s.discount, symbol)}</td>
                  <td className="num">{money(s.tax, symbol)}</td>
                  <td className="num strong">{money(s.total, symbol)}</td>
                  <td>
                    <button
                      className="icon-button"
                      title="View invoice"
                      onClick={() => setSelected(s.id)}
                    >
                      <Eye size={16} />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {!rows.length && (
          <Empty
            title="No sales in this view"
            text="Completed transactions appear here automatically."
          />
        )}

        <div className="table-footer">
          {rows.length} documents
          <span>
            Total:{' '}
            {money(
              rows
                .filter((s: Row) => s.status !== 'voided')
                .reduce((n: number, s: Row) => n + s.total - s.refunded, 0),
              symbol
            )}{' '}
            after returns
          </span>
        </div>
      </section>

      <section className="panel document-lines">
        <div className="panel-title">
          <h3>{detail ? `${detail.sale.invoice} · Document items` : 'Document items'}</h3>
          {detail && (
            <span>
              {detail.payments.map((p: Row) => p.method).join(' + ')} · {detail.items.length} lines
            </span>
          )}
        </div>
        {detail ? (
          <div className="table-scroll">
            <table className="data-table">
              <thead>
                <tr>
                  <th>SKU</th>
                  <th>Product</th>
                  <th className="num">Quantity</th>
                  <th className="num">Unit price</th>
                  <th className="num">Tax</th>
                  <th className="num">Total</th>
                  <th className="num">Returned</th>
                </tr>
              </thead>
              <tbody>
                {detail.items.map((i: Row) => (
                  <tr key={i.id}>
                    <td>{i.sku}</td>
                    <td>{i.name}</td>
                    <td className="num">{qty(i.quantity)}</td>
                    <td className="num">{money(i.price, symbol)}</td>
                    <td className="num">{money(i.tax, symbol)}</td>
                    <td className="num">{money(i.total, symbol)}</td>
                    <td className="num">{qty(i.refunded_qty)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {(detail.sale.note || detail.sale.void_reason) && (
              <p className="document-note">
                {detail.sale.void_reason ? `Voided: ${detail.sale.void_reason}` : detail.sale.note}
              </p>
            )}
          </div>
        ) : (
          <div className="select-hint">
            <Search size={20} />
            Select a document to view its items.
          </div>
        )}
      </section>

      {receipt && detail && <Receipt detail={detail} onClose={() => setReceipt(false)} />}
      {refund && detail && (
        <RefundDialog
          detail={detail}
          overrideToken={overrideToken}
          onClose={() => {
            setRefund(false);
            setOverrideToken('');
          }}
        />
      )}
      {voiding && detail && (
        <VoidSaleDialog
          detail={detail}
          overrideToken={overrideToken}
          onClose={() => {
            setVoiding(false);
            setOverrideToken('');
          }}
        />
      )}
      {overrideReq && (
        <ManagerOverrideDialog
          permission={overrideReq.permission}
          actionLabel={overrideReq.label}
          onAuthorized={(tok, by) => {
            setOverrideToken(tok);
            notify(`Authorized by ${by}`);
            const action = overrideReq.action;
            setOverrideReq(null);
            if (action === 'refund') setRefund(true);
            else setVoiding(true);
          }}
          onClose={() => setOverrideReq(null)}
        />
      )}
    </Page>
  );
}

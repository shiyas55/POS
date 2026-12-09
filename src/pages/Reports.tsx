import { useState } from 'react';
import { Download, Printer, CalendarDays } from 'lucide-react';
import { Page, Field } from '../components/ui';
import { useStore } from '../context/StoreContext';
import type { Row } from '../services/api';
import { money, exportCSV, date } from '../utils/format';
import { reportData, period, isoWeekStart } from '../utils/reports';

const REPORT_TYPES = [
  'Sales summary',
  'Daily sales',
  'Weekly sales',
  'Monthly sales',
  'Annual sales',
  'By product',
  'By category',
  'By cashier',
  'Profit report',
  'Tax',
  'Payments',
  'Purchases',
  'Inventory',
  'Low stock',
  'Expenses',
] as const;

export default function Reports() {
  const { data } = useStore();
  const [range, setRange] = useState(period());
  const [type, setType] = useState<string>('Sales summary');
  const r = reportData(data!, range.start, range.end);
  const symbol = data!.settings.currency_symbol;

  let rows: Row[] = [];
  if (type === 'Sales summary') {
    rows = [
      { Metric: 'Gross sales', Amount: r.gross / 100 },
      { Metric: 'Returns', Amount: r.returned / 100 },
      { Metric: 'Net sales (including tax)', Amount: r.total / 100 },
      { Metric: 'Included tax', Amount: r.tax / 100 },
      { Metric: 'Revenue before tax', Amount: r.net / 100 },
      { Metric: 'Cost of goods sold', Amount: r.cost / 100 },
      { Metric: 'Operating expenses', Amount: r.expenseTotal / 100 },
      { Metric: 'Estimated profit', Amount: r.profit / 100 },
    ];
  } else if (type === 'Profit report') {
    rows = r.products.map((p: Row) => {
      const revenue = p.sales - p.tax;
      const profit = revenue - p.cost;
      const margin = revenue > 0 ? Math.round((profit / revenue) * 10000) / 100 : 0;
      return {
        Product: p.name,
        Quantity: p.quantity / 1000,
        'Revenue (excl. tax)': revenue / 100,
        'Cost of goods': p.cost / 100,
        'Gross profit': profit / 100,
        'Margin %': margin,
      };
    });
  } else if (['By product', 'By category', 'By cashier'].includes(type)) {
    rows = r[
      type === 'By product' ? 'products' : type === 'By category' ? 'categories' : 'cashiers'
    ].map((p: Row) => ({
      Name: p.name,
      Quantity: p.quantity / 1000,
      'Net sales': p.sales / 100,
      Tax: p.tax / 100,
      'Cost of goods': p.cost / 100,
      'Gross profit': (p.sales - p.tax - p.cost) / 100,
    }));
  } else if (type === 'Payments') {
    rows = r.payments.map((p) => ({ Method: p.name, Amount: p.amount / 100 }));
  } else if (type === 'Tax') {
    rows = [
      ...new Set(
        r.lines
          .map((l: Row) => l.tax_bp)
          .concat(
            r.returns.map(
              (x: Row) =>
                data!.sale_items.find((l: Row) => l.id === x.sale_item_id)?.tax_bp || 0
            )
          )
      ),
    ].map((rate: any) => ({
      Rate: `${rate / 100}%`,
      'Taxable value':
        (r.lines
          .filter((l: Row) => l.tax_bp === rate)
          .reduce((n: number, l: Row) => n + l.net, 0) -
          r.returns
            .filter(
              (x: Row) =>
                data!.sale_items.find((l: Row) => l.id === x.sale_item_id)?.tax_bp === rate
            )
            .reduce((n: number, l: Row) => n + (l.net || 0), 0)) /
        100,
      Tax:
        (r.lines
          .filter((l: Row) => l.tax_bp === rate)
          .reduce((n: number, l: Row) => n + l.tax, 0) -
          r.returns
            .filter(
              (x: Row) =>
                data!.sale_items.find((l: Row) => l.id === x.sale_item_id)?.tax_bp === rate
            )
            .reduce((n: number, l: Row) => n + (l.tax || 0), 0)) /
        100,
    }));
  } else if (type === 'Expenses') {
    rows = r.expenses.map((e: Row) => ({
      Date: e.date,
      Name: e.name,
      Category: e.category,
      Amount: e.amount / 100,
    }));
  } else if (type === 'Purchases') {
    rows = data!.purchases
      .filter(
        (p: Row) =>
          p.created_at.slice(0, 10) >= range.start && p.created_at.slice(0, 10) <= range.end
      )
      .map((p: Row) => ({
        Document: p.number,
        Date: date(p.created_at),
        Supplier: p.supplier_name,
        Total: p.total / 100,
        Paid: p.paid / 100,
      }));
  } else if (type === 'Inventory' || type === 'Low stock') {
    rows = data!.products
      .filter((p: Row) => p.active && !p.service && (type !== 'Low stock' || p.stock <= p.min_stock))
      .map((p: Row) => ({
        SKU: p.sku,
        Product: p.name,
        Stock: p.stock / 1000,
        Unit: p.unit,
        Minimum: p.min_stock / 1000,
        'Cost value': Math.round((p.stock * p.cost) / 1000) / 100,
      }));
  } else {
    const keyFor = (createdAt: string) =>
      type === 'Monthly sales'
        ? createdAt.slice(0, 7)
        : type === 'Annual sales'
        ? createdAt.slice(0, 4)
        : type === 'Weekly sales'
        ? `Week of ${isoWeekStart(createdAt)}`
        : createdAt.slice(0, 10);

    const buckets = new Map<string, Row>();
    for (const s of r.sales) {
      const d = keyFor(s.created_at);
      const old = buckets.get(d) || { Period: d, Sales: 0, Returns: 0, Transactions: 0 };
      old.Sales += s.total / 100;
      old.Transactions++;
      buckets.set(d, old);
    }
    for (const s of r.refunds) {
      const d = keyFor(s.created_at);
      const old = buckets.get(d) || { Period: d, Sales: 0, Returns: 0, Transactions: 0 };
      old.Returns += s.amount / 100;
      buckets.set(d, old);
    }
    rows = [...buckets.values()].sort((a, b) => a.Period.localeCompare(b.Period));
  }

  const headers = rows.length ? Object.keys(rows[0]) : [];

  return (
    <Page
      title="Reports"
      subtitle="Review sales, stock, tax and business performance."
      actions={
        <>
          <button
            className="button"
            onClick={() => exportCSV(`report-${type.toLowerCase().replaceAll(' ', '-')}`, rows)}
          >
            <Download size={16} />
            Export CSV
          </button>
          <button className="button primary" onClick={() => window.print()}>
            <Printer size={16} />
            Print / Save PDF
          </button>
        </>
      }
    >
      <section className="panel report-filters">
        <Field label="Report">
          <select value={type} onChange={(e) => setType(e.target.value)}>
            {REPORT_TYPES.map((t) => (
              <option key={t}>{t}</option>
            ))}
          </select>
        </Field>
        <Field label="From">
          <input
            type="date"
            value={range.start}
            max={range.end}
            onChange={(e) => setRange({ ...range, start: e.target.value })}
          />
        </Field>
        <Field label="To">
          <input
            type="date"
            value={range.end}
            min={range.start}
            onChange={(e) => setRange({ ...range, end: e.target.value })}
          />
        </Field>
        <div className="period-buttons">
          {[
            ['Today', 1],
            ['7 days', 7],
            ['30 days', 30],
            ['Year', 365],
          ].map(([label, days]) => (
            <button
              className="button"
              key={label}
              onClick={() => setRange(period(Number(days)))}
            >
              {label}
            </button>
          ))}
        </div>
      </section>

      <div className="report-summary">
        <div>
          <span>Net sales</span>
          <b>{money(r.total, symbol)}</b>
        </div>
        <div>
          <span>Included tax</span>
          <b>{money(r.tax, symbol)}</b>
        </div>
        <div>
          <span>Cost of goods</span>
          <b>{money(r.cost, symbol)}</b>
        </div>
        <div>
          <span>Estimated profit</span>
          <b className={r.profit >= 0 ? 'text-success' : 'text-danger'}>
            {money(r.profit, symbol)}
          </b>
        </div>
      </div>

      <section className="panel print-area report-paper">
        <div className="panel-title">
          <div>
            <h2>{type}</h2>
            <span>
              {data!.settings.business_name} · {range.start} to {range.end} ·{' '}
              {data!.settings.currency}
            </span>
          </div>
          <CalendarDays size={22} />
        </div>
        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                {headers.map((h) => (
                  <th key={h}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row, i) => (
                <tr key={i}>
                  {headers.map((h) => (
                    <td key={h}>
                      {typeof row[h] === 'number'
                        ? row[h].toLocaleString('en-IN', {
                            maximumFractionDigits: 3,
                            minimumFractionDigits: [
                              'Quantity',
                              'Transactions',
                              'Stock',
                              'Minimum',
                            ].includes(h)
                              ? 0
                              : 2,
                          })
                        : row[h]}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
          {!rows.length && (
            <div className="small-empty">No records for this report and period.</div>
          )}
        </div>
        <div className="report-notes">
          Sales and returns are recognised on their transaction date. Voided sales are excluded.
          Profit uses the purchase cost captured on each sale, reverses that cost for returns,
          excludes sales tax, and subtracts operating expenses.
        </div>
      </section>
    </Page>
  );
}

import { useState } from 'react';
import { Plus, Download, Wallet, CalendarDays, Tags } from 'lucide-react';
import { Page, Modal, Form, Field, Submit, Empty, SearchBox } from '../components/ui';
import { useStore } from '../context/StoreContext';
import type { Row } from '../services/api';
import { money, minor, date, today, exportCSV } from '../utils/format';
import { expenseTotals } from '../utils/reports';

export default function Expenses() {
  const { data, act } = useStore();
  const [create, setCreate] = useState(false);
  const [search, setSearch] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('');

  const symbol = data!.settings.currency_symbol;
  const rows = data!.expenses.filter(
    (e: Row) =>
      (!categoryFilter || e.category === categoryFilter) &&
      [e.name, e.category, e.description]
        .join(' ')
        .toLowerCase()
        .includes(search.toLowerCase())
  );
  const summary = expenseTotals(data!.expenses);

  return (
    <Page
      title="Expenses"
      subtitle="Keep operating costs alongside your sales and purchases."
      actions={
        <>
          <button
            className="button"
            onClick={() =>
              exportCSV(
                'expenses',
                rows.map((e: Row) => ({ ...e, amount: e.amount / 100 }))
              )
            }
          >
            <Download size={16} />
            Export
          </button>
          <button className="button primary" onClick={() => setCreate(true)}>
            <Plus size={16} />
            Record expense
          </button>
        </>
      }
    >
      <div className="summary-strip">
        <div>
          <Wallet size={21} />
          <span>
            Today&apos;s expenses
            <b>{money(summary.daily, symbol)}</b>
          </span>
        </div>
        <div>
          <CalendarDays size={21} />
          <span>
            This month
            <b>{money(summary.monthly, symbol)}</b>
          </span>
        </div>
        <div>
          <Tags size={21} />
          <span>
            Categories tracked
            <b>{summary.categories.length}</b>
          </span>
        </div>
      </div>

      {summary.categories.length > 0 && (
        <section className="panel" style={{ marginBottom: 20 }}>
          <div className="panel-title">
            <h3>Expense totals by category</h3>
            <span>All recorded periods</span>
          </div>
          <div className="horizontal-bars">
            {summary.categories.map((c) => (
              <div key={c.category}>
                <div>
                  <span>{c.category}</span>
                  <b>{money(c.total, symbol)}</b>
                </div>
                <i>
                  <span
                    style={{
                      width: `${
                        (c.total / Math.max(1, ...summary.categories.map((x) => x.total))) *
                        100
                      }%`,
                    }}
                  />
                </i>
              </div>
            ))}
          </div>
        </section>
      )}

      <section className="panel">
        <div className="table-toolbar">
          <SearchBox
            value={search}
            onChange={setSearch}
            placeholder="Search expenses…"
          />
          <select
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
          >
            <option value="">All categories</option>
            {summary.categories.map((c) => (
              <option key={c.category} value={c.category}>
                {c.category}
              </option>
            ))}
          </select>
          <span className="muted">
            Total: {money(rows.reduce((n: number, e: Row) => n + e.amount, 0), symbol)}
          </span>
        </div>
        <table className="data-table">
          <thead>
            <tr>
              <th>Expense</th>
              <th>Category</th>
              <th>Date</th>
              <th>Payment method</th>
              <th className="num">Amount</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((e: Row) => (
              <tr key={e.id}>
                <td>
                  <b>{e.name}</b>
                  <small>{e.description}</small>
                </td>
                <td>{e.category}</td>
                <td>{date(e.date)}</td>
                <td>{e.method}</td>
                <td className="num">{money(e.amount, symbol)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {!rows.length && (
          <Empty
            title="No expenses recorded"
            text="Record rent, supplies and other business expenses."
          />
        )}
      </section>

      {create && (
        <Modal title="Record expense" onClose={() => setCreate(false)}>
          <Form
            onSubmit={async (f) => {
              await act(
                'save_expense',
                {
                  ...Object.fromEntries(f),
                  amount: minor(String(f.get('amount'))),
                },
                'Expense recorded'
              );
              setCreate(false);
            }}
          >
            <div className="modal-body">
              <Field label="Expense name">
                <input name="name" required autoFocus />
              </Field>
              <div className="form-grid">
                <Field label="Category">
                  <input name="category" required list="expense-categories" />
                  <datalist id="expense-categories">
                    {['Rent', 'Utilities', 'Salaries', 'Supplies', 'Transport', 'Other'].map(
                      (c) => (
                        <option key={c}>{c}</option>
                      )
                    )}
                  </datalist>
                </Field>
                <Field label="Amount">
                  <input name="amount" type="number" min="0.01" step="0.01" required />
                </Field>
                <Field label="Date">
                  <input name="date" type="date" defaultValue={today()} required />
                </Field>
                <Field label="Payment method">
                  <select name="method">
                    {['Cash', 'Card', 'UPI', 'Bank transfer', 'Other'].map((c) => (
                      <option key={c}>{c}</option>
                    ))}
                  </select>
                </Field>
              </div>
              <Field label="Description">
                <textarea name="description" />
              </Field>
            </div>
            <footer>
              <Submit>Record expense</Submit>
            </footer>
          </Form>
        </Modal>
      )}
    </Page>
  );
}

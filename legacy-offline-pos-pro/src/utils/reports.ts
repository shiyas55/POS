import type { Row } from '../services/api';
import { today } from './format';

export function period(days = 30) {
  const d = new Date();
  d.setDate(d.getDate() - days + 1);
  const start = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(
    d.getDate()
  ).padStart(2, '0')}`;
  return { start, end: today() };
}

export function isoWeekStart(dateStr: string): string {
  const d = new Date(`${dateStr.slice(0, 10)}T00:00:00`);
  const day = d.getDay();
  const diff = day === 0 ? -6 : 1 - day;
  d.setDate(d.getDate() + diff);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(
    d.getDate()
  ).padStart(2, '0')}`;
}

export function reportData(data: Row, start: string, end: string) {
  const inside = (s: string) => {
    const day = s.slice(0, 10);
    return (!start || day >= start) && (!end || day <= end);
  };
  const sales = data.sales.filter((s: Row) => s.status !== 'voided' && inside(s.created_at));
  const refunds = data.refunds.filter((r: Row) => inside(r.created_at));
  const saleIds = new Set(sales.map((s: Row) => s.id));
  const refundIds = new Set(refunds.map((r: Row) => r.id));
  const lines = data.sale_items.filter((l: Row) => saleIds.has(l.sale_id));
  const returns = data.refund_items.filter((l: Row) => refundIds.has(l.refund_id));

  const gross = sales.reduce((n: number, s: Row) => n + s.total, 0);
  const returned = refunds.reduce((n: number, r: Row) => n + r.amount, 0);
  const tax =
    sales.reduce((n: number, s: Row) => n + s.tax, 0) -
    returns.reduce((n: number, l: Row) => n + (l.tax || 0), 0);
  const net = gross - returned - tax;
  const cost =
    lines.reduce((n: number, l: Row) => n + Math.round((l.cost * l.quantity) / 1000), 0) -
    returns.reduce((n: number, l: Row) => n + (l.cost || 0), 0);
  const expenses = data.expenses.filter((e: Row) => inside(e.date));
  const expenseTotal = expenses.reduce((n: number, e: Row) => n + e.amount, 0);

  const groups = (field: string) => {
    const map = new Map<string, Row>();
    for (const l of lines) {
      const sale = sales.find((s: Row) => s.id === l.sale_id);
      const p = data.products.find((p: Row) => p.id === l.product_id);
      const key =
        field === 'product'
          ? l.product_id
          : field === 'category'
          ? p?.category || 'Uncategorised'
          : sale.cashier;
      const label = field === 'product' ? l.name : key;
      const r = map.get(key) || { name: label, quantity: 0, sales: 0, tax: 0, cost: 0 };
      r.quantity += l.quantity;
      r.sales += l.total;
      r.tax += l.tax;
      r.cost += Math.round((l.cost * l.quantity) / 1000);
      map.set(key, r);
    }
    for (const l of returns) {
      const original = data.sale_items.find((x: Row) => x.id === l.sale_item_id);
      if (!original) continue;
      const sale = data.sales.find((s: Row) => s.id === original.sale_id);
      if (!sale || sale.status === 'voided') continue;
      const p = data.products.find((p: Row) => p.id === original.product_id);
      const key =
        field === 'product'
          ? original.product_id
          : field === 'category'
          ? p?.category || 'Uncategorised'
          : sale.cashier;
      const r = map.get(key) || {
        name: field === 'product' ? original.name : key,
        quantity: 0,
        sales: 0,
        tax: 0,
        cost: 0,
      };
      r.quantity -= l.quantity;
      r.sales -= l.amount;
      r.tax -= l.tax || 0;
      r.cost -= l.cost || 0;
      map.set(key, r);
    }
    return [...map.values()].sort((a, b) => b.sales - a.sales);
  };

  const payments = new Map<string, number>();
  for (const p of data.sale_payments.filter((p: Row) => saleIds.has(p.sale_id))) {
    payments.set(p.method, (payments.get(p.method) || 0) + p.amount);
  }
  for (const p of refunds) {
    payments.set(p.method, (payments.get(p.method) || 0) - p.amount);
  }
  for (const p of data.account_payments.filter(
    (p: Row) => p.kind === 'customers' && inside(p.created_at)
  )) {
    payments.set(p.method, (payments.get(p.method) || 0) + p.amount);
    payments.set('Credit', (payments.get('Credit') || 0) - p.amount);
  }

  return {
    sales,
    refunds,
    lines,
    returns,
    gross,
    returned,
    total: gross - returned,
    tax,
    net,
    cost,
    profit: net - cost - expenseTotal,
    expenses,
    expenseTotal,
    products: groups('product'),
    categories: groups('category'),
    cashiers: groups('cashier'),
    payments: [...payments].map(([name, amount]) => ({ name, amount })),
  };
}

export function expenseTotals(expenses: Row[]) {
  const day = today();
  const month = day.slice(0, 7);
  let daily = 0;
  let monthly = 0;
  const byCategory = new Map<string, number>();

  for (const e of expenses) {
    if (e.date === day) daily += e.amount;
    if (e.date?.startsWith(month)) monthly += e.amount;
    byCategory.set(e.category, (byCategory.get(e.category) || 0) + e.amount);
  }

  return {
    daily,
    monthly,
    categories: [...byCategory.entries()]
      .map(([category, total]) => ({ category, total }))
      .sort((a, b) => b.total - a.total),
  };
}

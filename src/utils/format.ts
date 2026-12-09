import Papa from 'papaparse';
import type { Row } from '../services/api';

export function money(value: number, symbol = '₹') {
  return `${symbol}${(value / 100).toLocaleString('en-IN', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

export function minor(value: string | number): number {
  const s = String(value).trim();
  if (!/^-?\d+(\.\d{0,2})?$/.test(s)) {
    throw new Error('Enter an amount with up to two decimal places');
  }
  const [whole, frac = ''] = s.replace('-', '').split('.');
  return (Number(whole) * 100 + Number(frac.padEnd(2, '0'))) * (s.startsWith('-') ? -1 : 1);
}

export function quantity(value: string | number): number {
  const s = String(value).trim();
  if (!/^-?\d+(\.\d{0,3})?$/.test(s)) {
    throw new Error('Quantity supports up to three decimal places');
  }
  const [a, b = ''] = s.replace('-', '').split('.');
  return (Number(a) * 1000 + Number(b.padEnd(3, '0'))) * (s.startsWith('-') ? -1 : 1);
}

export function qty(value: number) {
  return (value / 1000).toLocaleString('en-IN', { maximumFractionDigits: 3 });
}

export function date(value: string, time = false) {
  return value
    ? new Date(value).toLocaleString('en-IN', {
        day: '2-digit',
        month: 'short',
        year: 'numeric',
        ...(time ? ({ hour: '2-digit', minute: '2-digit' } as const) : {}),
      })
    : '—';
}

export function today() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(
    d.getDate()
  ).padStart(2, '0')}`;
}

export function exportCSV(name: string, rows: Row[]) {
  const csv = Papa.unparse(rows, { escapeFormulae: true });
  const url = URL.createObjectURL(new Blob(['\uFEFF', csv], { type: 'text/csv;charset=utf-8' }));
  const a = document.createElement('a');
  a.href = url;
  a.download = `${name}.csv`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function totals(items: Row[], discount = 0, taxMode: 'inclusive' | 'exclusive' = 'inclusive') {
  let total = 0;
  let tax = 0;
  let gross = 0;
  for (const i of items) {
    const g = Number((BigInt(i.price) * BigInt(i.quantity) + 500n) / 1000n);
    const d = Number((BigInt(g) * BigInt(i.discount_bp) + 5000n) / 10000n);
    const d2 = Number((BigInt(g - d) * BigInt(discount) + 5000n) / 10000n);
    const afterDisc = g - d - d2;
    if (taxMode === 'exclusive') {
      const lineTax = Number((BigInt(afterDisc) * BigInt(i.tax_bp) + 5000n) / 10000n);
      total += afterDisc + lineTax;
      tax += lineTax;
    } else {
      const net = Number(
        (BigInt(afterDisc) * 10000n + BigInt(Math.floor((10000 + i.tax_bp) / 2))) /
          BigInt(10000 + i.tax_bp)
      );
      total += afterDisc;
      tax += afterDisc - net;
    }
    gross += g;
  }
  return {
    total,
    tax,
    gross,
    discount: gross - (taxMode === 'exclusive' ? total - tax : total),
    net: total - tax,
  };
}

export function makeEAN13() {
  const base =
    '20' +
    Array.from(crypto.getRandomValues(new Uint8Array(10)), (n) => String(n % 10)).join('');
  const check =
    (10 - ([...base].reduce((s, n, i) => s + Number(n) * (i % 2 ? 3 : 1), 0) % 10)) % 10;
  return base + check;
}

export function hasPermission(user: Row | undefined | null, permission: string): boolean {
  if (!user) return false;
  if (Array.isArray(user.permissions)) {
    return user.permissions.includes(permission);
  }
  if (user.role === 'admin') return true;
  if (user.role === 'manager') {
    return !['manage_users', 'configure_settings', 'restore', 'license'].includes(permission);
  }
  if (user.role === 'technician') {
    return !['refund_sales', 'void_sales', 'purchases', 'expenses'].includes(permission);
  }
  return ['view_products', 'view_sales', 'sale', 'hold', 'customers', 'print'].includes(permission);
}

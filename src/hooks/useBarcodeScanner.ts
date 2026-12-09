import type { KeyboardEvent } from 'react';
import type { Row } from '../services/api';

export function useBarcodeScanner({
  products,
  matches,
  search,
  suffix = 'Enter',
  onAdd,
  onNotFound,
}: {
  products: Row[];
  matches: Row[];
  search: string;
  suffix?: string;
  onAdd: (product: Row) => void;
  onNotFound: (multiple: boolean) => void;
}) {
  const handleKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    const isTrigger = e.key === 'Enter' || (e.key === 'Tab' && suffix === 'Tab');
    if (!isTrigger || !search) return;
    e.preventDefault();
    const exact = products.find(
      (p) => p.barcode === search || p.sku.toLowerCase() === search.toLowerCase()
    );
    if (exact) {
      onAdd(exact);
    } else if (matches.length === 1) {
      onAdd(matches[0]);
    } else {
      onNotFound(matches.length > 1);
    }
  };

  return { handleKeyDown };
}

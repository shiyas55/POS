import type { RefObject } from 'react';
import { Search, Plus, X, ScanBarcode, Hash, Tag } from 'lucide-react';
import type { Row } from '../../services/api';
import { money, qty } from '../../utils/format';
import { useBarcodeScanner } from '../../hooks/useBarcodeScanner';

export function BarcodeInput({
  searchRef,
  search,
  onSearchChange,
  mode,
  onModeChange,
  products,
  matches,
  suffix,
  symbol,
  onAdd,
  onNotify,
}: {
  searchRef: RefObject<HTMLInputElement | null>;
  search: string;
  onSearchChange: (v: string) => void;
  mode: string;
  onModeChange: (m: string) => void;
  products: Row[];
  matches: Row[];
  suffix: string;
  symbol: string;
  onAdd: (p: Row) => void;
  onNotify: (msg: string, error?: boolean) => void;
}) {
  const { handleKeyDown } = useBarcodeScanner({
    products,
    matches,
    search,
    suffix,
    onAdd,
    onNotFound: (multiple) =>
      onNotify(multiple ? 'Select a product from the search results' : 'No matching product found', true),
  });

  const modes = [
    ['all', Plus, 'All fields'],
    ['barcode', ScanBarcode, 'Barcode'],
    ['sku', Hash, 'SKU'],
    ['name', Tag, 'Product name'],
  ] as const;

  return (
    <>
      <div className="search-modes">
        {modes.map(([value, Icon, label]) => (
          <button
            key={value}
            className={mode === value ? 'active' : ''}
            title={label}
            onClick={() => {
              onModeChange(value);
              searchRef.current?.focus();
            }}
          >
            <Icon size={20} />
          </button>
        ))}
      </div>
      <div className="pos-search">
        <Search size={20} />
        <input
          ref={searchRef}
          value={search}
          onChange={(e) => onSearchChange(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Search products by name, SKU or barcode"
          aria-label="Search products"
        />
        <kbd>F3</kbd>
        {search && (
          <button className="icon-button" onClick={() => onSearchChange('')}>
            <X size={16} />
          </button>
        )}
        {search && (
          <div className="search-results">
            {matches.length ? (
              matches.slice(0, 30).map((p) => (
                <button key={p.id} onClick={() => onAdd(p)}>
                  <div className="product-initial" style={{ borderColor: p.color }}>
                    {p.name.slice(0, 2).toUpperCase()}
                  </div>
                  <div>
                    <b>{p.name}</b>
                    <small>
                      {p.sku} · {qty(p.stock)} {p.unit} in stock
                      {p.age_restriction > 0 ? ` · ${p.age_restriction}+` : ''}
                    </small>
                  </div>
                  <strong>{money(p.price, symbol)}</strong>
                  <Plus size={18} />
                </button>
              ))
            ) : (
              <p>No products found. Try another name or barcode.</p>
            )}
          </div>
        )}
      </div>
    </>
  );
}

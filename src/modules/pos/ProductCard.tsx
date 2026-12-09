import { Package } from 'lucide-react';
import type { Row } from '../../services/api';
import { money, qty } from '../../utils/format';

export function ProductCard({
  product,
  symbol,
  onSelect,
}: {
  product: Row;
  symbol: string;
  onSelect: (p: Row) => void;
}) {
  return (
    <button
      className="product-card"
      onClick={() => onSelect(product)}
      style={{ borderTopColor: product.color }}
    >
      <span className="product-visual" style={{ color: product.color }}>
        {product.image ? (
          <img src={product.image} alt="" />
        ) : (
          <Package size={32} strokeWidth={1.2} />
        )}
      </span>
      <b>{product.name}</b>
      <strong>{money(product.price, symbol)}</strong>
      <small>
        {product.service ? 'Service' : `${qty(product.stock)} ${product.unit}`}
      </small>
    </button>
  );
}

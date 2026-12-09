import type { Row } from '../../services/api';
import { ProductCard } from './ProductCard';

export function ProductGrid({
  categories,
  activeCategory,
  onCategoryChange,
  products,
  symbol,
  onSelect,
}: {
  categories: Row[];
  activeCategory: string;
  onCategoryChange: (id: string) => void;
  products: Row[];
  symbol: string;
  onSelect: (p: Row) => void;
}) {
  return (
    <div className="touch-catalog">
      <div className="category-tabs">
        <button className={!activeCategory ? 'active' : ''} onClick={() => onCategoryChange('')}>
          All products
        </button>
        {categories.map((c) => (
          <button
            className={activeCategory === c.id ? 'active' : ''}
            onClick={() => onCategoryChange(c.id)}
            key={c.id}
          >
            {c.name}
          </button>
        ))}
      </div>
      <div className="product-grid">
        {products.map((p) => (
          <ProductCard key={p.id} product={p} symbol={symbol} onSelect={onSelect} />
        ))}
      </div>
    </div>
  );
}

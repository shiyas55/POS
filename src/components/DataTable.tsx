import type { ReactNode } from 'react';

export type Column<T> = {
  header: string;
  className?: string;
  render: (row: T) => ReactNode;
};

export function DataTable<T>({
  rows,
  columns,
  rowKey,
  selectedId,
  onSelect,
}: {
  rows: T[];
  columns: Column<T>[];
  rowKey: (row: T) => string;
  selectedId?: string;
  onSelect?: (row: T) => void;
}) {
  return (
    <table className="data-table">
      <thead>
        <tr>
          {columns.map((c, i) => (
            <th key={i} className={c.className}>
              {c.header}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => {
          const id = rowKey(row);
          return (
            <tr
              key={id}
              className={selectedId === id ? 'selected' : ''}
              onClick={onSelect ? () => onSelect(row) : undefined}
            >
              {columns.map((c, i) => (
                <td key={i} className={c.className}>
                  {c.render(row)}
                </td>
              ))}
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

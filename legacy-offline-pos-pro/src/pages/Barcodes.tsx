import { useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Printer, Minus, Plus, ZoomIn, FileText, Save, Trash2 } from 'lucide-react';
import { Page, Field, SearchBox, Empty } from '../components/ui';
import { useStore } from '../context/StoreContext';
import { api, type Row } from '../services/api';
import { money } from '../utils/format';
import { Barcode } from '../modules/Barcode';

export default function Barcodes() {
  const { data, act, notify } = useStore();
  const [params] = useSearchParams();
  const initial = params.get('product');
  const [selected, setSelected] = useState<string[]>(initial ? [initial] : []);
  const [search, setSearch] = useState('');
  const [format, setFormat] = useState('CODE128');
  const [copies, setCopies] = useState(1);
  const [width, setWidth] = useState(60);
  const [height, setHeight] = useState(40);
  const [columns, setColumns] = useState(3);
  const [colGap, setColGap] = useState(4);
  const [rowGap, setRowGap] = useState(4);
  const [marginTop, setMarginTop] = useState(6);
  const [marginRight, setMarginRight] = useState(6);
  const [marginBottom, setMarginBottom] = useState(6);
  const [marginLeft, setMarginLeft] = useState(6);
  const [font, setFont] = useState(11);
  const [barHeight, setBarHeight] = useState(40);
  const [barWidth, setBarWidth] = useState(1.4);
  const [darkness, setDarkness] = useState(Number(data!.settings.label_darkness || 8));
  const [speed, setSpeed] = useState(Number(data!.settings.label_speed || 4));
  const [paper, setPaper] = useState('A4');
  const [templateName, setTemplateName] = useState('');
  const [show, setShow] = useState({
    name: true,
    price: true,
    taxLabel: false,
    sku: true,
    business: false,
    borders: true,
  });

  const products = data!.products.filter((p: Row) => p.active);
  const chosen = products.filter((p: Row) => selected.includes(p.id));
  const labels = chosen.flatMap((p: Row) => Array.from({ length: copies }, () => p));
  const validLayout =
    columns * width + (columns - 1) * colGap + marginLeft + marginRight <= 210;

  async function direct() {
    try {
      if (format !== 'CODE128') {
        throw new Error(
          'Direct TSPL/ZPL printing uses Code 128. Use Print preview for other formats.'
        );
      }
      for (const p of chosen) {
        await api('print_raw', {
          printer: data!.settings.label_printer,
          protocol: data!.settings.label_protocol,
          name: show.name ? p.name : '',
          price: show.price ? `${data!.settings.currency} ${(p.price / 100).toFixed(2)}` : '',
          barcode: p.barcode || p.sku,
          width,
          height,
          copies,
          bar_width: Math.max(1, Math.round(barWidth)),
          bar_height: barHeight,
          darkness,
          speed,
          gap: rowGap,
        });
      }
      notify('Labels sent to printer');
    } catch (e) {
      notify(String(e), true);
    }
  }

  function applyTemplate(tpl: Row) {
    try {
      const cfg = JSON.parse(tpl.value);
      setPaper(cfg.paper || 'A4');
      setWidth(cfg.width ?? 60);
      setHeight(cfg.height ?? 40);
      setColumns(cfg.columns ?? 3);
      setColGap(cfg.colGap ?? 4);
      setRowGap(cfg.rowGap ?? 4);
      setMarginTop(cfg.marginTop ?? 6);
      setMarginRight(cfg.marginRight ?? 6);
      setMarginBottom(cfg.marginBottom ?? 6);
      setMarginLeft(cfg.marginLeft ?? 6);
      setFont(cfg.font ?? 11);
      setBarHeight(cfg.barHeight ?? 40);
      setBarWidth(cfg.barWidth ?? 1.4);
      setDarkness(cfg.darkness ?? 8);
      setSpeed(cfg.speed ?? 4);
      setFormat(cfg.format || 'CODE128');
      if (cfg.show) setShow(cfg.show);
      notify(`Loaded template “${tpl.name}”`);
    } catch {
      notify('Invalid template configuration', true);
    }
  }

  async function saveTemplate() {
    if (!templateName.trim()) {
      notify('Enter a template name first', true);
      return;
    }
    await act(
      'save_barcode_template',
      {
        name: templateName.trim(),
        config: {
          paper,
          width,
          height,
          columns,
          colGap,
          rowGap,
          marginTop,
          marginRight,
          marginBottom,
          marginLeft,
          font,
          barHeight,
          barWidth,
          darkness,
          speed,
          format,
          show,
        },
      },
      'Label template saved'
    );
    setTemplateName('');
  }

  function update(name: keyof typeof show) {
    setShow({ ...show, [name]: !show[name] });
  }

  return (
    <Page
      title="Price tags"
      subtitle="Design, preview and print product barcode labels."
      actions={
        <>
          <button
            className="button"
            disabled={!chosen.length || !data!.settings.label_printer}
            onClick={direct}
          >
            Direct thermal print
          </button>
          <button
            className="button primary"
            disabled={!labels.length || (paper === 'A4' && !validLayout)}
            onClick={() => window.print()}
          >
            <Printer size={16} />
            Print / Save PDF
          </button>
        </>
      }
    >
      <div className="label-workspace">
        <section className="label-controls">
          <h3>Saved layouts</h3>
          {(data!.barcode_templates || []).length > 0 && (
            <div className="template-list">
              {(data!.barcode_templates || []).map((t: Row) => (
                <div key={t.id} className="template-row">
                  <button
                    type="button"
                    className="text-button"
                    onClick={() => applyTemplate(t)}
                  >
                    {t.name}
                  </button>
                  <button
                    type="button"
                    className="icon-button"
                    title="Delete template"
                    onClick={() =>
                      act('delete_barcode_template', { id: t.id }, 'Template removed')
                    }
                  >
                    <Trash2 size={13} />
                  </button>
                </div>
              ))}
            </div>
          )}
          <div className="input-action" style={{ marginBottom: 12 }}>
            <input
              placeholder="Layout name…"
              value={templateName}
              onChange={(e) => setTemplateName(e.target.value)}
            />
            <button type="button" className="button" onClick={saveTemplate} title="Save layout">
              <Save size={14} />
            </button>
          </div>

          <h3>Layout</h3>
          <Field label="Paper size">
            <select value={paper} onChange={(e) => setPaper(e.target.value)}>
              <option>A4</option>
              <option>Roll</option>
            </select>
          </Field>
          <Field label="Label preset">
            <select
              value={`${width}x${height}`}
              onChange={(e) => {
                const [w, h] = e.target.value.split('x').map(Number);
                setWidth(w);
                setHeight(h);
                setColumns(
                  Math.max(1, Math.floor((210 - marginLeft - marginRight + colGap) / (w + colGap)))
                );
              }}
            >
              {[
                [38, 25],
                [50, 25],
                [50, 30],
                [60, 40],
                [100, 50],
              ].map(([w, h]) => (
                <option key={w + 'x' + h} value={`${w}x${h}`}>
                  {w} × {h} mm
                </option>
              ))}
              <option value={`${width}x${height}`}>Custom size</option>
            </select>
          </Field>
          <div className="form-grid">
            <Field label="Width (mm)">
              <input
                type="number"
                min="20"
                max="150"
                value={width}
                onChange={(e) => setWidth(Math.max(20, Math.min(150, Number(e.target.value))))}
              />
            </Field>
            <Field label="Height (mm)">
              <input
                type="number"
                min="15"
                max="150"
                value={height}
                onChange={(e) => setHeight(Math.max(15, Math.min(150, Number(e.target.value))))}
              />
            </Field>
            <Field label="Top margin">
              <input
                type="number"
                min="0"
                max="30"
                value={marginTop}
                onChange={(e) => setMarginTop(Math.max(0, Math.min(30, Number(e.target.value))))}
              />
            </Field>
            <Field label="Bottom margin">
              <input
                type="number"
                min="0"
                max="30"
                value={marginBottom}
                onChange={(e) =>
                  setMarginBottom(Math.max(0, Math.min(30, Number(e.target.value))))
                }
              />
            </Field>
            <Field label="Left margin">
              <input
                type="number"
                min="0"
                max="30"
                value={marginLeft}
                onChange={(e) =>
                  setMarginLeft(Math.max(0, Math.min(30, Number(e.target.value))))
                }
              />
            </Field>
            <Field label="Right margin">
              <input
                type="number"
                min="0"
                max="30"
                value={marginRight}
                onChange={(e) =>
                  setMarginRight(Math.max(0, Math.min(30, Number(e.target.value))))
                }
              />
            </Field>
            <Field label="Row gap (mm)">
              <input
                type="number"
                min="0"
                max="20"
                value={rowGap}
                onChange={(e) => setRowGap(Math.max(0, Math.min(20, Number(e.target.value))))}
              />
            </Field>
            <Field label="Column gap (mm)">
              <input
                type="number"
                min="0"
                max="20"
                value={colGap}
                onChange={(e) => setColGap(Math.max(0, Math.min(20, Number(e.target.value))))}
              />
            </Field>
          </div>
          <Field label={`Columns (${columns})`}>
            <input
              type="range"
              min="1"
              max="5"
              value={columns}
              onChange={(e) => setColumns(Number(e.target.value))}
            />
          </Field>

          <h3>Display</h3>
          <div className="label-toggles">
            {(
              [
                ['name', 'Product name'],
                ['price', 'Price'],
                ['taxLabel', 'Tax incl. note'],
                ['sku', 'SKU'],
                ['business', 'Business'],
                ['borders', 'Borders'],
              ] as const
            ).map(([key, label]) => (
              <label className="check" key={key}>
                <input
                  type="checkbox"
                  checked={show[key]}
                  onChange={() => update(key)}
                />
                {label}
              </label>
            ))}
          </div>

          <Field label="Barcode type">
            <select value={format} onChange={(e) => setFormat(e.target.value)}>
              {['CODE128', 'EAN13', 'EAN8', 'UPC', 'QR'].map((f) => (
                <option key={f}>{f}</option>
              ))}
            </select>
          </Field>
          <Field label={`Text size (${font} pt)`}>
            <input
              type="range"
              min="7"
              max="18"
              value={font}
              onChange={(e) => setFont(Number(e.target.value))}
            />
          </Field>
          <Field label={`Barcode height (${barHeight} px)`}>
            <input
              type="range"
              min="20"
              max="80"
              value={barHeight}
              onChange={(e) => setBarHeight(Number(e.target.value))}
            />
          </Field>
          <Field label={`Barcode width (${barWidth.toFixed(1)}x)`}>
            <input
              type="range"
              min="1"
              max="3"
              step="0.2"
              value={barWidth}
              onChange={(e) => setBarWidth(Number(e.target.value))}
            />
          </Field>
          <div className="form-grid">
            <Field label="Darkness (1–15)">
              <input
                type="number"
                min="1"
                max="15"
                value={darkness}
                onChange={(e) => setDarkness(Math.max(1, Math.min(15, Number(e.target.value))))}
              />
            </Field>
            <Field label="Speed (1–12)">
              <input
                type="number"
                min="1"
                max="12"
                value={speed}
                onChange={(e) => setSpeed(Math.max(1, Math.min(12, Number(e.target.value))))}
              />
            </Field>
          </div>

          <h3>Products</h3>
          <SearchBox value={search} onChange={setSearch} placeholder="Find products…" />
          <div className="label-products">
            {products
              .filter((p: Row) =>
                [p.name, p.sku, p.barcode]
                  .join(' ')
                  .toLowerCase()
                  .includes(search.toLowerCase())
              )
              .map((p: Row) => (
                <label className="check" key={p.id}>
                  <input
                    type="checkbox"
                    checked={selected.includes(p.id)}
                    onChange={() =>
                      setSelected((a) =>
                        a.includes(p.id) ? a.filter((id) => id !== p.id) : [...a, p.id]
                      )
                    }
                  />
                  <span>
                    {p.name}
                    <small>{p.sku}</small>
                  </span>
                </label>
              ))}
          </div>
          <div className="label-select">
            <button
              className="text-button"
              onClick={() => setSelected(products.map((p: Row) => p.id))}
            >
              Select all
            </button>
            <button className="text-button" onClick={() => setSelected([])}>
              Clear
            </button>
          </div>
          <Field label="Copies per product">
            <div className="stepper">
              <button onClick={() => setCopies(Math.max(1, copies - 1))}>
                <Minus size={15} />
              </button>
              <input
                type="number"
                min="1"
                max="100"
                value={copies}
                onChange={(e) =>
                  setCopies(Math.max(1, Math.min(100, Number(e.target.value))))
                }
              />
              <button onClick={() => setCopies(Math.min(100, copies + 1))}>
                <Plus size={15} />
              </button>
            </div>
          </Field>
        </section>

        <section className="label-preview">
          <div className="preview-toolbar">
            <FileText size={16} />
            <b>Print preview</b>
            <span>
              {labels.length} labels · {paper}
            </span>
          </div>
          {paper === 'A4' && !validLayout && (
            <div className="alert warning">
              The selected columns do not fit A4 paper. Reduce label width, spacing or column
              count.
            </div>
          )}
          <div className="label-canvas">
            {labels.length ? (
              <div
                className="label-sheet print-area"
                style={{
                  width: paper === 'A4' ? '210mm' : `${width + marginLeft + marginRight}mm`,
                  padding: `${marginTop}mm ${marginRight}mm ${marginBottom}mm ${marginLeft}mm`,
                  gridTemplateColumns: `repeat(${paper === 'Roll' ? 1 : columns}, ${width}mm)`,
                  rowGap: `${rowGap}mm`,
                  columnGap: `${colGap}mm`,
                }}
              >
                {labels.slice(0, 1000).map((p: Row, i: number) => (
                  <div
                    className="barcode-label"
                    key={i}
                    style={{
                      width: `${width}mm`,
                      height: `${height}mm`,
                      fontSize: `${font}pt`,
                      border: show.borders
                        ? '1px dashed #b9b9b9'
                        : '1px solid transparent',
                    }}
                  >
                    {show.business && <small>{data!.settings.business_name}</small>}
                    {show.name && <span className="label-name">{p.name}</span>}
                    {show.price && (
                      <b>
                        {money(p.price, data!.settings.currency_symbol)}
                        {show.taxLabel ? ' incl. tax' : ''}
                      </b>
                    )}
                    <div className="label-code">
                      <Barcode
                        value={p.barcode || p.sku}
                        format={format}
                        height={barHeight}
                        barWidth={barWidth}
                        fontSize={Math.max(8, font)}
                      />
                    </div>
                    {show.sku && <small>SKU: {p.sku}</small>}
                  </div>
                ))}
              </div>
            ) : (
              <Empty
                title="Select products to preview labels"
                text="Your label layout updates as you make changes."
              />
            )}
          </div>
          <div className="preview-footer">
            <ZoomIn size={16} />
            100% · Actual label dimensions
            <span>Preview up to 1,000 labels per batch</span>
          </div>
        </section>
      </div>
      <style>{`@media print { @page { size: ${
        paper === 'A4' ? 'A4' : `${width + marginLeft + marginRight}mm ${height + marginTop + marginBottom}mm`
      }; margin:0; } .barcode-label { break-inside:avoid; } }`}</style>
    </Page>
  );
}

import { useState, useRef } from 'react';
import {
  Save,
  ShieldCheck,
  Copy,
  Printer,
  Database,
  RefreshCw,
  KeyRound,
  Package,
  Upload,
} from 'lucide-react';
import { Page, Field, Form, Submit, Badge, Confirm } from '../components/ui';
import { useStore } from '../context/StoreContext';
import { api, type Row } from '../services/api';
import { date } from '../utils/format';

export default function Settings() {
  const { data, act, notify } = useStore();
  const [tab, setTab] = useState('Business');
  const [printers, setPrinters] = useState<Row[]>([]);
  const [demo, setDemo] = useState(false);

  const s = data!.settings;
  const lic = data!.license;
  const [logo, setLogo] = useState<string>(s.business_logo || '');
  const [licenseInput, setLicenseInput] = useState('');
  const [licenseCustomer, setLicenseCustomer] = useState(s.business_name || '');
  const terplicRef = useRef<HTMLInputElement>(null);

  async function list() {
    try {
      const p = await api<Row[]>('printers');
      setPrinters(p);
      notify(
        p.length
          ? `${p.length} printers detected`
          : 'No Windows printers detected. System print preview is available.'
      );
    } catch (e) {
      notify(String(e), true);
    }
  }

  async function importTerplic(file: File) {
    try {
      const text = await file.text();
      setLicenseInput(text);
      await act(
        'activate',
        { key: text, customer: licenseCustomer || s.business_name },
        'Offline licence file (.terplic) activated'
      );
      setLicenseInput('');
    } catch (e) {
      notify(String(e), true);
    }
  }

  return (
    <Page title="Settings" subtitle="Configure your store, register, hardware and licence.">
      <div className="settings-layout">
        <nav className="settings-nav">
          {[
            'Business',
            'Point of sale',
            'Appearance',
            'Printing',
            'Activation',
            'Database',
            'Audit log',
          ].map((t) => (
            <button
              key={t}
              onClick={() => setTab(t)}
              className={tab === t ? 'active' : ''}
            >
              {t}
            </button>
          ))}
        </nav>

        <section className="panel settings-panel">
          {['Business', 'Point of sale', 'Appearance', 'Printing'].includes(tab) && (
            <Form
              key={tab}
              onSubmit={async (f) => {
                const values = Object.fromEntries(f) as Row;
                if (tab === 'Business') {
                  values.business_logo = logo;
                }
                if (tab === 'Point of sale') {
                  values.allow_negative = !!f.get('allow_negative');
                  values.default_discount_bp = Math.round(
                    Number(f.get('default_discount_pct') || 0) * 100
                  );
                  delete values.default_discount_pct;
                }
                if (tab === 'Appearance') {
                  values.startup_fullscreen = !!f.get('startup_fullscreen');
                  values.auto_start = !!f.get('auto_start');
                }
                if (tab === 'Printing') {
                  values.receipt_width = Number(f.get('receipt_width'));
                  values.cash_drawer = !!f.get('cash_drawer');
                  values.label_darkness = Number(f.get('label_darkness') || 8);
                  values.label_speed = Number(f.get('label_speed') || 4);
                }
                await act('save_settings', values, 'Settings saved');
              }}
            >
              <div className="panel-title">
                <h2>{tab}</h2>
              </div>
              <div className="settings-body">
                {tab === 'Business' && (
                  <>
                    <div className="form-grid">
                      <Field label="Shop / Store ID">
                        <input
                          name="shop_id"
                          defaultValue={s.shop_id || 'SHOP-001'}
                          required
                          maxLength={60}
                        />
                      </Field>
                      <Field label="Shop / Business name">
                        <input name="business_name" defaultValue={s.business_name} required />
                      </Field>
                    </div>
                    <Field label="Tagline / Subtitle (optional)">
                      <input
                        name="business_tagline"
                        defaultValue={s.business_tagline || ''}
                        placeholder="e.g. Wholesale & Retail Textiles"
                      />
                    </Field>
                    <Field
                      label="Shop logo (PNG or JPEG, up to 1 MB)"
                      hint="Printed at the top of thermal receipts and PDF invoices."
                    >
                      <input
                        type="file"
                        accept="image/png,image/jpeg,image/webp"
                        onChange={(e) => {
                          const file = e.target.files?.[0];
                          if (!file) return;
                          if (file.size > 1_000_000) {
                            e.target.setCustomValidity('Select a logo smaller than 1 MB');
                            e.target.reportValidity();
                            return;
                          }
                          e.target.setCustomValidity('');
                          const reader = new FileReader();
                          reader.onload = () => setLogo(String(reader.result));
                          reader.readAsDataURL(file);
                        }}
                      />
                    </Field>
                    {logo && (
                      <div style={{ marginBottom: 16 }}>
                        <img className="shop-logo-preview" src={logo} alt="Shop logo" />
                        <button
                          type="button"
                          className="text-button"
                          onClick={() => setLogo('')}
                        >
                          Remove logo
                        </button>
                      </div>
                    )}
                    <Field label="Address">
                      <textarea name="address" defaultValue={s.address} />
                    </Field>
                    <div className="form-grid">
                      <Field label="Phone">
                        <input name="phone" defaultValue={s.phone} />
                      </Field>
                      <Field label="Email">
                        <input name="email" type="email" defaultValue={s.email} />
                      </Field>
                    </div>
                    <Field label="Tax registration number (GST / VAT)">
                      <input name="tax_number" defaultValue={s.tax_number} />
                    </Field>
                  </>
                )}

                {tab === 'Point of sale' && (
                  <>
                    <div className="form-grid">
                      <Field label="Currency code">
                        <input
                          name="currency"
                          defaultValue={s.currency}
                          required
                          maxLength={5}
                        />
                      </Field>
                      <Field label="Currency symbol">
                        <input
                          name="currency_symbol"
                          defaultValue={s.currency_symbol}
                          required
                          maxLength={5}
                        />
                      </Field>
                      <Field label="Invoice prefix">
                        <input
                          name="invoice_prefix"
                          defaultValue={s.invoice_prefix}
                          required
                          maxLength={12}
                        />
                      </Field>
                      <Field label="Scanner suffix">
                        <select name="scanner_suffix" defaultValue={s.scanner_suffix}>
                          <option>Enter</option>
                          <option>Tab</option>
                        </select>
                      </Field>
                      <Field label="Tax calculation mode">
                        <select name="tax_mode" defaultValue={s.tax_mode || 'inclusive'}>
                          <option value="inclusive">Tax included in selling price</option>
                          <option value="exclusive">Tax added on top of price</option>
                        </select>
                      </Field>
                      <Field label="Default invoice discount (%)">
                        <input
                          name="default_discount_pct"
                          type="number"
                          min="0"
                          max="100"
                          step="0.01"
                          defaultValue={(s.default_discount_bp || 0) / 100}
                        />
                      </Field>
                    </div>
                    <label className="toggle-field">
                      <input
                        name="allow_negative"
                        type="checkbox"
                        defaultChecked={s.allow_negative}
                      />
                      <span />
                      Allow sales with negative inventory
                    </label>
                    <div className="info-box">
                      Amounts use two decimal places and quantities support three decimal places.
                      USB scanners use keyboard input followed by the selected suffix.
                    </div>
                  </>
                )}

                {tab === 'Appearance' && (
                  <>
                    <Field label="Colour scheme">
                      <select name="theme" defaultValue={s.theme}>
                        <option value="dark">Dark</option>
                        <option value="light">Light</option>
                      </select>
                    </Field>
                    <Field label="Default POS layout">
                      <select name="layout" defaultValue={s.layout}>
                        <option value="desktop">Desktop / keyboard</option>
                        <option value="touch">Touch / product grid</option>
                      </select>
                    </Field>
                    <label className="toggle-field">
                      <input
                        name="startup_fullscreen"
                        type="checkbox"
                        defaultChecked={!!s.startup_fullscreen}
                      />
                      <span />
                      Open in full-size / full-screen mode on startup
                    </label>
                    <label className="toggle-field">
                      <input
                        name="auto_start"
                        type="checkbox"
                        defaultChecked={s.auto_start !== false}
                      />
                      <span />
                      Launch automatically when Windows starts
                    </label>
                    <div className="info-box">
                      Switch between desktop and touch layouts directly from the register. Keyboard
                      shortcuts: F2 discount · F3 search · F4 quantity · F7 transfer · F9 hold · F10
                      payment.
                    </div>
                  </>
                )}

                {tab === 'Printing' && (
                  <>
                    <button type="button" className="button" onClick={list}>
                      <RefreshCw size={16} />
                      Detect Windows printers
                    </button>
                    <Field
                      label="Receipt printer"
                      hint="Use the exact installed Windows printer name for direct thermal printing."
                    >
                      <input
                        name="receipt_printer"
                        list="printers"
                        defaultValue={s.receipt_printer}
                      />
                    </Field>
                    <Field label="Label printer">
                      <input name="label_printer" list="printers" defaultValue={s.label_printer} />
                    </Field>
                    <datalist id="printers">
                      {printers.map((p) => (
                        <option key={p.Name} value={p.Name}>
                          {p.DriverName}
                        </option>
                      ))}
                    </datalist>
                    <div className="form-grid">
                      <Field label="Receipt paper width">
                        <select name="receipt_width" defaultValue={s.receipt_width}>
                          <option value="58">58 mm</option>
                          <option value="80">80 mm</option>
                        </select>
                      </Field>
                      <Field label="Label printer protocol">
                        <select name="label_protocol" defaultValue={s.label_protocol}>
                          <option>TSPL</option>
                          <option>ZPL</option>
                        </select>
                      </Field>
                      <Field label="Default label darkness (1–15)">
                        <input
                          name="label_darkness"
                          type="number"
                          min="1"
                          max="15"
                          defaultValue={s.label_darkness || 8}
                        />
                      </Field>
                      <Field label="Default label print speed (1–12)">
                        <input
                          name="label_speed"
                          type="number"
                          min="1"
                          max="12"
                          defaultValue={s.label_speed || 4}
                        />
                      </Field>
                    </div>
                    <Field label="Receipt footer">
                      <textarea name="receipt_footer" defaultValue={s.receipt_footer} />
                    </Field>
                    <label className="toggle-field">
                      <input
                        name="cash_drawer"
                        type="checkbox"
                        defaultChecked={s.cash_drawer}
                      />
                      <span />
                      Open cash drawer after direct receipt printing
                    </label>
                    <button
                      type="button"
                      className="button"
                      disabled={!s.receipt_printer}
                      onClick={async () => {
                        try {
                          await api('print_raw', {
                            printer: s.receipt_printer,
                            protocol: 'ESC/POS',
                            text: `${s.business_name}\nPrinter test\n--------------------\nTest item       1.00\nTOTAL           1.00\n\nThank you!`,
                          });
                          notify('Test receipt sent');
                        } catch (e) {
                          notify(String(e), true);
                        }
                      }}
                    >
                      <Printer size={16} />
                      Print test receipt
                    </button>
                    <div className="info-box">
                      Direct printing uses the Windows spooler and compatible ESC/POS, TSPL or ZPL
                      commands. Unicode documents can be printed through the system print preview.
                      Save settings before testing.
                    </div>
                  </>
                )}
              </div>
              <footer>
                <Submit>
                  <Save size={16} />
                  Save settings
                </Submit>
              </footer>
            </Form>
          )}

          {tab === 'Activation' && (
            <>
              <div className="panel-title">
                <h2>
                  <KeyRound size={21} />
                  Textile ERP · Offline Ed25519 Activation
                </h2>
                <Badge tone={lic.active ? 'green' : 'orange'}>
                  {lic.mode === 'trial' ? 'Trial' : lic.active ? 'Activated' : 'Inactive'}
                </Badge>
              </div>
              <div className="settings-body">
                <div className="license-card">
                  <ShieldCheck size={32} />
                  <div>
                    <h3>
                      {lic.permanent
                        ? 'Lifetime licence'
                        : lic.mode === 'trial'
                        ? `${lic.days_remaining} days left in your trial`
                        : `Valid until ${date(lic.expires_at)}`}
                    </h3>
                    <p>
                      {lic.customer || s.business_name} ({s.shop_id || 'SHOP-001'}) ·{' '}
                      {lic.clock_ok ? 'Clock & cryptographic seal verified' : 'Check your computer clock'}
                    </p>
                  </div>
                </div>
                <Field
                  label="System ID"
                  hint="Paste this ID into Textile ERP · Mac Licence Generator (Offline Ed25519 Activation Key & Changer Code Authority)."
                >
                  <div className="input-action">
                    <input readOnly value={lic.system_id} className="mono" />
                    <button
                      type="button"
                      className="button"
                      onClick={() =>
                        navigator.clipboard
                          .writeText(lic.system_id)
                          .then(() => notify('System ID copied'))
                          .catch(() => notify('Select and copy the System ID manually'))
                      }
                    >
                      <Copy size={16} />
                    </button>
                  </div>
                </Field>
                <Form
                  onSubmit={async () => {
                    await act(
                      'activate',
                      { key: licenseInput, customer: licenseCustomer },
                      'Licence activated successfully'
                    );
                    setLicenseInput('');
                  }}
                >
                  <Field label="Shop / Owner name">
                    <input
                      name="customer"
                      value={licenseCustomer}
                      onChange={(e) => setLicenseCustomer(e.target.value)}
                    />
                  </Field>
                  <Field label="Activation key or changer code (TK1-…)">
                    <textarea
                      className="mono"
                      name="key"
                      placeholder="TK1-…"
                      value={licenseInput}
                      onChange={(e) => setLicenseInput(e.target.value)}
                      required
                      rows={4}
                    />
                  </Field>
                  <div className="toolbar">
                    <Submit>
                      <KeyRound size={16} />
                      Activate offline
                    </Submit>
                    <button
                      type="button"
                      className="button"
                      onClick={() => terplicRef.current?.click()}
                    >
                      <Upload size={16} />
                      Import .terplic file
                    </button>
                    <input
                      hidden
                      ref={terplicRef}
                      type="file"
                      accept=".terplic,.json,.txt"
                      onChange={(e) => {
                        const file = e.target.files?.[0];
                        if (file) importTerplic(file);
                        e.target.value = '';
                      }}
                    />
                  </div>
                </Form>
                <p className="muted" style={{ marginTop: 14 }}>
                  Keys and <code>.terplic</code> files are verified offline against the embedded
                  Ed25519 public authority and bound to this hardware System ID with tamper-sealed
                  high-water clock protection. Older keys cannot replace a newer key.
                </p>
              </div>
            </>
          )}

          {tab === 'Database' && (
            <>
              <div className="panel-title">
                <h2>
                  <Database size={21} />
                  Local database
                </h2>
                <Badge tone="green">{data!.database}</Badge>
              </div>
              <div className="settings-body">
                <h3>
                  {data!.database === 'SQLite'
                    ? 'Embedded single-register database'
                    : 'SQL Server register database'}
                </h3>
                <p>
                  Sales, stock, payments and user accounts are stored locally. The database is
                  created and migrated automatically.
                </p>
                <div className="info-box">
                  The Windows installer sets up SQL Server Express (OFFLINEPOS) automatically and
                  silently before first launch. Back up the existing database before changing
                  providers.
                </div>
                <Form
                  onSubmit={async (f) => {
                    await act(
                      'save_settings',
                      { auto_backup: !!f.get('auto_backup') },
                      'Backup setting saved'
                    );
                  }}
                >
                  <label className="toggle-field">
                    <input
                      type="checkbox"
                      name="auto_backup"
                      defaultChecked={s.auto_backup}
                    />
                    <span />
                    Automatic daily backup at application startup
                  </label>
                  <Submit>Save backup setting</Submit>
                </Form>
                <hr />
                <h3>Evaluation catalogue</h3>
                <p>
                  Load 12 demonstration products, four categories, a customer and a supplier. No
                  sample sales are added. Available only when the catalogue is empty.
                </p>
                <button
                  className="button"
                  disabled={data!.products.length > 0}
                  onClick={() => setDemo(true)}
                >
                  <Package size={16} />
                  Load demo catalogue
                </button>
              </div>
            </>
          )}

          {tab === 'Audit log' && (
            <>
              <div className="panel-title">
                <h2>Recent audit events</h2>
                <span>Last 200 events</span>
              </div>
              <div className="table-scroll">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Time</th>
                      <th>User</th>
                      <th>Action</th>
                      <th>Details</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data!.audit_logs.map((a: Row) => (
                      <tr key={a.id}>
                        <td>{date(a.created_at, true)}</td>
                        <td>{a.user_name}</td>
                        <td>{a.action}</td>
                        <td>{a.detail || '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </section>
      </div>

      {demo && (
        <Confirm
          title="Load demo catalogue"
          text="This adds demonstration products to your empty database. You can archive them later."
          onConfirm={() => act('demo', {}, 'Demo catalogue loaded')}
          onClose={() => setDemo(false)}
        />
      )}
    </Page>
  );
}

/* AL POS ERP Desktop UI — Universal Business Modes, Weight-Based POS Billing, Repacking, Labels & Scale Hardware */
(() => {
  "use strict";

  const state = {
    boot: null,
    activeRoute: "dashboard",
    sidebarCollapsed: false,
    products: [],
    categories: [],
    units: [],
    cart: [],
    cartDiscount: "0.00",
    cartCustomer: "Walk-in Customer",
    selectedProductIndex: -1,
    setupStep: 1,
    setupDraft: {
      business_mode: "grocery",
      business_name: "",
      shop_id: "AL-SHOP-001",
      phone: "",
      gst_number: "",
      username: "admin",
      password: "",
      language: "en",
      activation_key: "",
      import_legacy: false,
      database_config: {
        provider: "sqlite",
        host: "127.0.0.1",
        port: "",
        name: "al_pos_erp.db",
        user: "",
        password: "",
        trusted_connection: false,
        odbc_driver: "ODBC Driver 18 for SQL Server",
      },
    },
    settingsDbDraft: null,
  };

  function getCookie(name) {
    const m = document.cookie.match(new RegExp("(^| )" + name + "=([^;]+)"));
    return m ? decodeURIComponent(m[2]) : "";
  }

  async function api(url, opts = {}) {
    const headers = Object.assign({ "Content-Type": "application/json" }, opts.headers || {});
    if (opts.body instanceof FormData) delete headers["Content-Type"];
    const method = (opts.method || "GET").toUpperCase();
    if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
      headers["X-CSRFToken"] = getCookie("csrftoken");
    }
    const res = await fetch(url, { credentials: "same-origin", ...opts, method, headers });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || `Request failed (${res.status})`);
    return data;
  }

  function t(key, fallback) {
    return (state.boot && state.boot.translations && state.boot.translations[key]) || fallback || key;
  }

  function esc(val) {
    return String(val ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  function toast(msg, isError = false) {
    const root = document.getElementById("toast-root");
    const el = document.createElement("div");
    el.className = "toast" + (isError ? " err" : "");
    el.textContent = msg;
    root.appendChild(el);
    setTimeout(() => el.remove(), 3500);
  }

  function applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme === "dark" ? "dark" : "light");
  }

  function newUuid() {
    if (crypto && typeof crypto.randomUUID === "function") return crypto.randomUUID();
    return "req-" + Date.now() + "-" + Math.random().toString(16).slice(2);
  }

  async function loadBootstrap(langOverride = null) {
    const url = langOverride ? `/api/core/bootstrap/?lang=${encodeURIComponent(langOverride)}` : "/api/core/bootstrap/";
    state.boot = await api(url);
    applyTheme(state.boot.profile?.theme || "light");
    if (state.boot.authenticated) await loadCatalogData();
    render();
  }

  async function loadCatalogData() {
    const [products, categories, units] = await Promise.all([
      api("/api/catalog/products/"),
      api("/api/catalog/categories/"),
      api("/api/catalog/units/"),
    ]);
    state.products = products;
    state.categories = categories;
    state.units = units;
  }

  function render() {
    const app = document.getElementById("app");
    if (!state.boot) return;
    if (state.boot.needs_setup) {
      app.innerHTML = renderSetupWizard();
      bindSetupEvents();
      return;
    }
    if (!state.boot.authenticated) {
      app.innerHTML = renderLoginScreen();
      bindLoginEvents();
      return;
    }
    app.innerHTML = renderShell();
    bindShellEvents();
    renderActiveView();
  }

  function renderSetupWizard() {
    const d = state.setupDraft;
    const modes = state.boot.business_modes || [];
    const lic = state.boot.license || {};
    const step = state.setupStep;
    const legacy = state.boot.legacy_db_detected;
    return `
      <div class="auth-screen">
        <div class="auth-card setup-card">
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <div style="display:flex;align-items:center;gap:10px;">
              <span class="brand-mark">AL</span>
              <div>
                <div style="font-size:16px;font-weight:700;">${esc(t("setup.title"))}</div>
                <div style="font-size:11.5px;color:var(--fg-muted);">PostgreSQL / SQL Server / MySQL / SQLite · 100% Offline Ready</div>
              </div>
            </div>
            <select id="setup-lang" class="input">
              <option value="en" ${d.language === "en" ? "selected" : ""}>English</option>
              <option value="ml" ${d.language === "ml" ? "selected" : ""}>മലയാളം</option>
            </select>
          </div>
          <div class="tabs">
            <button class="tab-btn ${step === 1 ? "active" : ""}" data-sstep="1">${esc(t("setup.step_mode"))}</button>
            <button class="tab-btn ${step === 2 ? "active" : ""}" data-sstep="2">${esc(t("setup.step_shop"))}</button>
            <button class="tab-btn ${step === 3 ? "active" : ""}" data-sstep="3">${esc(t("setup.step_license"))}</button>
          </div>
          <div id="setup-error" class="alert error hidden"></div>
          ${step === 1 ? `
            <div class="mode-grid">
              ${modes.map((m) => `
                <button type="button" class="mode-tile ${d.business_mode === m.id ? "active" : ""}" data-mode="${esc(m.id)}">
                  <strong>${esc(d.language === "ml" ? m.name_ml : m.name_en)}</strong>
                  <span style="font-size:11.5px;color:var(--fg-muted);">${esc(m.description)}</span>
                </button>
              `).join("")}
            </div>
            <div style="display:flex;justify-content:flex-end;">
              <button id="setup-next-1" class="btn primary">Continue →</button>
            </div>
          ` : step === 2 ? `
            <div class="grid-2">
              <div class="field"><label>Business / Shop Name *</label><input id="s-biz-name" class="input" value="${esc(d.business_name)}" placeholder="e.g. Al Noor Supermarket" /></div>
              <div class="field"><label>Shop ID</label><input id="s-shop-id" class="input" value="${esc(d.shop_id)}" /></div>
              <div class="field"><label>Phone</label><input id="s-phone" class="input" value="${esc(d.phone)}" /></div>
              <div class="field"><label>GST Number</label><input id="s-gst" class="input" value="${esc(d.gst_number)}" /></div>
              <div class="field"><label>Admin Username *</label><input id="s-user" class="input" value="${esc(d.username)}" /></div>
              <div class="field"><label>Admin Password (min 6 chars) *</label><input id="s-pass" type="password" class="input" value="${esc(d.password)}" /></div>
            </div>
            ${renderDatabaseConfigPanel("sdb", d.database_config, false)}
            ${legacy ? `
              <label style="display:flex;align-items:center;gap:8px;padding:8px;border:1px solid var(--border);border-radius:4px;">
                <input id="s-import-legacy" type="checkbox" ${d.import_legacy ? "checked" : ""} />
                <span>Existing Offline POS Pro database found (<span class="mono">${esc(legacy)}</span>) — import categories, products, customers, suppliers &amp; expenses safely</span>
              </label>
            ` : ""}
            <div style="display:flex;justify-content:space-between;">
              <button id="setup-back-2" class="btn">← Back</button>
              <button id="setup-next-2" class="btn primary">Continue →</button>
            </div>
          ` : `
            <div class="alert info">
              <strong>Machine Fingerprint (System ID):</strong> <span class="mono">${esc(lic.system_id || "")}</span><br/>
              Enter a signed <span class="mono">AL1-</span> or <span class="mono">TK1-</span> activation key below, or finish setup using the 14-day evaluation trial.
            </div>
            <div class="field">
              <label>Offline Activation Key (Optional)</label>
              <textarea id="s-key" class="input mono" rows="3" placeholder="AL1-... or TK1-...">${esc(d.activation_key)}</textarea>
            </div>
            <div class="panel" style="margin-top:8px;">
              <div class="panel-head"><span>Currently Unlocked Features (${(lic.enabled_modules || []).length}) · ${(lic.mode || "trial").toUpperCase()}</span></div>
              <div class="panel-body">${renderLicenseFeaturesBadges(lic)}</div>
            </div>
            <div style="display:flex;justify-content:space-between;">
              <button id="setup-back-3" class="btn">← Back</button>
              <button id="setup-finish" class="btn primary">Complete Setup & Open AL POS ERP</button>
            </div>
          `}
        </div>
      </div>
    `;
  }

  function renderDatabaseConfigPanel(prefix, cfg, showApplyBtn) {
    const providers = state.boot.database_providers || [];
    const services = state.boot.local_db_services || {};
    const cur = cfg || { provider: "sqlite", host: "127.0.0.1", port: "", name: "al_pos_erp", user: "", password: "", trusted_connection: false, odbc_driver: "ODBC Driver 18 for SQL Server" };
    const isSqlite = cur.provider === "sqlite";
    const isMssql = cur.provider === "sqlserver";
    return `
      <div class="panel" style="margin-top:8px;">
        <div class="panel-head">
          <span>Database Engine (PostgreSQL Recommended · SQL Server · MySQL · SQLite)</span>
          <span class="mono" style="font-size:11px;">Local Ports — PG:${services.postgresql_running ? "UP" : "OFF"} · MSSQL:${services.sqlserver_running ? "UP" : "OFF"} · MySQL:${services.mysql_running ? "UP" : "OFF"}</span>
        </div>
        <div class="panel-body">
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:6px;margin-bottom:8px;">
            ${providers.map((pr) => `
              <button type="button" class="mode-tile ${cur.provider === pr.id ? "active" : ""}" data-${prefix}-prov="${esc(pr.id)}" style="text-align:left;padding:8px;">
                <div style="display:flex;justify-content:space-between;align-items:center;width:100%;">
                  <strong>${esc(pr.label)}</strong>
                  <span class="badge ${pr.recommended ? "ok" : ""}">${esc(pr.badge)}</span>
                </div>
                <span style="font-size:11px;color:var(--fg-muted);">${esc(pr.description)}</span>
              </button>
            `).join("")}
          </div>
          ${!isSqlite ? `
            <div class="grid-3">
              <div class="field"><label>Server Host / Instance</label><input id="${prefix}-host" class="input mono" value="${esc(cur.host || "127.0.0.1")}" placeholder="127.0.0.1" /></div>
              <div class="field"><label>Port</label><input id="${prefix}-port" class="input mono" value="${esc(cur.port || "")}" /></div>
              <div class="field"><label>Database Name</label><input id="${prefix}-name" class="input mono" value="${esc(cur.name || "al_pos_erp")}" /></div>
              <div class="field"><label>Username</label><input id="${prefix}-user" class="input" value="${esc(cur.user || "")}" /></div>
              <div class="field"><label>Password ${cur.password_set ? "(Saved — leave blank to keep)" : ""}</label><input id="${prefix}-pass" type="password" class="input" value="${esc(cur.password || "")}" /></div>
              ${isMssql ? `<div class="field"><label>ODBC Driver</label><input id="${prefix}-driver" class="input" value="${esc(cur.odbc_driver || "ODBC Driver 18 for SQL Server")}" /></div>` : `<div></div>`}
            </div>
            ${isMssql ? `
              <label style="display:flex;align-items:center;gap:6px;margin-top:6px;font-size:12px;">
                <input id="${prefix}-trusted" type="checkbox" ${cur.trusted_connection ? "checked" : ""} />
                <span>Use Windows Authentication (Trusted_Connection=yes)</span>
              </label>
            ` : ""}
          ` : `<div class="alert info">SQLite runs zero-config inside your Windows AppData folder. Switch to PostgreSQL anytime for multi-terminal LAN or enterprise volume.</div>`}
          <div style="display:flex;gap:8px;align-items:center;margin-top:8px;flex-wrap:wrap;">
            <button id="${prefix}-test" type="button" class="btn sm">Test Connection</button>
            ${showApplyBtn ? `
              <label style="display:flex;align-items:center;gap:5px;font-size:12px;">
                <input id="${prefix}-migrate" type="checkbox" checked />
                <span>Copy existing records to new database</span>
              </label>
              <button id="${prefix}-apply" type="button" class="btn sm primary">Auto-Create DB &amp; Switch Engine</button>
            ` : ""}
            <span id="${prefix}-status" style="font-size:12px;color:var(--fg-muted);"></span>
          </div>
        </div>
      </div>
    `;
  }

  function readDatabasePanelInputs(prefix, draft) {
    const provMeta = (state.boot.database_providers || []).find((x) => x.id === draft.provider) || {};
    if (draft.provider === "sqlite") {
      draft.name = "al_pos_erp.db";
      return draft;
    }
    const gv = (id) => document.getElementById(`${prefix}-${id}`)?.value;
    if (gv("host") !== undefined) draft.host = gv("host").trim() || "127.0.0.1";
    if (gv("port") !== undefined) draft.port = gv("port").trim() || provMeta.default_port || "";
    if (gv("name") !== undefined) draft.name = gv("name").trim() || "al_pos_erp";
    if (gv("user") !== undefined) draft.user = gv("user").trim();
    if (gv("pass") !== undefined) draft.password = gv("pass");
    if (gv("driver") !== undefined) draft.odbc_driver = gv("driver").trim();
    const tr = document.getElementById(`${prefix}-trusted`);
    if (tr) draft.trusted_connection = tr.checked;
    return draft;
  }

  function bindDatabaseConfigEvents(prefix, draft, onRerender) {
    document.querySelectorAll(`[data-${prefix}-prov]`).forEach((btn) =>
      btn.addEventListener("click", () => {
        readDatabasePanelInputs(prefix, draft);
        const nextProv = btn.getAttribute(`data-${prefix}-prov`);
        const meta = (state.boot.database_providers || []).find((x) => x.id === nextProv) || {};
        draft.provider = nextProv;
        draft.port = meta.default_port || "";
        draft.user = meta.default_user || "";
        draft.name = meta.default_name || "al_pos_erp";
        if (!draft.host) draft.host = "127.0.0.1";
        onRerender();
      })
    );
    document.getElementById(`${prefix}-test`)?.addEventListener("click", async () => {
      readDatabasePanelInputs(prefix, draft);
      const st = document.getElementById(`${prefix}-status`);
      try {
        const res = await api("/api/core/database/test/", { method: "POST", body: JSON.stringify(draft) });
        const msg = `Connected (${res.server_version}) · ${res.database_exists ? "DB exists" : "DB will be auto-created"}`;
        if (st) st.textContent = msg;
        toast(msg);
      } catch (err) {
        if (st) st.textContent = err.message;
        toast(err.message, true);
      }
    });
    document.getElementById(`${prefix}-apply`)?.addEventListener("click", async () => {
      readDatabasePanelInputs(prefix, draft);
      const mig = document.getElementById(`${prefix}-migrate`)?.checked || false;
      const st = document.getElementById(`${prefix}-status`);
      try {
        if (st) st.textContent = "Configuring & migrating schema...";
        const res = await api("/api/core/database/configure/", {
          method: "POST",
          body: JSON.stringify({ ...draft, migrate_existing_data: mig }),
        });
        toast(`Switched to ${res.provider.toUpperCase()} cleanly`);
        state.settingsDbDraft = null;
        await loadBootstrap();
      } catch (err) {
        if (st) st.textContent = err.message;
        toast(err.message, true);
      }
    });
  }

  function bindSetupEvents() {
    bindDatabaseConfigEvents("sdb", state.setupDraft.database_config, () => {
      saveStepInputs();
      render();
    });
    document.getElementById("setup-lang")?.addEventListener("change", (e) => {
      state.setupDraft.language = e.target.value;
      loadBootstrap(state.setupDraft.language);
    });
    document.querySelectorAll("[data-mode]").forEach((el) =>
      el.addEventListener("click", () => {
        state.setupDraft.business_mode = el.getAttribute("data-mode");
        render();
      })
    );
    document.querySelectorAll("[data-sstep]").forEach((el) =>
      el.addEventListener("click", () => {
        saveStepInputs();
        state.setupStep = Number(el.getAttribute("data-sstep"));
        render();
      })
    );
    document.getElementById("setup-next-1")?.addEventListener("click", () => { state.setupStep = 2; render(); });
    document.getElementById("setup-back-2")?.addEventListener("click", () => { saveStepInputs(); state.setupStep = 1; render(); });
    document.getElementById("setup-next-2")?.addEventListener("click", () => { saveStepInputs(); state.setupStep = 3; render(); });
    document.getElementById("setup-back-3")?.addEventListener("click", () => { saveStepInputs(); state.setupStep = 2; render(); });
    document.getElementById("setup-finish")?.addEventListener("click", async () => {
      saveStepInputs();
      const errEl = document.getElementById("setup-error");
      try {
        await api("/api/core/setup/", { method: "POST", body: JSON.stringify(state.setupDraft) });
        toast("AL POS ERP configured successfully");
        await loadBootstrap();
      } catch (err) {
        errEl.textContent = err.message;
        errEl.classList.remove("hidden");
      }
    });
  }

  function saveStepInputs() {
    const v = (id) => document.getElementById(id)?.value;
    if (v("s-biz-name") !== undefined) state.setupDraft.business_name = v("s-biz-name");
    if (v("s-shop-id") !== undefined) state.setupDraft.shop_id = v("s-shop-id");
    if (v("s-phone") !== undefined) state.setupDraft.phone = v("s-phone");
    if (v("s-gst") !== undefined) state.setupDraft.gst_number = v("s-gst");
    if (v("s-user") !== undefined) state.setupDraft.username = v("s-user");
    if (v("s-pass") !== undefined) state.setupDraft.password = v("s-pass");
    if (v("s-key") !== undefined) state.setupDraft.activation_key = v("s-key");
    const chk = document.getElementById("s-import-legacy");
    if (chk) state.setupDraft.import_legacy = chk.checked;
    readDatabasePanelInputs("sdb", state.setupDraft.database_config);
  }

  function renderLoginScreen() {
    const p = state.boot.profile || {};
    const lic = state.boot.license || {};
    return `
      <div class="auth-screen">
        <form id="login-form" class="auth-card">
          <div style="display:flex;align-items:center;gap:10px;">
            ${p.business_logo ? `<img src="${esc(p.business_logo)}" alt="Logo" style="width:40px;height:40px;object-fit:contain;border-radius:6px;border:1px solid var(--border);background:#fff;" />` : `<span class="brand-mark">AL</span>`}
            <div>
              <div style="font-size:15px;font-weight:700;">${esc(t("auth.sign_in"))}</div>
              <div style="font-size:12px;color:var(--fg-muted);">${esc(p.business_name || "AL POS ERP")} · ${esc(p.shop_id || "")}</div>
            </div>
          </div>
          <div id="login-error" class="alert error hidden"></div>
          <div class="field">
            <label>${esc(t("auth.username"))}</label>
            <input id="login-user" class="input" autocomplete="username" autofocus required />
          </div>
          <div class="field">
            <label>${esc(t("auth.password"))}</label>
            <div style="display:flex;gap:6px;">
              <input id="login-pass" type="password" class="input" style="flex:1;" autocomplete="current-password" required />
              <button id="toggle-pass" type="button" class="btn sm">Show</button>
            </div>
          </div>
          <button type="submit" class="btn primary" style="justify-content:center;padding:8px;">${esc(t("auth.login_btn"))}</button>
          ${state.boot.feature_matrix?.rfid_nfc_auth?.active ? `
            <div style="border-top:1px solid var(--border);padding-top:10px;display:flex;gap:6px;">
              <input id="rfid-badge-in" class="input mono" style="flex:1;" placeholder="Tap Employee RFID / NFC Badge..." />
              <button id="rfid-login-btn" type="button" class="btn">Tap Login</button>
            </div>
          ` : ""}
          <div style="display:flex;justify-content:space-between;font-size:11px;color:var(--fg-muted);border-top:1px solid var(--border);padding-top:8px;">
            <span>Machine ID: <span class="mono">${esc(lic.system_id || "")}</span></span>
            <span>${esc((lic.mode || "").toUpperCase())}</span>
          </div>
        </form>
      </div>
    `;
  }

  function bindLoginEvents() {
    const passInput = document.getElementById("login-pass");
    document.getElementById("toggle-pass")?.addEventListener("click", (e) => {
      passInput.type = passInput.type === "password" ? "text" : "password";
      e.target.textContent = passInput.type === "password" ? "Show" : "Hide";
    });
    document.getElementById("login-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      const errEl = document.getElementById("login-error");
      try {
        await api("/api/core/auth/login/", {
          method: "POST",
          body: JSON.stringify({
            username: document.getElementById("login-user").value,
            password: passInput.value,
          }),
        });
        await loadBootstrap();
      } catch (err) {
        errEl.textContent = err.message;
        errEl.classList.remove("hidden");
        passInput.select();
      }
    });
    const rfidBtn = document.getElementById("rfid-login-btn");
    const rfidIn = document.getElementById("rfid-badge-in");
    const runRfidLogin = async () => {
      const errEl = document.getElementById("login-error");
      try {
        await api("/api/core/auth/rfid-login/", { method: "POST", body: JSON.stringify({ badge_uid: rfidIn.value.trim() }) });
        await loadBootstrap();
      } catch (err) {
        errEl.textContent = err.message;
        errEl.classList.remove("hidden");
      }
    };
    rfidBtn?.addEventListener("click", runRfidLogin);
    rfidIn?.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); runRfidLogin(); } });
  }

  function isModuleLicensed(mod) {
    const enabledMods = state.boot?.license?.enabled_modules || [];
    if (!enabledMods.length) return true;
    return enabledMods.includes(mod);
  }

  function renderLicenseFeaturesBadges(lic) {
    const CATALOG = [
      ["pos", "POS Billing"],
      ["catalog", "Products & Units"],
      ["purchases", "Purchase Entry"],
      ["sales_return", "Sales Return"],
      ["inventory", "Inventory & Stock"],
      ["customers", "Customers & Credit"],
      ["suppliers", "Suppliers"],
      ["expenses", "Expenses"],
      ["reports", "Profit & GST Reports"],
      ["repacking", "Grocery Repacking"],
      ["textile", "Textile Variants"],
      ["restaurant_kds", "Kitchen & Tables (KDS)"],
      ["barcode", "Barcode & Labels"],
      ["label_designer", "Label Designer"],
      ["scale_integration", "Digital Scale"],
      ["hardware", "Printers & Hardware"],
      ["upi_qr", "UPI QR Payments"],
      ["mobile_scanner", "Mobile QR Scanner"],
      ["customer_display", "Customer Display"],
      ["promo_tv_display", "TV Promo Display"],
      ["rfid_garments", "RFID Garments"],
      ["esl_gateway", "ESL Shelf Labels"],
      ["rfid_nfc_auth", "RFID/NFC Auth"],
      ["smart_inventory", "Smart Stock & OCR"],
      ["backup", "Backup & Restore"],
    ];
    const mods = new Set(lic?.enabled_modules || []);
    return `
      <div style="display:flex;flex-wrap:wrap;gap:6px;">
        ${CATALOG.map(([id, label]) => {
          const on = mods.has(id);
          return `<span class="badge ${on ? "ok" : ""}" style="${on ? "" : "opacity:0.48;"}">${on ? "✓" : "🔒"} ${esc(label)}</span>`;
        }).join("")}
      </div>
    `;
  }

  function getNavItems() {
    const enabled = (state.boot.profile?.enabled_features?.menus) || [];
    const items = [
      { id: "dashboard", code: "DB", label: t("nav.dashboard"), always: true },
      { id: "pos", code: "PS", label: t("nav.pos"), menuKey: "pos", module: "pos" },
      { id: "sales_history", code: "SL", label: "Sales & Receipts", menuKey: "pos", module: "pos" },
      { id: "purchases", code: "PU", label: "Purchase Entry", menuKey: "purchases", module: "purchases" },
      { id: "returns", code: "SR", label: "Sales Return", menuKey: "pos", module: "sales_return" },
      { id: "products", code: "PR", label: t("nav.products"), always: true, module: "catalog" },
      { id: "categories", code: "UN", label: t("nav.categories"), always: true, module: "catalog" },
      { id: "repacking", code: "RP", label: t("nav.repacking"), menuKey: "repacking", module: "repacking" },
      { id: "inventory", code: "IV", label: t("nav.inventory"), menuKey: "inventory", module: "inventory" },
      { id: "contacts", code: "CU", label: "Customers & Suppliers", always: true, module: "customers" },
      { id: "expenses", code: "EX", label: "Expenses", always: true, module: "expenses" },
      { id: "reports", code: "RG", label: "Reports & CSV", always: true, module: "reports" },
      { id: "labels", code: "LB", label: t("nav.labels"), menuKey: "labels", module: "barcode" },
      { id: "hardware", code: "HW", label: t("nav.hardware"), menuKey: "hardware", module: "hardware" },
      { id: "integrations", code: "IO", label: "Mobile, RFID & Displays", always: true },
      { id: "intel", code: "AI", label: "Smart Stock & OCR", menuKey: "inventory", module: "smart_inventory" },
      { id: "kds", code: "KT", label: "Kitchen & Tables", menuKey: "tables", module: "restaurant_kds" },
      { id: "settings", code: "ST", label: t("nav.settings"), always: true },
      { id: "licensing", code: "LC", label: t("nav.licensing"), always: true },
      { id: "users", code: "US", label: t("nav.users"), always: true },
      { id: "backup", code: "BK", label: t("nav.backup"), always: true },
    ];
    return items.filter((it) => (it.always || enabled.includes(it.menuKey)) && (!it.module || isModuleLicensed(it.module)));
  }

  function renderShell() {
    const p = state.boot.profile || {};
    const u = state.boot.user || {};
    const lic = state.boot.license || {};
    const modes = state.boot.business_modes || [];
    const activeMode = modes.find((m) => m.id === p.business_mode) || { name_en: p.business_mode };
    const navItems = getNavItems();

    return `
      <header class="topbar">
        <div class="topbar-left">
          <button id="toggle-sidebar" class="btn sm" title="Toggle Menu">☰</button>
          <span class="brand-mark">AL</span>
          <span class="shop-title">${esc(p.business_name || "AL POS ERP")}</span>
          <span class="badge">${esc(p.language === "ml" && activeMode.name_ml ? activeMode.name_ml : activeMode.name_en)}</span>
          <span class="badge ${lic.active ? "ok" : "danger"}">${esc(lic.mode === "activated" ? `Licensed · ${lic.days_remaining ?? "∞"}d` : (lic.mode || "").toUpperCase())}</span>
        </div>
        <div class="topbar-right">
          <span class="badge">${esc(u.username)} (${esc(u.role)})</span>
          <button id="btn-lang" class="btn sm">${p.language === "ml" ? "EN" : "മലയാളം"}</button>
          <button id="btn-theme" class="btn sm">${p.theme === "dark" ? "Light" : "Dark"}</button>
          <button id="btn-fullscreen" class="btn sm">F11</button>
          <button id="btn-logout" class="btn sm">Lock</button>
        </div>
      </header>
      <div class="workspace">
        <aside class="sidebar ${state.sidebarCollapsed ? "collapsed" : ""}">
          <nav class="sidebar-nav">
            ${navItems.map((it) => `
              <button class="nav-item ${state.activeRoute === it.id ? "active" : ""}" data-route="${esc(it.id)}">
                <span class="nav-code">${esc(it.code)}</span>
                <span class="nav-label">${esc(it.label)}</span>
              </button>
            `).join("")}
          </nav>
          <div class="sidebar-footer">
            <div>DB: ${esc((state.boot.db_vendor || "sqlite").toUpperCase())}</div>
            <div class="mono" style="margin-top:2px;">${esc((lic.system_id || "").slice(0, 14))}…</div>
          </div>
        </aside>
        <main class="main-pane">
          ${lic.read_only ? `
            <div class="readonly-banner">
              <span>${esc(t("license.read_only"))}</span>
              <button class="btn sm" id="banner-activate">Activate License</button>
            </div>
          ` : ""}
          <div id="view-host" class="scroll-pane"></div>
        </main>
      </div>
    `;
  }

  function bindShellEvents() {
    document.getElementById("toggle-sidebar")?.addEventListener("click", () => {
      state.sidebarCollapsed = !state.sidebarCollapsed;
      render();
    });
    document.querySelectorAll("[data-route]").forEach((el) =>
      el.addEventListener("click", () => {
        state.activeRoute = el.getAttribute("data-route");
        render();
      })
    );
    document.getElementById("banner-activate")?.addEventListener("click", () => {
      state.activeRoute = "licensing";
      render();
    });
    document.getElementById("btn-theme")?.addEventListener("click", async () => {
      const next = state.boot.profile.theme === "dark" ? "light" : "dark";
      try {
        await api("/api/core/profile/", { method: "PATCH", body: JSON.stringify({ theme: next }) });
        await loadBootstrap();
      } catch (_e) {
        applyTheme(next);
        state.boot.profile.theme = next;
        render();
      }
    });
    document.getElementById("btn-lang")?.addEventListener("click", async () => {
      const next = state.boot.profile.language === "ml" ? "en" : "ml";
      try { await api("/api/core/profile/", { method: "PATCH", body: JSON.stringify({ language: next }) }); } catch (_e) {}
      await loadBootstrap(next);
    });
    document.getElementById("btn-fullscreen")?.addEventListener("click", () => {
      if (!document.fullscreenElement) document.documentElement.requestFullscreen?.();
      else document.exitFullscreen?.();
    });
    document.getElementById("btn-logout")?.addEventListener("click", async () => {
      await api("/api/core/auth/logout/", { method: "POST" });
      await loadBootstrap();
    });
  }

  function renderActiveView() {
    const host = document.getElementById("view-host");
    if (!host) return;
    const r = state.activeRoute;
    const isDesktop = (state.boot.profile?.pos_layout || "desktop") === "desktop";
    if (r === "dashboard") renderDashboard(host);
    else if (r === "pos") { if (isDesktop) renderVoucherEntry(host, "sale"); else renderTouchPosBilling(host); }
    else if (r === "sales_history") renderSalesHistory(host);
    else if (r === "purchases") { if (isDesktop) renderVoucherEntry(host, "purchase"); else renderTouchPurchaseView(host); }
    else if (r === "returns") { if (isDesktop) renderVoucherEntry(host, "sales_return"); else renderTouchSalesReturnView(host); }
    else if (r === "products") renderProducts(host);
    else if (r === "categories") renderCategoriesAndUnits(host);
    else if (r === "repacking") renderRepacking(host);
    else if (r === "inventory") renderInventory(host);
    else if (r === "contacts") renderContacts(host);
    else if (r === "expenses") renderExpenses(host);
    else if (r === "reports") renderReports(host);
    else if (r === "labels") renderLabelStudio(host);
    else if (r === "hardware") renderHardware(host);
    else if (r === "integrations") renderIntegrationsHub(host);
    else if (r === "intel") renderSmartInventoryAndOcr(host);
    else if (r === "kds") renderKitchenAndTables(host);
    else if (r === "settings") renderSettings(host);
    else if (r === "licensing") renderLicensing(host);
    else if (r === "users") renderUsers(host);
    else if (r === "backup") renderBackups(host);
  }

  function renderDashboard(host) {
    const p = state.boot.profile;
    const lic = state.boot.license;
    const features = p.enabled_features || {};
    host.innerHTML = `
      <div class="page-header">
        <h2 class="page-title">${esc(t("nav.dashboard"))}</h2>
        <div class="toolbar">
          <button class="btn primary" id="dash-open-pos">Open POS Billing</button>
          <button class="btn" id="dash-add-prod">+ ${esc(t("products.add"))}</button>
          <button class="btn" id="dash-labels">Weight Label Studio</button>
        </div>
      </div>
      <div class="kpi-strip">
        <div class="kpi-box"><div class="kpi-label">Active Business Mode</div><div class="kpi-value">${esc(p.business_mode)}</div></div>
        <div class="kpi-box"><div class="kpi-label">Catalog SKUs</div><div class="kpi-value">${state.products.length}</div></div>
        <div class="kpi-box"><div class="kpi-label">Weight / Variable Items</div><div class="kpi-value">${state.products.filter((x) => x.is_variable_weight || x.allow_fractional_qty).length}</div></div>
        <div class="kpi-box"><div class="kpi-label">Units Configured</div><div class="kpi-value">${state.units.length}</div></div>
        <div class="kpi-box"><div class="kpi-label">License Status</div><div class="kpi-value">${esc((lic.mode || "").toUpperCase())}</div></div>
      </div>
      <div class="grid-2">
        <div class="panel">
          <div class="panel-head"><span>Configured Industry Capabilities</span></div>
          <div class="panel-body">
            <div><strong>Dashboard Widgets:</strong> ${esc((features.dashboard_widgets || []).join(", "))}</div>
            <div style="margin-top:6px;"><strong>Product Fields:</strong> ${esc((features.product_fields || []).join(", "))}</div>
            <div style="margin-top:6px;"><strong>Default Units:</strong> ${esc((features.default_units || []).join(", "))}</div>
            <div style="margin-top:6px;"><strong>Reports Preset:</strong> ${esc((features.reports || []).join(", "))}</div>
          </div>
        </div>
        <div class="panel">
          <div class="panel-head"><span>Machine Identity & License</span></div>
          <div class="panel-body">
            <div><strong>System ID:</strong> <span class="mono">${esc(lic.system_id)}</span></div>
            <div style="margin-top:6px;"><strong>License ID:</strong> <span class="mono">${esc(lic.license_id)}</span></div>
            <div style="margin-top:6px;"><strong>Expiry:</strong> ${esc(lic.permanent ? "Lifetime" : (lic.expires_at || "").slice(0, 10))}</div>
            <div style="margin-top:6px;"><strong>Allowed Modes:</strong> ${esc((lic.allowed_modes || []).join(", "))}</div>
          </div>
        </div>
      </div>
    `;
    document.getElementById("dash-open-pos")?.addEventListener("click", () => { state.activeRoute = "pos"; render(); });
    document.getElementById("dash-add-prod")?.addEventListener("click", () => { state.activeRoute = "products"; render(); });
    document.getElementById("dash-labels")?.addEventListener("click", () => { state.activeRoute = "labels"; render(); });
  }

  /* ==================== UNIVERSAL WEIGHT-BASED POS BILLING ==================== */
  function unitToBaseFactor(unitCode, baseCode) {
    if (!unitCode || !baseCode || unitCode === baseCode) return 1;
    if (unitCode === "g" && baseCode === "kg") return 0.001;
    if (unitCode === "kg" && baseCode === "g") return 1000;
    if (unitCode === "ml" && baseCode === "l") return 0.001;
    if (unitCode === "l" && baseCode === "ml") return 1000;
    if (unitCode === "cm" && baseCode === "m") return 0.01;
    if (unitCode === "m" && baseCode === "cm") return 100;
    return 1;
  }

  function computeCartTotals() {
    let sub = 0;
    for (const item of state.cart) {
      if (item.line_total_override != null && item.line_total_override !== "") {
        sub += Number(item.line_total_override);
      } else {
        const mult = Number(item.unit_factor || 1);
        sub += Number(item.net_qty) * mult * Number(item.unit_price);
      }
    }
    const disc = Math.max(0, Number(state.cartDiscount || 0));
    const grand = Math.max(0, sub - disc);
    return { sub: sub.toFixed(2), disc: disc.toFixed(2), grand: grand.toFixed(2) };
  }

  function addResolvedLineToCart(line) {
    // Merge identical standard items; keep distinct weight/batch lines separate for traceability
    if (line.scan_mode === "standard" && !line.packaged_stock_id) {
      const existing = state.cart.find((c) => c.product_id === line.product_id && c.scan_mode === "standard" && c.variant_id === line.variant_id && c.unit_id === line.unit_id);
      if (existing) {
        existing.gross_qty = (Number(existing.gross_qty) + Number(line.gross_qty)).toFixed(4);
        existing.net_qty = (Number(existing.net_qty) + Number(line.net_qty)).toFixed(4);
        renderActiveView();
        return;
      }
    }
    state.cart.push(line);
    renderActiveView();
  }

  async function handlePosBarcodeScan(rawCode) {
    const code = (rawCode || "").trim();
    if (!code) return;
    try {
      const hit = await api(`/api/grocery/scan/?code=${encodeURIComponent(code)}`);
      if (hit.requires_weight_prompt) {
        openWeightEntryModal(hit.product, hit.barcode_scanned, hit.unit);
        return;
      }
      addResolvedLineToCart({
        product_id: hit.product.id,
        name: hit.product.name + (hit.variant ? ` (${hit.variant.variant_name})` : ""),
        variant_id: hit.variant ? hit.variant.id : null,
        packaged_stock_id: hit.packaged_stock ? hit.packaged_stock.id : null,
        unit_id: hit.unit.id,
        unit_code: hit.unit.code,
        gross_qty: hit.quantity,
        tare_qty: hit.tare_weight || "0.0000",
        net_qty: hit.quantity,
        unit_price: hit.unit_price,
        line_total_override: hit.line_total_override,
        barcode_scanned: hit.barcode_scanned,
        scan_mode: hit.scan_mode,
        allow_fractional: hit.product.allow_fractional_qty || hit.product.is_variable_weight,
      });
      toast(`Added ${hit.product.name} (${hit.quantity} ${hit.unit.code})`);
    } catch (err) {
      toast(err.message, true);
    }
  }

  function openWeightEntryModal(product, scannedBarcode = "", defaultUnit = null, onConfirmCallback = null) {
    const presets = product.quick_weight_presets?.length
      ? product.quick_weight_presets
      : ["0.100", "0.250", "0.500", "1.000", "2.000", "5.000"];
    const baseUnitId = defaultUnit?.id || product.base_unit;
    const baseUnitCode = defaultUnit?.code || product.base_unit_code || "kg";
    const tareInit = product.default_tare_qty || "0.0000";

    const backdrop = document.createElement("div");
    backdrop.className = "modal-backdrop";
    backdrop.innerHTML = `
      <div class="modal" style="width:min(620px, 100%);">
        <div class="modal-head">
          <span>Enter Weight / Fractional Quantity — ${esc(product.name)}</span>
          <button id="w-close" class="btn sm">✕</button>
        </div>
        <div class="modal-body">
          <div class="alert info">
            Rate: <strong>${esc(state.boot.profile.currency_symbol)}${esc(product.retail_price)} / ${esc(baseUnitCode)}</strong> ·
            Available Stock: <strong>${esc(product.stock_qty)} ${esc(product.base_unit_code || baseUnitCode)}</strong>
          </div>
          <div>
            <label style="font-size:11.5px;color:var(--fg-muted);font-weight:600;">Quick Weight Presets (${esc(baseUnitCode)})</label>
            <div class="quick-weights" style="margin-top:4px;">
              ${presets.map((w) => `<button type="button" class="btn sm" data-qwt="${esc(w)}">${esc(w)} ${esc(baseUnitCode)}</button>`).join("")}
            </div>
          </div>
          <div class="grid-3">
            <div class="field"><label>Gross Weight / Qty *</label><input id="w-gross" class="input num" value="1.000" autofocus /></div>
            <div class="field"><label>Tare Weight</label><input id="w-tare" class="input num" value="${esc(tareInit)}" /></div>
            <div class="field">
              <label>Unit</label>
              <select id="w-unit" class="input">
                ${state.units.filter((u) => ["kg","g","l","ml","m","cm","pcs"].includes(u.code) || u.id === baseUnitId).map((u) =>
                  `<option value="${esc(u.id)}" data-code="${esc(u.code)}" ${u.id === baseUnitId ? "selected" : ""}>${esc(u.code)} (${esc(u.name)})</option>`
                ).join("")}
              </select>
            </div>
          </div>
          <div class="scale-box">
            <div style="display:flex;justify-content:space-between;align-items:center;">
              <strong>Digital Weighing Scale (USB / RS232)</strong>
              <button type="button" id="w-scale-read" class="btn sm">Read Live Scale</button>
            </div>
            <div style="display:flex;justify-content:space-between;align-items:center;">
              <span id="w-scale-readout" class="scale-readout">Net: 1.0000 ${esc(baseUnitCode)}</span>
              <span id="w-scale-status" class="badge">Manual / Ready</span>
            </div>
          </div>
          <div class="total-line grand">
            <span>Calculated Line Amount</span>
            <span id="w-line-amt">${esc(state.boot.profile.currency_symbol)}${esc(Number(product.retail_price).toFixed(2))}</span>
          </div>
        </div>
        <div class="modal-foot">
          <button id="w-cancel" class="btn">Cancel</button>
          <button id="w-confirm" class="btn primary">Add Weight to Bill (Enter)</button>
        </div>
      </div>
    `;
    document.body.appendChild(backdrop);

    const grossIn = backdrop.querySelector("#w-gross");
    const tareIn = backdrop.querySelector("#w-tare");
    const unitSel = backdrop.querySelector("#w-unit");
    const readout = backdrop.querySelector("#w-scale-readout");
    const amtEl = backdrop.querySelector("#w-line-amt");
    const statusBadge = backdrop.querySelector("#w-scale-status");

    const recalc = () => {
      const g = Number(grossIn.value || 0);
      const tVal = Number(tareIn.value || 0);
      const net = Math.max(0, g - tVal);
      const uCode = unitSel.selectedOptions[0]?.getAttribute("data-code") || baseUnitCode;
      let mult = 1;
      if (uCode === "g" && baseUnitCode === "kg") mult = 0.001;
      else if (uCode === "kg" && baseUnitCode === "g") mult = 1000;
      else if (uCode === "ml" && baseUnitCode === "l") mult = 0.001;
      else if (uCode === "l" && baseUnitCode === "ml") mult = 1000;
      else if (uCode === "cm" && baseUnitCode === "m") mult = 0.01;
      const amt = net * mult * Number(product.retail_price);
      readout.textContent = `Net: ${net.toFixed(4)} ${uCode}`;
      amtEl.textContent = `${state.boot.profile.currency_symbol}${amt.toFixed(2)}`;
    };

    grossIn.addEventListener("input", recalc);
    tareIn.addEventListener("input", recalc);
    unitSel.addEventListener("change", recalc);
    recalc();

    backdrop.querySelectorAll("[data-qwt]").forEach((btn) =>
      btn.addEventListener("click", () => {
        grossIn.value = btn.getAttribute("data-qwt");
        statusBadge.textContent = "Preset Applied";
        recalc();
      })
    );

    backdrop.querySelector("#w-scale-read").addEventListener("click", async () => {
      try {
        const res = await api("/api/hardware/scale/read/", {
          method: "POST",
          body: JSON.stringify({ tare_weight: tareIn.value || "0" }),
        });
        if (res.connected) {
          grossIn.value = res.gross_weight;
          statusBadge.textContent = res.stable ? "ST · Stable" : "US · Fluctuating";
          statusBadge.className = "badge " + (res.stable ? "ok" : "warn");
          recalc();
        } else {
          statusBadge.textContent = "Manual Fallback";
          statusBadge.className = "badge warn";
          toast(res.message, true);
        }
      } catch (err) { toast(err.message, true); }
    });

    const close = () => backdrop.remove();
    backdrop.querySelector("#w-close").onclick = close;
    backdrop.querySelector("#w-cancel").onclick = close;
    const submit = () => {
      const g = Number(grossIn.value || 0);
      const tVal = Number(tareIn.value || 0);
      if (g <= 0 || g - tVal <= 0) {
        toast("Net weight (Gross - Tare) must be greater than zero.", true);
        return;
      }
      const uCode = unitSel.selectedOptions[0]?.getAttribute("data-code") || baseUnitCode;
      const weightLine = {
        product_id: product.id,
        name: product.name,
        variant_id: null,
        packaged_stock_id: null,
        unit_id: unitSel.value,
        unit_code: uCode,
        unit_factor: unitToBaseFactor(uCode, baseUnitCode),
        gross_qty: g.toFixed(4),
        tare_qty: tVal.toFixed(4),
        net_qty: (g - tVal).toFixed(4),
        unit_price: product.retail_price,
        line_total_override: null,
        barcode_scanned: scannedBarcode || product.primary_barcode || product.sku,
        scan_mode: "common_weight_prompt",
        allow_fractional: true,
      };
      if (onConfirmCallback) onConfirmCallback(weightLine);
      else addResolvedLineToCart(weightLine);
      close();
    };
    backdrop.querySelector("#w-confirm").onclick = submit;
    grossIn.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); submit(); } });
    grossIn.select();
  }

  function renderTouchPosBilling(host) {
    const totals = computeCartTotals();
    const sym = state.boot.profile.currency_symbol;
    host.innerHTML = `
      <div class="page-header">
        <h2 class="page-title">${esc(t("nav.pos"))}</h2>
        <div class="toolbar">
          <input id="pos-customer" class="input" style="width:180px;" value="${esc(state.cartCustomer)}" placeholder="Customer Name" />
          <button id="pos-hold" class="btn sm">Hold Bill</button>
          <button id="pos-clear" class="btn sm">Clear</button>
        </div>
      </div>
      <div class="pos-layout">
        <div class="pos-left">
          <div style="display:flex;gap:6px;">
            <input id="pos-scan-input" class="input mono" style="flex:1;" placeholder="Scan common, fixed-pack, variable-weight (21..) or price (22..) barcode & press Enter..." autofocus />
            <button id="pos-scan-btn" class="btn primary">Scan / Add</button>
          </div>
          <input id="pos-filter" class="input" placeholder="Quick filter products by name or SKU..." />
          <div class="pos-grid" id="pos-grid">
            ${state.products.filter((p) => p.active).map((p) => `
              <button type="button" class="pos-tile" data-add-pid="${esc(p.id)}">
                <strong style="font-size:12.5px;">${esc(p.name)}</strong>
                <span style="font-size:11px;color:var(--fg-muted);">${esc(p.sku)} · Stock: ${esc(p.stock_qty)} ${esc(p.base_unit_code)}</span>
                <span class="tile-price">${esc(sym)}${esc(p.retail_price)} / ${esc(p.base_unit_code)}</span>
              </button>
            `).join("")}
          </div>
        </div>
        <div class="pos-right panel">
          <div class="panel-head"><span>Current Bill (${state.cart.length} items)</span></div>
          <div class="table-wrap" style="border:none;border-radius:0;">
            <table class="erp-table">
              <thead><tr><th>Item</th><th class="num">Net Qty</th><th class="num">Rate</th><th class="num">Total</th><th></th></tr></thead>
              <tbody>
                ${state.cart.map((c, idx) => {
                  const rowTotal = c.line_total_override != null ? Number(c.line_total_override) : Number(c.net_qty) * Number(c.unit_factor || 1) * Number(c.unit_price);
                  return `
                    <tr>
                      <td><strong>${esc(c.name)}</strong><br/><span style="font-size:11px;color:var(--fg-muted);">${esc(c.scan_mode)} · Tare ${esc(c.tare_qty)}</span></td>
                      <td class="num"><input class="input num" style="width:82px;min-height:24px;" data-cart-qty="${idx}" value="${esc(c.net_qty)}" /> ${esc(c.unit_code)}</td>
                      <td class="num">${esc(c.unit_price)}</td>
                      <td class="num"><strong>${rowTotal.toFixed(2)}</strong></td>
                      <td><button class="btn sm" data-cart-del="${idx}">✕</button></td>
                    </tr>
                  `;
                }).join("")}
              </tbody>
            </table>
          </div>
          <div class="pos-totals">
            <div class="total-line"><span>Subtotal</span><span>${esc(sym)}${totals.sub}</span></div>
            <div class="total-line"><span>Invoice Discount</span><input id="pos-disc" class="input num" style="width:90px;min-height:24px;" value="${esc(state.cartDiscount)}" /></div>
            <div class="total-line grand"><span>Payable Total</span><span>${esc(sym)}${totals.grand}</span></div>
            <div style="display:flex;gap:8px;margin-top:4px;">
              <select id="pos-pay-method" class="input" style="flex:1;"><option>Cash</option><option>UPI / GPay</option><option>Card</option><option>Bank Transfer</option></select>
              <input id="pos-paid-amt" class="input num" style="width:120px;" value="${totals.grand}" />
              ${state.boot.feature_matrix?.upi_qr?.active ? `<button id="pos-upi-qr" class="btn">UPI QR</button>` : ""}
              <button id="pos-checkout" class="btn primary" style="flex:1;justify-content:center;">Complete Sale</button>
            </div>
          </div>
        </div>
      </div>
    `;
    const scanIn = document.getElementById("pos-scan-input");
    document.getElementById("pos-scan-btn").onclick = () => handlePosBarcodeScan(scanIn.value);
    scanIn.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); handlePosBarcodeScan(scanIn.value); } });
    document.getElementById("pos-customer").addEventListener("change", (e) => { state.cartCustomer = e.target.value; });
    document.getElementById("pos-filter").addEventListener("input", (e) => {
      const q = e.target.value.toLowerCase();
      document.querySelectorAll("[data-add-pid]").forEach((el) => {
        el.style.display = el.textContent.toLowerCase().includes(q) ? "" : "none";
      });
    });
    document.querySelectorAll("[data-add-pid]").forEach((el) =>
      el.addEventListener("click", () => {
        const p = state.products.find((x) => x.id === el.getAttribute("data-add-pid"));
        if (!p) return;
        if (p.is_variable_weight || p.allow_fractional_qty || ["loose", "weighted", "length"].includes(p.product_type)) {
          openWeightEntryModal(p);
        } else {
          addResolvedLineToCart({
            product_id: p.id, name: p.name, variant_id: null, packaged_stock_id: null,
            unit_id: p.base_unit, unit_code: p.base_unit_code, gross_qty: "1.0000", tare_qty: "0.0000",
            net_qty: "1.0000", unit_price: p.retail_price, line_total_override: null,
            barcode_scanned: p.primary_barcode || p.sku, scan_mode: "standard", allow_fractional: false,
          });
        }
      })
    );
    document.querySelectorAll("[data-cart-qty]").forEach((inp) =>
      inp.addEventListener("change", () => {
        const idx = Number(inp.getAttribute("data-cart-qty"));
        const val = Number(inp.value);
        if (val > 0) {
          state.cart[idx].net_qty = val.toFixed(4);
          state.cart[idx].gross_qty = (val + Number(state.cart[idx].tare_qty || 0)).toFixed(4);
          state.cart[idx].line_total_override = null;
          renderTouchPosBilling(host);
        }
      })
    );
    document.querySelectorAll("[data-cart-del]").forEach((btn) =>
      btn.addEventListener("click", () => { state.cart.splice(Number(btn.getAttribute("data-cart-del")), 1); renderTouchPosBilling(host); })
    );
    document.getElementById("pos-disc")?.addEventListener("change", (e) => { state.cartDiscount = e.target.value; renderTouchPosBilling(host); });
    document.getElementById("pos-clear")?.addEventListener("click", () => { state.cart = []; renderTouchPosBilling(host); });
    document.getElementById("pos-hold")?.addEventListener("click", async () => {
      if (!state.cart.length) return;
      await api("/api/sales/held/", { method: "POST", body: JSON.stringify({ label: state.cartCustomer || "Held Bill", payload: { cart: state.cart } }) });
      state.cart = [];
      toast("Bill put on hold");
      renderTouchPosBilling(host);
    });
    document.getElementById("pos-checkout")?.addEventListener("click", async () => {
      if (!state.cart.length) return toast("Cart is empty", true);
      try {
        const sale = await api("/api/sales/sales/", {
          method: "POST",
          body: JSON.stringify({
            request_id: newUuid(),
            customer_name: state.cartCustomer,
            invoice_discount: state.cartDiscount,
            items: state.cart,
            payments: [{ method: document.getElementById("pos-pay-method").value, amount: document.getElementById("pos-paid-amt").value }],
          }),
        });
        state.cart = [];
        state.cartDiscount = "0.00";
        toast(`Completed ${sale.invoice_number} · Change: ${sym}${sale.change_due}`);
        await loadCatalogData();
        renderTouchPosBilling(host);
      } catch (err) { toast(err.message, true); }
    });
    document.getElementById("pos-upi-qr")?.addEventListener("click", () => openUpiQrModal(totals.grand));
    if (state.boot.feature_matrix?.ws_sync?.active) {
      api("/api/realtime/customer_display/", {
        method: "POST",
        body: JSON.stringify({ type: "cart_snapshot", payload: { items: state.cart, total: totals.grand } }),
      }).catch(() => {});
    }
  }

  async function openUpiQrModal(amountStr) {
    try {
      const qr = await api("/api/sales/upi-qr/", { method: "POST", body: JSON.stringify({ amount: amountStr }) });
      const bd = document.createElement("div");
      bd.className = "modal-backdrop";
      bd.innerHTML = `
        <div class="modal" style="width:min(420px,100%);">
          <div class="modal-head"><span>UPI QR Payment · Ref ${esc(qr.reference)}</span><button id="u-close" class="btn sm">✕</button></div>
          <div class="modal-body" style="align-items:center;text-align:center;">
            <img src="${qr.qr_data_uri}" style="width:200px;height:200px;background:#fff;padding:8px;border-radius:6px;" />
            <div style="font-size:18px;font-weight:700;">Amount: ₹${esc(qr.amount)}</div>
            <div class="mono" style="font-size:12px;">${esc(qr.vpa)}</div>
            <div class="field" style="width:100%;text-align:left;"><label>Enter Verified UTR / RRN Reference *</label><input id="u-utr" class="input mono" placeholder="e.g. 431988120045" /></div>
          </div>
          <div class="modal-foot"><button id="u-cancel" class="btn">Cancel</button><button id="u-verify" class="btn primary">Verify & Complete Sale</button></div>
        </div>
      `;
      document.body.appendChild(bd);
      const close = () => bd.remove();
      bd.querySelector("#u-close").onclick = close;
      bd.querySelector("#u-cancel").onclick = close;
      bd.querySelector("#u-verify").onclick = async () => {
        try {
          const v = await api(`/api/sales/upi-qr/${qr.id}/verify/`, { method: "POST", body: JSON.stringify({ utr_number: bd.querySelector("#u-utr").value.trim() }) });
          const sale = await api("/api/sales/sales/", {
            method: "POST",
            body: JSON.stringify({
              request_id: newUuid(), customer_name: state.cartCustomer, invoice_discount: state.cartDiscount, items: state.cart,
              payments: [{ method: "UPI / GPay", amount: qr.amount, upi_intent_id: v.id }],
            }),
          });
          state.cart = []; state.cartDiscount = "0.00";
          close();
          toast(`UPI Verified (${v.utr_number}) · ${sale.invoice_number}`);
          await loadCatalogData();
          renderActiveView();
        } catch (err) { toast(err.message, true); }
      };
    } catch (err) { toast(err.message, true); }
  }

  /* ==================== CLASSIC DESKTOP VOUCHER GRID (PURCHASE / SALE / SALES RETURN) ==================== */
  async function renderVoucherEntry(host, kind) {
    const today = new Date().toISOString().slice(0, 10);
    const isPurchase = kind === "purchase";
    const isReturn = kind === "sales_return";
    const title = isPurchase ? "Purchase" : isReturn ? "Sales Return" : "Sales Invoice (Desktop Mode)";

    let suppliers = [];
    let origSales = [];
    if (isPurchase) suppliers = await api("/api/intel/suppliers/").catch(() => []);
    if (isReturn) origSales = await api("/api/sales/sales/").catch(() => []);

    const vState = {
      docNo: "AUTO",
      docDate: today,
      extNo: "",
      extDate: today,
      poNo: "",
      reverseCharge: "no",
      partyId: suppliers[0]?.id || "",
      partyName: isPurchase ? (suppliers[0]?.name || "") : "Walk-in Customer",
      address: suppliers[0]?.address || "",
      city: suppliers[0]?.city || "",
      contactNo: suppliers[0]?.phone || "",
      gstin: suppliers[0]?.gst_number || "",
      balance: suppliers[0]?.balance || "0.00",
      invoiceType: "intra_state",
      payMode: isPurchase ? "Credit" : "Cash",
      godown: "Main Godown",
      origSaleId: "",
      cess: "0.00",
      freight: "0.00",
      roundOff: "0.00",
      tcs: "0.00",
      rows: [{ product_id: "", code: "", name: "", unit_id: "", unit_code: "pcs", qty: "1.0000", mrp: "0.00", rate: "0.00", disc_pct: "0.00", disc_amt: "0.00", gst_rate: "0.00", stock: "-" }],
      focusedRow: 0,
    };

    const calcLine = (r) => {
      const q = Number(r.qty || 0);
      const rate = Number(r.rate || 0);
      const gross = q * rate;
      const dPct = Number(r.disc_pct || 0);
      const dAmt = dPct > 0 ? (gross * dPct / 100) : Number(r.disc_amt || 0);
      const taxable = Math.max(0, gross - dAmt);
      const gstAmt = taxable * Number(r.gst_rate || 0) / 100;
      return { gross, dAmt, taxable, gstAmt };
    };

    const draw = () => {
      let sumTaxable = 0, sumCgst = 0, sumSgst = 0, sumIgst = 0, sumDisc = 0;
      const inter = vState.invoiceType === "inter_state";
      vState.rows.forEach((r) => {
        if (!r.product_id) return;
        const c = calcLine(r);
        sumTaxable += c.taxable;
        sumDisc += c.dAmt;
        if (inter) sumIgst += c.gstAmt;
        else { sumCgst += c.gstAmt / 2; sumSgst += c.gstAmt / 2; }
      });
      const cess = Number(vState.cess || 0);
      const freight = Number(vState.freight || 0);
      const roundOff = Number(vState.roundOff || 0);
      const tcs = Number(vState.tcs || 0);
      const invVal = sumTaxable + sumCgst + sumSgst + sumIgst + cess + freight + roundOff;
      const netPayable = invVal + tcs;
      const fRow = vState.rows[vState.focusedRow] || {};

      host.innerHTML = `
        <div class="voucher-shell">
          <div class="voucher-titlebar">
            <span>${esc(title)}</span>
            <span style="font-size:11.5px;font-weight:400;">Enter/Tab navigates cells · Desktop Voucher Grid</span>
          </div>
          <div class="voucher-hdr">
            <div class="v-col">
              <div class="v-row"><label>${isPurchase ? "Purchase No" : isReturn ? "Return No" : "Invoice No"}</label><input class="input mono" value="${esc(vState.docNo)}" readonly /></div>
              <div class="v-row"><label>${isPurchase ? "Purchase Dt" : "Voucher Dt"}</label><input id="v-doc-dt" type="date" class="input" value="${esc(vState.docDate)}" /></div>
              <div class="v-row"><label>${isReturn ? "Orig Invoice" : "Invoice No"}</label>${isReturn
                ? `<select id="v-orig-sale" class="input"><option value="">Direct Return</option>${origSales.map((s) => `<option value="${esc(s.id)}" ${vState.origSaleId===s.id?"selected":""}>${esc(s.invoice_number)} (${esc(s.total)})</option>`).join("")}</select>`
                : `<input id="v-ext-no" class="input mono" value="${esc(vState.extNo)}" placeholder="Bill / Inv No" />`}</div>
              <div class="v-row"><label>${isPurchase ? "Invoice Dt" : "Ref Dt"}</label><input id="v-ext-dt" type="date" class="input" value="${esc(vState.extDate)}" /></div>
              <div class="v-row"><label>${isPurchase ? "P.O. No." : "Order / Reason"}</label><input id="v-po" class="input" value="${esc(vState.poNo)}" placeholder="<Press F12 or type>" /></div>
            </div>
            <div class="v-col">
              <div class="v-row">
                <label>${isPurchase ? "Supplier" : "Customer"}</label>
                <div style="display:flex;gap:4px;">
                  ${isPurchase
                    ? `<select id="v-sup-sel" class="input" style="flex:1;"><option value="">Cash / Unregistered</option>${suppliers.map((s) => `<option value="${esc(s.id)}" ${vState.partyId===s.id?"selected":""}>${esc(s.name)}</option>`).join("")}</select><button id="v-sup-add" type="button" class="btn sm primary" title="Quick Add Supplier">+</button>`
                    : `<input id="v-party-name" class="input" style="flex:1;" value="${esc(vState.partyName)}" />`}
                </div>
              </div>
              <div class="v-row"><label>Address</label><input id="v-addr" class="input" value="${esc(vState.address)}" /></div>
              <div class="v-row"><label>City</label><input id="v-city" class="input" value="${esc(vState.city)}" /></div>
              <div class="v-row"><label>Contact No.</label><input id="v-phone" class="input" value="${esc(vState.contactNo)}" /></div>
              <div class="v-row"><label>GSTIN</label><input id="v-gstin" class="input mono" value="${esc(vState.gstin)}" /></div>
            </div>
            <div class="v-col">
              <div class="v-row"><label>A/c Balance</label><input class="input num mono" value="${esc(vState.balance)} Cr." readonly /></div>
              <div class="v-row"><label>Invoice Type</label><select id="v-inv-type" class="input"><option value="intra_state" ${!inter?"selected":""}>Intra State Invoice</option><option value="inter_state" ${inter?"selected":""}>Inter State Invoice</option></select></div>
              <div class="v-row"><label>Reverse Charge</label><select id="v-rcm" class="input"><option value="no" ${vState.reverseCharge==="no"?"selected":""}>No</option><option value="yes" ${vState.reverseCharge==="yes"?"selected":""}>Yes</option></select></div>
              <div class="v-row"><label>${isReturn ? "Refund Mode" : "Payment Mode"}</label><select id="v-pay-mode" class="input">${["Credit","Cash","UPI / GPay","Card","Bank Transfer"].map((m)=>`<option ${vState.payMode===m?"selected":""}>${m}</option>`).join("")}</select></div>
              <div class="v-row"><label>Godown</label><input id="v-godown" class="input" value="${esc(vState.godown)}" /></div>
            </div>
          </div>

          <datalist id="v-prod-list">
            ${state.products.filter((p) => p.active).map((p) => `<option value="${esc(p.sku)}">${esc(p.name)} (${esc(p.primary_barcode || p.sku)})</option>`).join("")}
          </datalist>

          <div class="voucher-grid-wrap">
            <table class="v-grid">
              <thead>
                <tr>
                  <th style="width:34px;">#</th>
                  <th style="width:130px;">Item Code / Scan</th>
                  <th>Description</th>
                  <th style="width:74px;">Unit</th>
                  <th style="width:82px;" class="num">Qty</th>
                  <th style="width:84px;" class="num">MRP</th>
                  <th style="width:88px;" class="num">Rate</th>
                  <th style="width:62px;" class="num">Disc%</th>
                  <th style="width:78px;" class="num">Disc (Amt)</th>
                  <th style="width:60px;" class="num">GST%</th>
                  <th style="width:98px;" class="num">Taxable Value</th>
                  <th style="width:32px;"></th>
                </tr>
              </thead>
              <tbody>
                ${vState.rows.map((r, i) => {
                  const calc = calcLine(r);
                  return `
                    <tr>
                      <td class="v-cell-pad">${i + 1}${i === vState.rows.length - 1 ? "*" : ""}</td>
                      <td><input class="cell-in mono" list="v-prod-list" data-vr="${i}" data-vf="code" value="${esc(r.code)}" placeholder="SKU / Barcode" /></td>
                      <td><input class="cell-in" data-vr="${i}" data-vf="name" value="${esc(r.name)}" /></td>
                      <td><select class="cell-in" data-vr="${i}" data-vf="unit_id">${state.units.map((u) => `<option value="${esc(u.id)}" ${r.unit_id===u.id?"selected":""}>${esc(u.code)}</option>`).join("")}</select></td>
                      <td><input class="cell-in num" data-vr="${i}" data-vf="qty" value="${esc(r.qty)}" /></td>
                      <td><input class="cell-in num" data-vr="${i}" data-vf="mrp" value="${esc(r.mrp)}" /></td>
                      <td><input class="cell-in num" data-vr="${i}" data-vf="rate" value="${esc(r.rate)}" /></td>
                      <td><input class="cell-in num" data-vr="${i}" data-vf="disc_pct" value="${esc(r.disc_pct)}" /></td>
                      <td><input class="cell-in num" data-vr="${i}" data-vf="disc_amt" value="${esc(calc.dAmt.toFixed(2))}" /></td>
                      <td><input class="cell-in num" data-vr="${i}" data-vf="gst_rate" value="${esc(r.gst_rate)}" /></td>
                      <td class="v-cell-pad num"><strong>${calc.taxable.toFixed(2)}</strong></td>
                      <td class="v-cell-pad"><button type="button" class="btn sm" data-vr-del="${i}" style="padding:1px 5px;">✕</button></td>
                    </tr>`;
                }).join("")}
              </tbody>
            </table>
          </div>

          <div class="voucher-footer">
            <div class="v-sum-row">
              <div class="v-sum-field"><label>Taxable Amt</label><input readonly value="${sumTaxable.toFixed(2)}" /></div>
              <div class="v-sum-field"><label>CGST</label><input readonly value="${sumCgst.toFixed(2)}" /></div>
              <div class="v-sum-field"><label>SGST</label><input readonly value="${sumSgst.toFixed(2)}" /></div>
              <div class="v-sum-field"><label>IGST</label><input readonly value="${sumIgst.toFixed(2)}" /></div>
              <div class="v-sum-field"><label>Cess</label><input id="v-cess" value="${esc(vState.cess)}" /></div>
              <div class="v-sum-field"><label>Disc</label><input readonly value="${sumDisc.toFixed(2)}" /></div>
              <div class="v-sum-field"><label>Freight</label><input id="v-freight" value="${esc(vState.freight)}" /></div>
            </div>
            <div class="v-sum-row" style="justify-content:space-between;">
              <div class="v-sum-row">
                <button id="v-refresh" type="button" class="btn sm">Refresh</button>
                <div class="v-sum-field"><label>Round Off</label><input id="v-round" value="${esc(vState.roundOff)}" /></div>
                <div class="v-sum-field"><label>Invoice Value</label><input readonly value="${invVal.toFixed(2)}" /></div>
                <div class="v-sum-field"><label>IT TCS</label><input id="v-tcs" value="${esc(vState.tcs)}" /></div>
                <div class="v-sum-field"><label>Net Payable</label><input class="net-pay" readonly value="${netPayable.toFixed(2)}" /></div>
              </div>
              <div class="v-sum-row">
                ${!isPurchase && !isReturn && state.boot.feature_matrix?.upi_qr?.active ? `<button id="v-upi" type="button" class="btn sm">UPI QR</button>` : ""}
                <button id="v-barcode-btn" type="button" class="btn sm">Print Barcode</button>
                <button id="v-save" type="button" class="btn sm primary">Save (F9)</button>
                <button id="v-close" type="button" class="btn sm">Close</button>
              </div>
            </div>
          </div>
          <div class="voucher-statusbar">
            <span>Item: ${esc(fRow.code || "-")} | ${esc(fRow.name || "Select item code")}, Stock: ${esc(fRow.stock || "-")}, Location/Bin No.: ${esc(vState.godown)}</span>
            <span id="v-hist-link" style="cursor:pointer;text-decoration:underline;">History</span>
          </div>
        </div>
      `;

      const bindField = (id, key) => {
        document.getElementById(id)?.addEventListener("change", (e) => { vState[key] = e.target.value; });
      };
      bindField("v-doc-dt", "docDate");
      bindField("v-ext-no", "extNo");
      bindField("v-ext-dt", "extDate");
      bindField("v-po", "poNo");
      bindField("v-addr", "address");
      bindField("v-city", "city");
      bindField("v-phone", "contactNo");
      bindField("v-gstin", "gstin");
      bindField("v-godown", "godown");
      bindField("v-pay-mode", "payMode");
      bindField("v-rcm", "reverseCharge");
      bindField("v-party-name", "partyName");

      document.getElementById("v-inv-type")?.addEventListener("change", (e) => { vState.invoiceType = e.target.value; draw(); });
      ["v-cess", "v-freight", "v-round", "v-tcs"].forEach((id) => {
        const map = { "v-cess": "cess", "v-freight": "freight", "v-round": "roundOff", "v-tcs": "tcs" };
        document.getElementById(id)?.addEventListener("change", (e) => { vState[map[id]] = e.target.value; draw(); });
      });

      document.getElementById("v-sup-sel")?.addEventListener("change", (e) => {
        const s = suppliers.find((x) => x.id === e.target.value);
        vState.partyId = e.target.value;
        vState.partyName = s?.name || "";
        vState.address = s?.address || "";
        vState.city = s?.city || "";
        vState.contactNo = s?.phone || "";
        vState.gstin = s?.gst_number || "";
        vState.balance = s?.balance || "0.00";
        draw();
      });
      document.getElementById("v-sup-add")?.addEventListener("click", () => openQuickSupplierModal(() => renderVoucherEntry(host, kind)));

      document.getElementById("v-orig-sale")?.addEventListener("change", (e) => {
        vState.origSaleId = e.target.value;
        const orig = origSales.find((s) => s.id === vState.origSaleId);
        if (orig) {
          vState.partyName = orig.customer_name;
          vState.rows = (orig.items || []).map((it) => ({
            product_id: it.product, code: it.sku, name: it.name, unit_id: state.units.find((u) => u.code === it.unit_code)?.id || "",
            unit_code: it.unit_code, qty: it.net_qty, mrp: it.unit_price, rate: it.unit_price,
            disc_pct: "0.00", disc_amt: "0.00", gst_rate: "0.00", stock: "-",
          }));
          vState.rows.push({ product_id: "", code: "", name: "", unit_id: "", unit_code: "pcs", qty: "1.0000", mrp: "0.00", rate: "0.00", disc_pct: "0.00", disc_amt: "0.00", gst_rate: "0.00", stock: "-" });
        }
        draw();
      });

      const resolveRowCode = async (idx, val) => {
        const clean = (val || "").trim();
        if (!clean) return;
        let hit = state.products.find((p) => p.sku.toLowerCase() === clean.toLowerCase() || (p.primary_barcode || "").toLowerCase() === clean.toLowerCase());
        let qtyOverride = null;
        if (!hit) {
          try {
            const scanned = await api(`/api/grocery/scan/?code=${encodeURIComponent(clean)}`);
            hit = scanned.product;
            if (!scanned.requires_weight_prompt) qtyOverride = scanned.quantity;
            else {
              openWeightEntryModal(hit, clean, scanned.unit, (wline) => {
                vState.rows[idx] = {
                  product_id: hit.id, code: hit.sku, name: hit.name, unit_id: wline.unit_id, unit_code: wline.unit_code,
                  qty: wline.net_qty, mrp: hit.mrp, rate: isPurchase ? hit.purchase_price : hit.retail_price,
                  disc_pct: "0.00", disc_amt: "0.00", gst_rate: hit.gst_rate, stock: hit.stock_qty,
                };
                if (idx === vState.rows.length - 1) vState.rows.push({ product_id: "", code: "", name: "", unit_id: "", unit_code: "pcs", qty: "1.0000", mrp: "0.00", rate: "0.00", disc_pct: "0.00", disc_amt: "0.00", gst_rate: "0.00", stock: "-" });
                draw();
              });
              return;
            }
          } catch (_e) {}
        }
        if (hit) {
          if (!isPurchase && !isReturn && (hit.is_variable_weight || hit.allow_fractional_qty) && qtyOverride === null) {
            openWeightEntryModal(hit, clean, null, (wline) => {
              vState.rows[idx] = {
                product_id: hit.id, code: hit.sku, name: hit.name, unit_id: wline.unit_id, unit_code: wline.unit_code,
                qty: wline.net_qty, mrp: hit.mrp, rate: hit.retail_price,
                disc_pct: "0.00", disc_amt: "0.00", gst_rate: hit.gst_rate, stock: hit.stock_qty,
              };
              if (idx === vState.rows.length - 1) vState.rows.push({ product_id: "", code: "", name: "", unit_id: "", unit_code: "pcs", qty: "1.0000", mrp: "0.00", rate: "0.00", disc_pct: "0.00", disc_amt: "0.00", gst_rate: "0.00", stock: "-" });
              draw();
            });
            return;
          }
          vState.rows[idx] = {
            product_id: hit.id, code: hit.sku, name: hit.name, unit_id: hit.base_unit, unit_code: hit.base_unit_code,
            qty: qtyOverride || "1.0000", mrp: hit.mrp, rate: isPurchase ? hit.purchase_price : hit.retail_price,
            disc_pct: "0.00", disc_amt: "0.00", gst_rate: hit.gst_rate, stock: hit.stock_qty,
          };
          if (idx === vState.rows.length - 1) vState.rows.push({ product_id: "", code: "", name: "", unit_id: "", unit_code: "pcs", qty: "1.0000", mrp: "0.00", rate: "0.00", disc_pct: "0.00", disc_amt: "0.00", gst_rate: "0.00", stock: "-" });
          draw();
        }
      };

      host.querySelectorAll("[data-vr]").forEach((el) => {
        const idx = Number(el.getAttribute("data-vr"));
        const field = el.getAttribute("data-vf");
        el.addEventListener("focus", () => { vState.focusedRow = idx; });
        el.addEventListener("change", () => {
          if (field === "code") resolveRowCode(idx, el.value);
          else {
            vState.rows[idx][field] = el.value;
            if (field === "disc_pct" && Number(el.value) > 0) vState.rows[idx].disc_amt = "0.00";
            draw();
          }
        });
      });

      host.querySelectorAll("[data-vr-del]").forEach((btn) =>
        btn.addEventListener("click", () => {
          const idx = Number(btn.getAttribute("data-vr-del"));
          if (vState.rows.length > 1) { vState.rows.splice(idx, 1); draw(); }
        })
      );

      document.getElementById("v-refresh")?.addEventListener("click", async () => { await loadCatalogData(); draw(); });
      document.getElementById("v-barcode-btn")?.addEventListener("click", () => { state.activeRoute = "labels"; render(); });
      document.getElementById("v-close")?.addEventListener("click", () => { state.activeRoute = "dashboard"; render(); });
      document.getElementById("v-hist-link")?.addEventListener("click", async () => {
        if (isPurchase) {
          const hist = await api("/api/intel/purchases/");
          toast(`Total Purchases recorded: ${hist.length}`);
        } else if (isReturn) {
          const hist = await api("/api/sales/returns/");
          toast(`Total Sales Returns recorded: ${hist.length}`);
        } else {
          const hist = await api("/api/sales/sales/");
          toast(`Total Sales Invoices: ${hist.length}`);
        }
      });

      document.getElementById("v-save")?.addEventListener("click", async () => {
        const validRows = vState.rows.filter((r) => r.product_id);
        if (!validRows.length) return toast("Add at least one item row first.", true);
        try {
          if (isPurchase) {
            const res = await api("/api/intel/purchases/", {
              method: "POST",
              body: JSON.stringify({
                request_id: newUuid(),
                supplier: vState.partyId || null,
                supplier_name: vState.partyName,
                invoice_number: vState.extNo,
                purchase_date: vState.docDate,
                invoice_date: vState.extDate,
                po_number: vState.poNo,
                invoice_type: vState.invoiceType,
                reverse_charge: vState.reverseCharge === "yes",
                payment_method: vState.payMode,
                godown: vState.godown,
                freight: vState.freight,
                round_off: vState.roundOff,
                tcs_amount: vState.tcs,
                cess_total: vState.cess,
                items: validRows.map((r) => ({
                  product_id: r.product_id, unit_id: r.unit_id, raw_description: r.name,
                  quantity: r.qty, mrp: r.mrp, unit_cost: r.rate,
                  discount_pct: r.disc_pct, discount_amt: r.disc_amt, gst_rate: r.gst_rate,
                })),
              }),
            });
            toast(`Saved ${res.purchase_number} · Net Payable: ₹${res.total_amount}`);
          } else if (isReturn) {
            const res = await api("/api/sales/returns/", {
              method: "POST",
              body: JSON.stringify({
                request_id: newUuid(),
                original_sale: vState.origSaleId || null,
                customer_name: vState.partyName,
                invoice_type: vState.invoiceType,
                refund_method: vState.payMode,
                round_off: vState.roundOff,
                reason: vState.poNo || "Customer return",
                items: validRows.map((r) => ({
                  product_id: r.product_id, unit_id: r.unit_id, quantity: r.qty, unit_price: r.rate, gst_rate: r.gst_rate,
                })),
              }),
            });
            toast(`Saved ${res.return_number} · Refund: ₹${res.total_refund}`);
          } else {
            const res = await api("/api/sales/sales/", {
              method: "POST",
              body: JSON.stringify({
                request_id: newUuid(),
                customer_name: vState.partyName,
                inter_state: inter,
                items: validRows.map((r) => ({
                  product_id: r.product_id, unit_id: r.unit_id, gross_qty: r.qty, tare_qty: "0",
                  unit_price: r.rate, discount_amount: calcLine(r).dAmt.toFixed(2), barcode_scanned: r.code, scan_mode: "desktop_voucher",
                })),
                payments: [{ method: vState.payMode, amount: netPayable.toFixed(2) }],
              }),
            });
            toast(`Saved ${res.invoice_number} · Total: ₹${res.total}`);
          }
          await loadCatalogData();
          renderVoucherEntry(host, kind);
        } catch (err) { toast(err.message, true); }
      });
    };
    draw();
  }

  function openQuickSupplierModal(onSaved) {
    const bd = document.createElement("div");
    bd.className = "modal-backdrop";
    bd.innerHTML = `
      <div class="modal" style="width:min(480px,100%);">
        <div class="modal-head"><span>New Supplier</span><button id="qs-close" class="btn sm">✕</button></div>
        <div class="modal-body">
          <div class="grid-2">
            <div class="field"><label>Supplier Name *</label><input id="qs-name" class="input" /></div>
            <div class="field"><label>GSTIN</label><input id="qs-gst" class="input mono" /></div>
            <div class="field"><label>Phone</label><input id="qs-phone" class="input" /></div>
            <div class="field"><label>City</label><input id="qs-city" class="input" /></div>
          </div>
          <div class="field"><label>Address</label><input id="qs-addr" class="input" /></div>
        </div>
        <div class="modal-foot"><button id="qs-cancel" class="btn">Cancel</button><button id="qs-save" class="btn primary">Save Supplier</button></div>
      </div>
    `;
    document.body.appendChild(bd);
    const close = () => bd.remove();
    bd.querySelector("#qs-close").onclick = close;
    bd.querySelector("#qs-cancel").onclick = close;
    bd.querySelector("#qs-save").onclick = async () => {
      try {
        await api("/api/intel/suppliers/", {
          method: "POST",
          body: JSON.stringify({
            name: bd.querySelector("#qs-name").value.trim(),
            gst_number: bd.querySelector("#qs-gst").value.trim(),
            phone: bd.querySelector("#qs-phone").value.trim(),
            city: bd.querySelector("#qs-city").value.trim(),
            address: bd.querySelector("#qs-addr").value.trim(),
          }),
        });
        toast("Supplier created");
        close();
        onSaved();
      } catch (err) { toast(err.message, true); }
    };
  }

  async function renderTouchPurchaseView(host) {
    const suppliers = await api("/api/intel/suppliers/").catch(() => []);
    host.innerHTML = `
      <div class="page-header"><h2 class="page-title">Purchase Entry (Touch Mode)</h2></div>
      <div class="panel"><div class="panel-body">
        <div class="grid-2">
          <div class="field"><label>Supplier</label><select id="tp-sup" class="input">${suppliers.map((s) => `<option value="${esc(s.id)}">${esc(s.name)}</option>`).join("")}<option value="">Walk-in Supplier</option></select></div>
          <div class="field"><label>Payment Mode</label><select id="tp-pay" class="input"><option>Cash</option><option>UPI / GPay</option><option>Credit</option></select></div>
          <div class="field"><label>Product</label><select id="tp-prod" class="input">${state.products.map((p) => `<option value="${esc(p.id)}">${esc(p.name)}</option>`).join("")}</select></div>
          <div class="field"><label>Qty</label><input id="tp-qty" class="input num" value="1" /></div>
          <div class="field"><label>Rate</label><input id="tp-rate" class="input num" value="0" /></div>
        </div>
        <button id="tp-save" class="btn primary" style="margin-top:10px;">Save Touch Purchase</button>
      </div></div>`;
    document.getElementById("tp-save")?.addEventListener("click", async () => {
      try {
        const pid = document.getElementById("tp-prod").value;
        const p = state.products.find((x) => x.id === pid);
        const r = await api("/api/intel/purchases/", {
          method: "POST",
          body: JSON.stringify({
            request_id: newUuid(), supplier: document.getElementById("tp-sup").value || null,
            payment_method: document.getElementById("tp-pay").value,
            items: [{ product_id: pid, unit_id: p.base_unit, quantity: document.getElementById("tp-qty").value, unit_cost: document.getElementById("tp-rate").value }],
          }),
        });
        toast(`Saved ${r.purchase_number}`); await loadCatalogData();
      } catch (err) { toast(err.message, true); }
    });
  }

  function renderTouchSalesReturnView(host) {
    host.innerHTML = `
      <div class="page-header"><h2 class="page-title">Sales Return (Touch Mode)</h2></div>
      <div class="panel"><div class="panel-body">
        <div class="grid-3">
          <div class="field"><label>Product</label><select id="tr-prod" class="input">${state.products.map((p) => `<option value="${esc(p.id)}">${esc(p.name)}</option>`).join("")}</select></div>
          <div class="field"><label>Return Qty</label><input id="tr-qty" class="input num" value="1" /></div>
          <div class="field"><label>Refund Method</label><select id="tr-pay" class="input"><option>Cash</option><option>UPI / GPay</option></select></div>
        </div>
        <button id="tr-save" class="btn primary" style="margin-top:10px;">Complete Return</button>
      </div></div>`;
    document.getElementById("tr-save")?.addEventListener("click", async () => {
      try {
        const pid = document.getElementById("tr-prod").value;
        const p = state.products.find((x) => x.id === pid);
        const r = await api("/api/sales/returns/", {
          method: "POST",
          body: JSON.stringify({ request_id: newUuid(), refund_method: document.getElementById("tr-pay").value, items: [{ product_id: pid, unit_id: p.base_unit, quantity: document.getElementById("tr-qty").value, unit_price: p.retail_price, gst_rate: p.gst_rate }] }),
        });
        toast(`Saved ${r.return_number}`); await loadCatalogData();
      } catch (err) { toast(err.message, true); }
    });
  }

  /* ==================== PRODUCTS + FIXED PACK BARCODES ==================== */
  function renderProducts(host) {
    host.innerHTML = `
      <div class="page-header">
        <h2 class="page-title">${esc(t("products.title"))} (${state.products.length})</h2>
        <div class="toolbar">
          <input id="prod-search" class="input" style="width:260px;" placeholder="${esc(t("products.search"))}" />
          <select id="prod-type-filter" class="input">
            <option value="">All Types</option>
            ${["standard","variant","loose","packaged","weighted","length","serialized","service","bundle","composite","recipe"].map((x)=>`<option value="${x}">${x}</option>`).join("")}
          </select>
          <button id="prod-new-btn" class="btn primary">+ ${esc(t("products.add"))}</button>
        </div>
      </div>
      <div class="table-wrap">
        <table class="erp-table">
          <thead>
            <tr>
              <th>SKU</th><th>PLU</th><th>Barcode</th><th>Name</th><th>Type</th><th>Mode</th><th>Unit</th>
              <th class="num">Retail</th><th class="num">Wholesale</th><th class="num">GST%</th><th class="num">Stock</th><th>Status</th>
            </tr>
          </thead>
          <tbody id="prod-tbody"></tbody>
        </table>
      </div>
    `;
    const drawRows = () => {
      const q = (document.getElementById("prod-search")?.value || "").toLowerCase();
      const ft = document.getElementById("prod-type-filter")?.value || "";
      const rows = state.products.filter((p) => {
        if (ft && p.product_type !== ft) return false;
        if (!q) return true;
        return [p.name, p.name_ml, p.sku, p.plu_code, p.primary_barcode, p.hsn_sac].some((v) => String(v || "").toLowerCase().includes(q));
      });
      const tbody = document.getElementById("prod-tbody");
      tbody.innerHTML = rows.map((p) => `
        <tr data-pid="${esc(p.id)}">
          <td class="mono">${esc(p.sku)}</td>
          <td class="mono">${esc(p.plu_code || "-")}</td>
          <td class="mono">${esc(p.primary_barcode || "-")}</td>
          <td><strong>${esc(p.name)}</strong>${p.is_variable_weight ? ` <span class="badge ok">Weight</span>` : ""}${p.barcodes?.length > 1 ? ` <span class="badge">${p.barcodes.length} bc</span>` : ""}</td>
          <td>${esc(p.product_type)}</td>
          <td>${esc(p.inventory_mode)}</td>
          <td>${esc(p.base_unit_code)}</td>
          <td class="num">${esc(p.retail_price)}</td>
          <td class="num">${esc(p.wholesale_price)}</td>
          <td class="num">${esc(p.gst_rate)}%</td>
          <td class="num">${esc(p.stock_qty)}</td>
          <td><span class="badge ${p.active ? "ok" : "warn"}">${p.active ? "Active" : "Archived"}</span></td>
        </tr>
      `).join("");
      tbody.querySelectorAll("tr").forEach((tr) => tr.addEventListener("dblclick", () => openProductModal(tr.getAttribute("data-pid"))));
    };
    drawRows();
    document.getElementById("prod-search")?.addEventListener("input", drawRows);
    document.getElementById("prod-type-filter")?.addEventListener("change", drawRows);
    document.getElementById("prod-new-btn")?.addEventListener("click", () => openProductModal(null));
  }

  async function openProductModal(productId) {
    const prod = productId ? await api(`/api/catalog/products/${productId}/`) : null;
    const backdrop = document.createElement("div");
    backdrop.className = "modal-backdrop";
    backdrop.innerHTML = `
      <div class="modal">
        <div class="modal-head">
          <span>${prod ? `Edit Product — ${esc(prod.name)}` : esc(t("products.add"))}</span>
          <button id="m-close" class="btn sm">✕</button>
        </div>
        <div class="modal-body">
          <div class="grid-3">
            <div class="field"><label>Name *</label><input id="p-name" class="input" value="${esc(prod?.name || "")}" /></div>
            <div class="field"><label>Name (Malayalam)</label><input id="p-name-ml" class="input" value="${esc(prod?.name_ml || "")}" /></div>
            <div class="field"><label>SKU *</label><input id="p-sku" class="input mono" value="${esc(prod?.sku || "")}" /></div>
            <div class="field"><label>Common Primary Barcode</label><input id="p-barcode" class="input mono" value="${esc(prod?.primary_barcode || "")}" /></div>
            <div class="field"><label>Scale PLU Code (e.g. 00101)</label><input id="p-plu" class="input mono" value="${esc(prod?.plu_code || "")}" /></div>
            <div class="field">
              <label>Product Type</label>
              <select id="p-type" class="input">
                ${["standard","variant","loose","packaged","weighted","length","serialized","service","bundle","composite","recipe"].map((pt) => `<option value="${pt}" ${prod?.product_type === pt ? "selected" : ""}>${pt}</option>`).join("")}
              </select>
            </div>
            <div class="field">
              <label>Base Unit</label>
              <select id="p-unit" class="input">${state.units.map((u) => `<option value="${esc(u.id)}" ${prod?.base_unit === u.id ? "selected" : ""}>${esc(u.code)} (${esc(u.name)})</option>`).join("")}</select>
            </div>
            <div class="field">
              <label>Inventory Mode</label>
              <select id="p-inv-mode" class="input">
                <option value="bulk_only" ${prod?.inventory_mode === "bulk_only" ? "selected" : ""}>Bulk Only</option>
                <option value="packaged" ${prod?.inventory_mode === "packaged" ? "selected" : ""}>Packaged Only</option>
                <option value="hybrid" ${prod?.inventory_mode === "hybrid" ? "selected" : ""}>Hybrid (Bulk + Packaged Repack)</option>
              </select>
            </div>
            <div class="field"><label>HSN / SAC</label><input id="p-hsn" class="input mono" value="${esc(prod?.hsn_sac || "")}" /></div>
            <div class="field"><label>Purchase Price</label><input id="p-cost" class="input num" value="${esc(prod?.purchase_price || "0.00")}" /></div>
            <div class="field"><label>Retail Price (per Base Unit)</label><input id="p-retail" class="input num" value="${esc(prod?.retail_price || "0.00")}" /></div>
            <div class="field"><label>Wholesale Price</label><input id="p-wholesale" class="input num" value="${esc(prod?.wholesale_price || "0.00")}" /></div>
            <div class="field"><label>MRP</label><input id="p-mrp" class="input num" value="${esc(prod?.mrp || "0.00")}" /></div>
            <div class="field"><label>GST %</label><input id="p-gst" class="input num" value="${esc(prod?.gst_rate || "0.00")}" /></div>
            <div class="field"><label>Stock Qty</label><input id="p-stock" class="input num" value="${esc(prod?.stock_qty || "0.0000")}" /></div>
            <div class="field"><label>Default Tare Weight</label><input id="p-tare" class="input num" value="${esc(prod?.default_tare_qty || "0.0000")}" /></div>
          </div>
          <div style="display:flex;gap:18px;flex-wrap:wrap;">
            <label><input id="p-var-wt" type="checkbox" ${prod?.is_variable_weight ? "checked" : ""} /> Prompt Weight Popup on Common Barcode Scan</label>
            <label><input id="p-frac" type="checkbox" ${prod?.allow_fractional_qty ? "checked" : ""} /> Allow Fractional Quantities</label>
          </div>
          ${prod ? `
            <div class="panel">
              <div class="panel-head"><span>Fixed-Weight Packaging Barcodes (${prod.barcodes?.length || 0})</span></div>
              <div class="panel-body">
                <div style="display:flex;gap:6px;margin-bottom:8px;">
                  <input id="fb-code" class="input mono" placeholder="Pack Barcode" />
                  <input id="fb-wt" class="input num" style="width:100px;" placeholder="Weight e.g. 0.500" />
                  <input id="fb-price" class="input num" style="width:100px;" placeholder="Price Override" />
                  <button id="fb-add" type="button" class="btn sm primary">Add Fixed Barcode</button>
                </div>
                <table class="erp-table">
                  <thead><tr><th>Barcode</th><th class="num">Fixed Wt</th><th class="num">Price Override</th></tr></thead>
                  <tbody>${(prod.barcodes || []).map((b) => `<tr><td class="mono">${esc(b.barcode)}</td><td class="num">${esc(b.fixed_weight_qty || "-")}</td><td class="num">${esc(b.price_override || "-")}</td></tr>`).join("")}</tbody>
                </table>
              </div>
            </div>
          ` : ""}
        </div>
        <div class="modal-foot">
          <button id="m-cancel" class="btn">${esc(t("common.cancel"))}</button>
          <button id="m-save" class="btn primary">${esc(t("common.save"))}</button>
        </div>
      </div>
    `;
    document.body.appendChild(backdrop);
    const close = () => backdrop.remove();
    backdrop.querySelector("#m-close").onclick = close;
    backdrop.querySelector("#m-cancel").onclick = close;
    backdrop.querySelector("#fb-add")?.addEventListener("click", async () => {
      try {
        await api(`/api/catalog/products/${prod.id}/barcodes/`, {
          method: "POST",
          body: JSON.stringify({
            barcode: backdrop.querySelector("#fb-code").value.trim(),
            fixed_weight_qty: backdrop.querySelector("#fb-wt").value || null,
            price_override: backdrop.querySelector("#fb-price").value || null,
            label_note: "Fixed pack",
          }),
        });
        toast("Fixed-weight barcode added");
        close();
        await loadCatalogData();
        openProductModal(prod.id);
      } catch (err) { toast(err.message, true); }
    });
    backdrop.querySelector("#m-save").onclick = async () => {
      const body = {
        name: backdrop.querySelector("#p-name").value.trim(),
        name_ml: backdrop.querySelector("#p-name-ml").value.trim(),
        sku: backdrop.querySelector("#p-sku").value.trim(),
        primary_barcode: backdrop.querySelector("#p-barcode").value.trim() || null,
        plu_code: backdrop.querySelector("#p-plu").value.trim() || null,
        product_type: backdrop.querySelector("#p-type").value,
        base_unit: backdrop.querySelector("#p-unit").value,
        inventory_mode: backdrop.querySelector("#p-inv-mode").value,
        hsn_sac: backdrop.querySelector("#p-hsn").value.trim(),
        purchase_price: backdrop.querySelector("#p-cost").value,
        retail_price: backdrop.querySelector("#p-retail").value,
        wholesale_price: backdrop.querySelector("#p-wholesale").value,
        mrp: backdrop.querySelector("#p-mrp").value,
        gst_rate: backdrop.querySelector("#p-gst").value,
        stock_qty: backdrop.querySelector("#p-stock").value,
        default_tare_qty: backdrop.querySelector("#p-tare").value,
        is_variable_weight: backdrop.querySelector("#p-var-wt").checked,
        allow_fractional_qty: backdrop.querySelector("#p-frac").checked,
      };
      try {
        if (prod) await api(`/api/catalog/products/${prod.id}/`, { method: "PATCH", body: JSON.stringify(body) });
        else await api("/api/catalog/products/", { method: "POST", body: JSON.stringify(body) });
        toast("Product saved");
        close();
        await loadCatalogData();
        render();
      } catch (err) { toast(err.message, true); }
    };
  }

  /* ==================== REPACKING & PLU ==================== */
  async function renderRepacking(host) {
    const [repacks, plus] = await Promise.all([api("/api/grocery/repacks/"), api("/api/grocery/plu/")]);
    const bulkProducts = state.products.filter((p) => p.product_type !== "service");
    host.innerHTML = `
      <div class="page-header">
        <h2 class="page-title">${esc(t("nav.repacking"))}</h2>
        <button id="plu-sync-btn" class="btn">Sync PLUs to Scale (CSV)</button>
      </div>
      <div class="grid-2">
        <div class="panel">
          <div class="panel-head"><span>Bulk-to-Package Repack Transaction</span></div>
          <div class="panel-body">
            <div class="grid-2">
              <div class="field"><label>Bulk Product</label><select id="rpk-prod" class="input">${bulkProducts.map((p) => `<option value="${esc(p.id)}">${esc(p.name)} (${esc(p.stock_qty)} ${esc(p.base_unit_code)})</option>`).join("")}</select></div>
              <div class="field"><label>Wastage Qty (base unit)</label><input id="rpk-waste" class="input num" value="0.0000" /></div>
              <div class="field"><label>Pack Size (e.g. 1.000 / 0.500)</label><input id="rpk-pw" class="input num" value="1.0000" /></div>
              <div class="field"><label>Number of Packets</label><input id="rpk-cnt" class="input num" value="10" /></div>
            </div>
            <div style="margin-top:10px;"><button id="rpk-exec" class="btn primary">Execute Atomic Repacking</button></div>
            <table class="erp-table" style="margin-top:12px;">
              <thead><tr><th>Batch</th><th>Product</th><th class="num">Bulk Used</th><th>Status</th><th></th></tr></thead>
              <tbody>${repacks.map((b) => `<tr><td class="mono">${esc(b.batch_number)}</td><td>${esc(b.bulk_product_name)}</td><td class="num">${esc(b.bulk_qty_used)} ${esc(b.unit_code)}</td><td><span class="badge ${b.status==="completed"?"ok":"warn"}">${esc(b.status)}</span></td><td>${b.status==="completed"?`<button class="btn sm" data-rev-rpk="${esc(b.id)}">Reverse</button>`:""}</td></tr>`).join("")}</tbody>
            </table>
          </div>
        </div>
        <div class="panel">
          <div class="panel-head"><span>Scale PLU Registry (${plus.length})</span></div>
          <div class="panel-body">
            <div style="display:flex;gap:6px;margin-bottom:10px;">
              <input id="plu-code" class="input mono" style="width:100px;" placeholder="PLU e.g. 00101" />
              <select id="plu-prod" class="input" style="flex:1;">${bulkProducts.map((p) => `<option value="${esc(p.id)}">${esc(p.name)}</option>`).join("")}</select>
              <button id="plu-add" class="btn primary">Save PLU</button>
            </div>
            <table class="erp-table">
              <thead><tr><th>PLU</th><th>Product</th><th>SKU</th><th class="num">Price</th><th class="num">Tare</th></tr></thead>
              <tbody>${plus.map((x) => `<tr><td class="mono"><strong>${esc(x.plu_code)}</strong></td><td>${esc(x.product_name)}</td><td class="mono">${esc(x.product_sku)}</td><td class="num">${esc(x.price_override || x.retail_price)}</td><td class="num">${esc(x.tare_weight)}</td></tr>`).join("")}</tbody>
            </table>
          </div>
        </div>
      </div>
    `;
    document.getElementById("rpk-exec")?.addEventListener("click", async () => {
      try {
        await api("/api/grocery/repacks/", {
          method: "POST",
          body: JSON.stringify({
            request_id: newUuid(),
            bulk_product: document.getElementById("rpk-prod").value,
            wastage_qty: document.getElementById("rpk-waste").value,
            outputs: [{ pack_weight: document.getElementById("rpk-pw").value, packet_count: document.getElementById("rpk-cnt").value }],
          }),
        });
        toast("Bulk stock converted atomically");
        await loadCatalogData();
        renderRepacking(host);
      } catch (err) { toast(err.message, true); }
    });
    host.querySelectorAll("[data-rev-rpk]").forEach((btn) =>
      btn.addEventListener("click", async () => {
        try {
          await api(`/api/grocery/repacks/${btn.getAttribute("data-rev-rpk")}/reverse/`, { method: "POST", body: JSON.stringify({ reason: "User reversal" }) });
          toast("Repack batch reversed atomically");
          await loadCatalogData();
          renderRepacking(host);
        } catch (err) { toast(err.message, true); }
      })
    );
    document.getElementById("plu-add")?.addEventListener("click", async () => {
      try {
        await api("/api/grocery/plu/", {
          method: "POST",
          body: JSON.stringify({ plu_code: document.getElementById("plu-code").value.trim(), product: document.getElementById("plu-prod").value }),
        });
        toast("PLU saved & synced");
        renderRepacking(host);
      } catch (err) { toast(err.message, true); }
    });
    document.getElementById("plu-sync-btn")?.addEventListener("click", async () => {
      const res = await api("/api/hardware/scale/plu-sync/", { method: "POST", body: JSON.stringify({}) });
      toast(`Synced ${res.count} PLU items`);
    });
  }

  /* ==================== INVENTORY & PACKAGED BATCHES ==================== */
  async function renderInventory(host) {
    const [packs, mvs] = await Promise.all([api("/api/grocery/packaged/"), api("/api/sales/movements/")]);
    host.innerHTML = `
      <div class="page-header"><h2 class="page-title">${esc(t("nav.inventory"))}</h2></div>
      <div class="grid-2">
        <div class="panel">
          <div class="panel-head"><span>Separate Packaged Inventory (${packs.length})</span></div>
          <div class="panel-body">
            <table class="erp-table">
              <thead><tr><th>Barcode</th><th>Product</th><th class="num">Pack Wt</th><th class="num">Price</th><th class="num">Qty</th></tr></thead>
              <tbody>${packs.map((p) => `<tr><td class="mono">${esc(p.barcode)}</td><td>${esc(p.product_name)}</td><td class="num">${esc(p.pack_weight)} ${esc(p.unit_code)}</td><td class="num">${esc(p.selling_price)}</td><td class="num">${esc(p.qty_on_hand)}</td></tr>`).join("")}</tbody>
            </table>
          </div>
        </div>
        <div class="panel">
          <div class="panel-head"><span>Stock Movement Ledger (${mvs.length})</span></div>
          <div class="panel-body">
            <table class="erp-table">
              <thead><tr><th>Time</th><th>Product</th><th>Kind</th><th class="num">Delta</th><th class="num">Balance</th></tr></thead>
              <tbody>${mvs.map((m) => `<tr><td>${esc(m.created_at.slice(0,19).replace("T"," "))}</td><td>${esc(m.product_name)}</td><td>${esc(m.kind)}</td><td class="num">${esc(m.qty_delta)}</td><td class="num">${esc(m.balance_after)}</td></tr>`).join("")}</tbody>
            </table>
          </div>
        </div>
      </div>
    `;
  }

  /* ==================== WEIGHT BARCODE & LABEL STUDIO ==================== */
  async function renderLabelStudio(host) {
    const tpls = await api("/api/grocery/label-templates/");
    host.innerHTML = `
      <div class="page-header">
        <h2 class="page-title">${esc(t("nav.labels"))}</h2>
        <button id="lbl-print" class="btn">Print Physical Label</button>
      </div>
      <div class="grid-2">
        <div class="panel">
          <div class="panel-head"><span>Weight Label Parameters</span></div>
          <div class="panel-body">
            <div class="grid-2">
              <div class="field"><label>Product</label><select id="lbl-prod" class="input">${state.products.map((p) => `<option value="${esc(p.id)}">${esc(p.name)} (${esc(p.retail_price)}/${esc(p.base_unit_code)})</option>`).join("")}</select></div>
              <div class="field"><label>Weight</label><input id="lbl-wt" class="input num" value="1.250" /></div>
              <div class="field"><label>Tare Weight</label><input id="lbl-tare" class="input num" value="0.000" /></div>
              <div class="field"><label>Barcode Format</label><select id="lbl-fmt" class="input"><option value="ean13_weight">EAN-13 Variable Weight</option><option value="ean13_price">EAN-13 Price Embedded</option><option value="code128">Code 128</option></select></div>
              <div class="field"><label>Label Template Size</label><select id="lbl-tpl" class="input">${tpls.map((t) => `<option value="${esc(t.id)}" ${t.is_default ? "selected" : ""}>${esc(t.name)}</option>`).join("")}</select></div>
              <div class="field"><label>Shelf Life (days)</label><input id="lbl-days" class="input num" value="30" /></div>
            </div>
            <div style="margin-top:10px;"><button id="lbl-gen" class="btn primary">Calculate Price & Generate Barcode</button></div>
            <div id="lbl-meta" style="margin-top:10px;"></div>
          </div>
        </div>
        <div class="panel">
          <div class="panel-head"><span>Physical Print Preview</span></div>
          <div class="panel-body">
            <div id="lbl-stage" class="label-stage">Select a product & click Generate Barcode</div>
          </div>
        </div>
      </div>
    `;
    let lastHtml = "";
    document.getElementById("lbl-gen")?.addEventListener("click", async () => {
      try {
        const res = await api("/api/grocery/weight-label/", {
          method: "POST",
          body: JSON.stringify({
            product_id: document.getElementById("lbl-prod").value,
            weight_qty: document.getElementById("lbl-wt").value,
            tare_qty: document.getElementById("lbl-tare").value,
            barcode_format: document.getElementById("lbl-fmt").value,
            template_id: document.getElementById("lbl-tpl").value,
            shelf_life_days: Number(document.getElementById("lbl-days").value || 0),
          }),
        });
        lastHtml = res.label_html;
        document.getElementById("lbl-stage").innerHTML = res.label_html;
        document.getElementById("lbl-meta").innerHTML = `
          <div class="alert info">
            Generated Barcode: <strong class="mono">${esc(res.barcode)}</strong> · Net Weight: <strong>${esc(res.net_weight)} ${esc(res.unit_code)}</strong> · Price: <strong>${esc(state.boot.profile.currency_symbol)}${esc(res.selling_price)}</strong>
          </div>
        `;
      } catch (err) { toast(err.message, true); }
    });
    document.getElementById("lbl-print")?.addEventListener("click", () => {
      if (!lastHtml) return toast("Generate a label first", true);
      const win = window.open("", "_blank", "width=420,height=340");
      win.document.write(`<html><body style="margin:4mm;">${lastHtml}<script>window.onload=()=>window.print();</script></body></html>`);
      win.document.close();
    });
  }

  /* ==================== HARDWARE & BARCODE RULES ==================== */
  async function renderHardware(host) {
    const [hw, rules] = await Promise.all([api("/api/hardware/scale/"), api("/api/grocery/rules/")]);
    const c = hw.config;
    host.innerHTML = `
      <div class="page-header"><h2 class="page-title">${esc(t("nav.hardware"))}</h2></div>
      <div class="grid-2">
        <div class="panel">
          <div class="panel-head"><span>Weighing Scale (RS232 / USB-CDC / USB-HID)</span></div>
          <div class="panel-body">
            <div class="grid-2">
              <div class="field"><label>Connection Mode</label><select id="hw-mode" class="input"><option value="serial_rs232" ${c.connection_mode==="serial_rs232"?"selected":""}>RS232 Serial</option><option value="usb_cdc" ${c.connection_mode==="usb_cdc"?"selected":""}>USB Virtual COM</option><option value="usb_hid" ${c.connection_mode==="usb_hid"?"selected":""}>USB HID Scale</option><option value="simulated" ${c.connection_mode==="simulated"?"selected":""}>Simulated / Offline Test</option></select></div>
              <div class="field"><label>COM / Serial Port (${hw.ports.length} detected)</label><input id="hw-port" class="input mono" value="${esc(c.port_name)}" list="com-ports" /><datalist id="com-ports">${hw.ports.map((p)=>`<option value="${esc(p.device)}">${esc(p.description)}</option>`).join("")}</datalist></div>
              <div class="field"><label>Baud Rate</label><select id="hw-baud" class="input">${[2400,4800,9600,19200,38400,115200].map((b)=>`<option value="${b}" ${Number(c.baud_rate)===b?"selected":""}>${b}</option>`).join("")}</select></div>
              <div class="field"><label>Scale Protocol</label><select id="hw-proto" class="input"><option value="generic_ascii" ${c.protocol==="generic_ascii"?"selected":""}>Generic ASCII</option><option value="toledo_8217" ${c.protocol==="toledo_8217"?"selected":""}>Mettler Toledo 8217</option><option value="cas_er" ${c.protocol==="cas_er"?"selected":""}>CAS ER / CL</option><option value="essae_ds" ${c.protocol==="essae_ds"?"selected":""}>Essae DS / SI</option></select></div>
            </div>
            <div style="display:flex;gap:8px;margin-top:10px;">
              <button id="hw-save" class="btn primary">Save Scale Config</button>
              <button id="hw-test" class="btn">Test Scale Read</button>
            </div>
            <div id="hw-test-out" style="margin-top:10px;"></div>
          </div>
        </div>
        <div class="panel">
          <div class="panel-head"><span>Configurable Barcode Parsing Rules</span></div>
          <div class="panel-body">
            <table class="erp-table">
              <thead><tr><th>Name</th><th>Prefix</th><th>Kind</th><th>PLU</th><th>Value Slice</th><th>Divisor</th></tr></thead>
              <tbody>${rules.map((r) => `<tr><td>${esc(r.name)}</td><td class="mono">${esc(r.prefix)}</td><td>${esc(r.rule_kind)}</td><td class="mono">${r.plu_start}:${r.plu_length}</td><td class="mono">${r.value_start}:${r.value_length}</td><td class="num">${esc(r.value_divisor)}</td></tr>`).join("")}</tbody>
            </table>
          </div>
        </div>
      </div>
    `;
    document.getElementById("hw-save")?.addEventListener("click", async () => {
      try {
        await api("/api/hardware/scale/", {
          method: "PATCH",
          body: JSON.stringify({
            connection_mode: document.getElementById("hw-mode").value,
            port_name: document.getElementById("hw-port").value,
            baud_rate: Number(document.getElementById("hw-baud").value),
            protocol: document.getElementById("hw-proto").value,
          }),
        });
        toast("Scale hardware configuration saved");
      } catch (err) { toast(err.message, true); }
    });
    document.getElementById("hw-test")?.addEventListener("click", async () => {
      const res = await api("/api/hardware/scale/read/", { method: "POST", body: JSON.stringify({ tare_weight: "0.000" }) });
      document.getElementById("hw-test-out").innerHTML = `<div class="alert ${res.connected ? "info" : "error"}">${esc(res.message)} (Gross: ${esc(res.gross_weight)} ${esc(res.unit)}, Net: ${esc(res.net_weight)} ${esc(res.unit)})</div>`;
    });
  }

  /* ==================== CATEGORIES, SETTINGS, LICENSING, USERS, BACKUP ==================== */
  function renderCategoriesAndUnits(host) {
    host.innerHTML = `
      <div class="page-header"><h2 class="page-title">${esc(t("nav.categories"))}</h2></div>
      <div class="grid-2">
        <div class="panel">
          <div class="panel-head"><span>Categories (${state.categories.length})</span></div>
          <div class="panel-body">
            <div style="display:flex;gap:6px;margin-bottom:10px;">
              <input id="cat-name" class="input" style="flex:1;" placeholder="Category name" />
              <input id="cat-gst" class="input num" style="width:80px;" placeholder="GST%" value="0" />
              <button id="cat-add" class="btn primary">Add</button>
            </div>
            <table class="erp-table">
              <thead><tr><th>Name</th><th class="num">Default GST%</th></tr></thead>
              <tbody>${state.categories.map((c) => `<tr><td>${esc(c.name)}</td><td class="num">${esc(c.default_gst_rate)}%</td></tr>`).join("")}</tbody>
            </table>
          </div>
        </div>
        <div class="panel">
          <div class="panel-head"><span>Units & Decimal Converter (${state.units.length})</span></div>
          <div class="panel-body">
            <div style="display:flex;gap:6px;margin-bottom:10px;flex-wrap:wrap;">
              <input id="conv-qty" class="input num" style="width:90px;" value="2.5" />
              <select id="conv-from" class="input">${state.units.map((u) => `<option value="${esc(u.id)}" ${u.code==="kg"?"selected":""}>${esc(u.code)}</option>`).join("")}</select>
              <span style="align-self:center;">→</span>
              <select id="conv-to" class="input">${state.units.map((u) => `<option value="${esc(u.id)}" ${u.code==="g"?"selected":""}>${esc(u.code)}</option>`).join("")}</select>
              <button id="conv-run" class="btn">Convert</button>
              <strong id="conv-out" style="align-self:center;" class="mono"></strong>
            </div>
            <table class="erp-table">
              <thead><tr><th>Code</th><th>Name</th><th>Family</th><th>Base</th><th class="num">Factor</th></tr></thead>
              <tbody>${state.units.map((u) => `<tr><td class="mono">${esc(u.code)}</td><td>${esc(u.name)}</td><td>${esc(u.family)}</td><td>${esc(u.base_unit_code || "-")}</td><td class="num">${esc(u.conversion_factor)}</td></tr>`).join("")}</tbody>
            </table>
          </div>
        </div>
      </div>
    `;
    document.getElementById("cat-add")?.addEventListener("click", async () => {
      try {
        await api("/api/catalog/categories/", { method: "POST", body: JSON.stringify({ name: document.getElementById("cat-name").value.trim(), default_gst_rate: document.getElementById("cat-gst").value || "0" }) });
        toast("Category added");
        await loadCatalogData();
        render();
      } catch (err) { toast(err.message, true); }
    });
    document.getElementById("conv-run")?.addEventListener("click", async () => {
      try {
        const res = await api("/api/catalog/units/convert/", {
          method: "POST",
          body: JSON.stringify({ quantity: document.getElementById("conv-qty").value, from_unit: document.getElementById("conv-from").value, to_unit: document.getElementById("conv-to").value }),
        });
        document.getElementById("conv-out").textContent = `${res.quantity} ${res.unit_code}`;
      } catch (err) { toast(err.message, true); }
    });
  }

  /* ==================== MOBILE, QR PAIRING, RFID, ESL & DISPLAYS ==================== */
  async function renderIntegrationsHub(host) {
    const [devices, printers, slides] = await Promise.all([
      api("/api/hardware/pair/"),
      api("/api/hardware/printers/"),
      api("/api/hardware/promo-tv/"),
    ]);
    host.innerHTML = `
      <div class="page-header">
        <h2 class="page-title">Mobile Pairing, Secondary Displays, RFID, ESL & Printers</h2>
        <div class="toolbar">
          <a class="btn sm" href="/mobile/" target="_blank">Open Mobile Web App</a>
          <a class="btn sm" href="/display/customer/" target="_blank">Customer Display</a>
          <a class="btn sm" href="/display/tv/" target="_blank">Android TV Promo</a>
          <a class="btn sm" href="/display/kds/" target="_blank">Kitchen Display</a>
          <a class="btn sm" href="/display/tokens/" target="_blank">Token Board</a>
        </div>
      </div>
      <div class="grid-2">
        <div class="panel">
          <div class="panel-head"><span>QR Device Pairing (${devices.length} active)</span></div>
          <div class="panel-body">
            <div style="display:flex;gap:6px;margin-bottom:8px;">
              <input id="pair-name" class="input" style="flex:1;" placeholder="Device Name (e.g. Counter Phone)" />
              <select id="pair-role" class="input">
                <option value="mobile_scanner">Mobile Scanner</option>
                <option value="mobile_inventory">Mobile Inventory</option>
                <option value="waiter_tab">Waiter Tab</option>
                <option value="customer_display">Customer Display</option>
              </select>
              <button id="pair-create" class="btn primary">Generate Pair QR</button>
            </div>
            <div id="pair-qr-box" style="margin-bottom:8px;"></div>
            <table class="erp-table">
              <thead><tr><th>Name</th><th>Role</th><th>PIN</th></tr></thead>
              <tbody>${devices.map((d) => `<tr><td>${esc(d.name)}</td><td>${esc(d.device_role)}</td><td class="mono"><strong>${esc(d.pair_pin)}</strong></td></tr>`).join("")}</tbody>
            </table>
          </div>
        </div>
        <div class="panel">
          <div class="panel-head"><span>Printers & Hardware Adapters (${(printers.printers || []).length})</span></div>
          <div class="panel-body">
            <div style="display:flex;gap:6px;margin-bottom:8px;">
              <input id="pr-name" class="input" placeholder="Printer Name" />
              <select id="pr-drv" class="input"><option value="simulated">Preview</option><option value="windows_spooler">Windows Spooler</option><option value="escpos_network">ESC/POS LAN</option><option value="zpl_network">ZPL Zebra</option></select>
              <input id="pr-target" class="input mono" placeholder="Queue or IP:9100" />
              <button id="pr-add" class="btn primary">Add</button>
            </div>
            <table class="erp-table">
              <thead><tr><th>Name</th><th>Driver</th><th>Target</th><th></th></tr></thead>
              <tbody>${(printers.printers || []).map((p) => `<tr><td>${esc(p.name)}</td><td>${esc(p.driver_type)}</td><td class="mono">${esc(p.target_port_or_queue || "-")}</td><td><button class="btn sm" data-pr-test="${esc(p.id)}">Test</button></td></tr>`).join("")}</tbody>
            </table>
          </div>
        </div>
        <div class="panel">
          <div class="panel-head"><span>RFID Garment Tags & ESL Shelf Sync</span></div>
          <div class="panel-body">
            <div style="display:flex;gap:6px;margin-bottom:8px;">
              <input id="rfid-epc" class="input mono" placeholder="RFID EPC (hex)" />
              <select id="rfid-prod" class="input" style="flex:1;">${state.products.map((p) => `<option value="${esc(p.id)}">${esc(p.name)}</option>`).join("")}</select>
              <button id="rfid-bind" class="btn primary">Bind EPC</button>
            </div>
            <div style="display:flex;gap:6px;">
              <input id="esl-id" class="input mono" placeholder="ESL Tag ID" />
              <input id="esl-gw" class="input mono" placeholder="http://192.168.1.50:8080 (optional)" />
              <button id="esl-bind" class="btn">Bind & Sync ESL</button>
            </div>
          </div>
        </div>
        <div class="panel">
          <div class="panel-head"><span>Android TV Promo Slides (${slides.length})</span></div>
          <div class="panel-body">
            <div style="display:flex;gap:6px;margin-bottom:8px;">
              <input id="tv-title" class="input" placeholder="Offer Title" />
              <input id="tv-price" class="input num" style="width:90px;" placeholder="Price" />
              <button id="tv-add" class="btn primary">Publish Slide</button>
            </div>
            <table class="erp-table">
              <thead><tr><th>Title</th><th class="num">Promo Price</th></tr></thead>
              <tbody>${slides.map((s) => `<tr><td>${esc(s.title)}</td><td class="num">${esc(s.promo_price || "-")}</td></tr>`).join("")}</tbody>
            </table>
          </div>
        </div>
      </div>
    `;
    document.getElementById("pair-create")?.addEventListener("click", async () => {
      try {
        const res = await api("/api/hardware/pair/", { method: "POST", body: JSON.stringify({ name: document.getElementById("pair-name").value.trim() || "Mobile", device_role: document.getElementById("pair-role").value }) });
        document.getElementById("pair-qr-box").innerHTML = `<div class="alert info" style="display:flex;gap:12px;align-items:center;"><img src="${res.qr_data_uri}" style="width:90px;height:90px;background:#fff;padding:4px;" /><div><strong>PIN: ${esc(res.pair_pin)}</strong><br/><span class="mono" style="font-size:11px;">${esc(res.pair_url)}</span></div></div>`;
        toast("QR Pairing token created");
      } catch (err) { toast(err.message, true); }
    });
    document.getElementById("pr-add")?.addEventListener("click", async () => {
      try {
        await api("/api/hardware/printers/", { method: "POST", body: JSON.stringify({ name: document.getElementById("pr-name").value.trim(), driver_type: document.getElementById("pr-drv").value, target_port_or_queue: document.getElementById("pr-target").value.trim() }) });
        toast("Printer saved"); renderIntegrationsHub(host);
      } catch (err) { toast(err.message, true); }
    });
    host.querySelectorAll("[data-pr-test]").forEach((b) => b.addEventListener("click", async () => {
      const res = await api(`/api/hardware/printers/${b.getAttribute("data-pr-test")}/test/`, { method: "POST", body: "{}" });
      toast(res.job.message);
    }));
    document.getElementById("rfid-bind")?.addEventListener("click", async () => {
      try {
        await api("/api/hardware/rfid/", { method: "POST", body: JSON.stringify({ epc_uid: document.getElementById("rfid-epc").value.trim(), product: document.getElementById("rfid-prod").value }) });
        toast("RFID EPC tag bound");
      } catch (err) { toast(err.message, true); }
    });
    document.getElementById("esl-bind")?.addEventListener("click", async () => {
      try {
        const r = await api("/api/hardware/esl/", { method: "POST", body: JSON.stringify({ tag_id: document.getElementById("esl-id").value.trim(), product: document.getElementById("rfid-prod").value, gateway_url: document.getElementById("esl-gw").value.trim() }) });
        toast(`ESL ${r.tag_id}: ${r.sync_status}`);
      } catch (err) { toast(err.message, true); }
    });
    document.getElementById("tv-add")?.addEventListener("click", async () => {
      try {
        await api("/api/hardware/promo-tv/", { method: "POST", body: JSON.stringify({ title: document.getElementById("tv-title").value.trim(), promo_price: document.getElementById("tv-price").value || null }) });
        toast("TV Promo slide published"); renderIntegrationsHub(host);
      } catch (err) { toast(err.message, true); }
    });
  }

  /* ==================== SMART INVENTORY & OFFLINE OCR PURCHASES ==================== */
  async function renderSmartInventoryAndOcr(host) {
    let report = { reorders: [], expiry_alerts: [], dead_stock: [], profit_risks: [] };
    let purchases = [];
    try { report = await api("/api/intel/smart/"); } catch (_e) {}
    try { purchases = await api("/api/intel/ocr-purchases/"); } catch (_e) {}
    host.innerHTML = `
      <div class="page-header"><h2 class="page-title">Smart Inventory Intelligence & Offline OCR Purchases</h2></div>
      <div class="kpi-strip">
        <div class="kpi-box"><div class="kpi-label">Reorder Suggestions</div><div class="kpi-value">${report.reorders.length}</div></div>
        <div class="kpi-box"><div class="kpi-label">Expiry Alerts (30d)</div><div class="kpi-value">${report.expiry_alerts.length}</div></div>
        <div class="kpi-box"><div class="kpi-label">Dead Stock (60d)</div><div class="kpi-value">${report.dead_stock.length}</div></div>
        <div class="kpi-box"><div class="kpi-label">Margin Risks</div><div class="kpi-value">${report.profit_risks.length}</div></div>
      </div>
      <div class="grid-2">
        <div class="panel">
          <div class="panel-head"><span>Offline OCR Purchase Invoice Entry (Manual Verification Required)</span></div>
          <div class="panel-body">
            <div class="field"><label>Paste Invoice Text or Upload Invoice Image</label><textarea id="ocr-text" class="input mono" rows="4" placeholder="Vendor: ABC Traders&#10;Invoice: PUR-101&#10;White Sugar 10 kg 42.00"></textarea></div>
            <div style="display:flex;gap:8px;margin-top:8px;">
              <input id="ocr-file" type="file" class="input" style="flex:1;" />
              <button id="ocr-parse" class="btn primary">Extract OCR Draft</button>
            </div>
            <table class="erp-table" style="margin-top:10px;">
              <thead><tr><th>Invoice</th><th>Vendor</th><th>Engine</th><th>Status</th><th></th></tr></thead>
              <tbody>${purchases.map((p) => `<tr><td class="mono">${esc(p.invoice_number)}</td><td>${esc(p.supplier_name)}</td><td>${esc(p.ocr_engine)}</td><td><span class="badge ${p.status==="confirmed"?"ok":"warn"}">${esc(p.status)}</span></td><td>${p.status!=="confirmed"?`<button class="btn sm" data-confirm-pur="${esc(p.id)}">Confirm Stock</button>`:""}</td></tr>`).join("")}</tbody>
            </table>
          </div>
        </div>
        <div class="panel">
          <div class="panel-head"><span>Reorder & Expiry Warnings</span></div>
          <div class="panel-body">
            <table class="erp-table">
              <thead><tr><th>Type</th><th>Item</th><th class="num">Current / Expiry</th><th class="num">Suggested</th></tr></thead>
              <tbody>
                ${report.reorders.map((r) => `<tr><td><span class="badge warn">REORDER</span></td><td>${esc(r.name)}</td><td class="num">${esc(r.stock_qty)} ${esc(r.unit)}</td><td class="num">+${esc(r.suggested_order_qty)}</td></tr>`).join("")}
                ${report.expiry_alerts.map((e) => `<tr><td><span class="badge danger">EXPIRY</span></td><td>${esc(e.product_name)}</td><td class="num">${esc(e.expiry_date)}</td><td class="num">${e.days_left}d left</td></tr>`).join("")}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    `;
    document.getElementById("ocr-parse")?.addEventListener("click", async () => {
      try {
        const fi = document.getElementById("ocr-file");
        if (fi.files.length) {
          const fd = new FormData();
          fd.append("file", fi.files[0]);
          fd.append("raw_text", document.getElementById("ocr-text").value);
          await api("/api/intel/ocr-purchases/", { method: "POST", body: fd });
        } else {
          await api("/api/intel/ocr-purchases/", { method: "POST", body: JSON.stringify({ raw_text: document.getElementById("ocr-text").value }) });
        }
        toast("OCR purchase draft created for manual review");
        renderSmartInventoryAndOcr(host);
      } catch (err) { toast(err.message, true); }
    });
    host.querySelectorAll("[data-confirm-pur]").forEach((b) =>
      b.addEventListener("click", async () => {
        try {
          await api(`/api/intel/purchases/${b.getAttribute("data-confirm-pur")}/confirm/`, { method: "POST", body: "{}" });
          toast("Purchase confirmed & stock posted");
          await loadCatalogData();
          renderSmartInventoryAndOcr(host);
        } catch (err) { toast(err.message, true); }
      })
    );
  }

  /* ==================== RESTAURANT TABLES, KOT & KDS ==================== */
  async function renderKitchenAndTables(host) {
    const [tables, orders] = await Promise.all([api("/api/restaurant/tables/"), api("/api/restaurant/orders/")]);
    host.innerHTML = `
      <div class="page-header">
        <h2 class="page-title">Tables, Kitchen Orders (KOT) & Digital Tokens</h2>
        <div class="toolbar">
          <a class="btn sm" href="/display/kds/" target="_blank">Open KDS Screen</a>
          <a class="btn sm" href="/display/tokens/" target="_blank">Open Token Display</a>
        </div>
      </div>
      <div class="grid-2">
        <div class="panel">
          <div class="panel-head"><span>Dining Tables (${tables.length}) & Quick KOT</span></div>
          <div class="panel-body">
            <div style="display:flex;gap:6px;margin-bottom:10px;">
              <input id="tbl-code" class="input" placeholder="Table Code (e.g. T-01)" />
              <input id="tbl-floor" class="input" value="Main Hall" />
              <button id="tbl-add" class="btn primary">Add Table</button>
            </div>
            <div style="display:flex;gap:6px;margin-bottom:10px;">
              <select id="kot-tbl" class="input"><option value="">Takeaway</option>${tables.map((t) => `<option value="${esc(t.id)}">${esc(t.table_code)}</option>`).join("")}</select>
              <select id="kot-prod" class="input" style="flex:1;">${state.products.map((p) => `<option value="${esc(p.id)}">${esc(p.name)}</option>`).join("")}</select>
              <select id="kot-portion" class="input"><option value="full">Full</option><option value="half">Half</option></select>
              <button id="kot-send" class="btn primary">Send KOT</button>
            </div>
          </div>
        </div>
        <div class="panel">
          <div class="panel-head"><span>Active KOT Queue (${orders.length})</span></div>
          <div class="panel-body">
            <table class="erp-table">
              <thead><tr><th>KOT</th><th>Token</th><th>Table</th><th>Status</th><th>Action</th></tr></thead>
              <tbody>${orders.map((o) => `<tr><td class="mono">${esc(o.kot_number)}</td><td><strong>#${o.token_number}</strong></td><td>${esc(o.table_code || o.order_type)}</td><td>${esc(o.status)}</td><td><button class="btn sm" data-kot-ready="${esc(o.id)}">Mark Ready</button></td></tr>`).join("")}</tbody>
            </table>
          </div>
        </div>
      </div>
    `;
    document.getElementById("tbl-add")?.addEventListener("click", async () => {
      try {
        await api("/api/restaurant/tables/", { method: "POST", body: JSON.stringify({ table_code: document.getElementById("tbl-code").value.trim(), floor: document.getElementById("tbl-floor").value.trim() }) });
        toast("Table added"); renderKitchenAndTables(host);
      } catch (err) { toast(err.message, true); }
    });
    document.getElementById("kot-send")?.addEventListener("click", async () => {
      try {
        const res = await api("/api/restaurant/orders/", {
          method: "POST",
          body: JSON.stringify({ request_id: newUuid(), table_id: document.getElementById("kot-tbl").value || null, items: [{ product_id: document.getElementById("kot-prod").value, portion: document.getElementById("kot-portion").value, quantity: "1" }] }),
        });
        toast(`Sent ${res.kot_number} (Token #${res.token_number})`);
        renderKitchenAndTables(host);
      } catch (err) { toast(err.message, true); }
    });
    host.querySelectorAll("[data-kot-ready]").forEach((b) =>
      b.addEventListener("click", async () => {
        await api(`/api/restaurant/orders/${b.getAttribute("data-kot-ready")}/status/`, { method: "PATCH", body: JSON.stringify({ status: "ready" }) });
        renderKitchenAndTables(host);
      })
    );
  }

  function renderSettings(host) {
    const p = state.boot.profile;
    const modes = state.boot.business_modes || [];
    const feats = Object.values(state.boot.feature_matrix || {});
    host.innerHTML = `
      <div class="page-header"><h2 class="page-title">${esc(t("nav.settings"))}</h2></div>
      <div class="panel">
        <div class="panel-head"><span>Business Profile, UPI, Margin & Backup Configuration</span></div>
        <div class="panel-body">
          <div class="grid-3">
            <div class="field"><label>Business Name</label><input id="set-biz" class="input" value="${esc(p.business_name)}" /></div>
            <div class="field"><label>Shop ID</label><input id="set-sid" class="input" value="${esc(p.shop_id)}" /></div>
            <div class="field"><label>GSTIN</label><input id="set-gst" class="input mono" value="${esc(p.gst_number)}" /></div>
            <div class="field"><label>Business UPI ID (VPA)</label><input id="set-upi" class="input mono" value="${esc(p.business_upi_id || "")}" placeholder="shop@upi" /></div>
            <div class="field"><label>Min Margin Floor % (Profit Protection)</label><input id="set-margin" class="input num" value="${esc(p.min_margin_pct || "0.00")}" /></div>
            <div class="field"><label>GST Pricing Mode</label><select id="set-incl" class="input"><option value="true" ${p.gst_inclusive?"selected":""}>GST Inclusive</option><option value="false" ${!p.gst_inclusive?"selected":""}>GST Exclusive</option></select></div>
            <div class="field">
              <label>UI Mode (Desktop Grid vs Touch Screen)</label>
              <select id="set-layout" class="input">
                <option value="desktop" ${(p.pos_layout || "desktop") === "desktop" ? "selected" : ""}>Desktop Mode (Purchase/Sale/Return Voucher Grid)</option>
                <option value="touch" ${p.pos_layout === "touch" ? "selected" : ""}>Touch Screen Mode (Old Tile & Cart POS UI)</option>
              </select>
            </div>
            <div class="field">
              <label>Shop Logo (Login &amp; Receipt)</label>
              <div style="display:flex;align-items:center;gap:8px;">
                ${p.business_logo ? `<img id="set-logo-prev" src="${esc(p.business_logo)}" style="width:32px;height:32px;object-fit:contain;border:1px solid var(--border);background:#fff;border-radius:4px;" />` : `<span id="set-logo-prev" style="font-size:11px;color:var(--fg-muted);">None</span>`}
                <input id="set-logo-file" type="file" accept="image/*" class="input" style="flex:1;" />
                ${p.business_logo ? `<button id="set-logo-clear" type="button" class="btn sm">Clear</button>` : ""}
              </div>
            </div>
          </div>
          <div style="margin-top:10px;"><button id="set-save" class="btn primary">Save Business Profile</button></div>
        </div>
      </div>
      ${renderDatabaseConfigPanel("setdb", state.settingsDbDraft || (state.settingsDbDraft = { ...(state.boot.database || { provider: "sqlite" }) }), true)}
      <div class="panel">
        <div class="panel-head"><span>Modular Feature & Hardware Integration Switches (Gated by License + Settings)</span></div>
        <div class="panel-body">
          <div class="mode-grid">
            ${feats.map((f) => `
              <label class="mode-tile" style="flex-direction:row;align-items:center;justify-content:space-between;">
                <span><strong>${esc(f.label)}</strong><br/><span style="font-size:11px;color:var(--fg-muted);">${f.allowed_by_license ? "Licensed" : "Not in License"}</span></span>
                <input type="checkbox" data-feat-toggle="${esc(f.key)}" ${f.enabled_in_settings ? "checked" : ""} ${f.allowed_by_license ? "" : "disabled"} />
              </label>
            `).join("")}
          </div>
        </div>
      </div>
      <div class="panel">
        <div class="panel-head"><span>Industry Business Mode Preset (Preserves All Existing Records)</span></div>
        <div class="panel-body">
          <div class="mode-grid">
            ${modes.map((m) => `
              <button class="mode-tile ${p.business_mode === m.id ? "active" : ""}" data-switch-mode="${esc(m.id)}">
                <strong>${esc(p.language === "ml" ? m.name_ml : m.name_en)}</strong>
                <span style="font-size:11.5px;color:var(--fg-muted);">${esc(m.description)}</span>
              </button>
            `).join("")}
          </div>
        </div>
      </div>
    `;
    bindDatabaseConfigEvents("setdb", state.settingsDbDraft, () => renderSettings(host));
    let pendingLogo = p.business_logo || "";
    document.getElementById("set-logo-file")?.addEventListener("change", (e) => {
      const f = e.target.files?.[0];
      if (!f) return;
      const reader = new FileReader();
      reader.onload = () => {
        pendingLogo = String(reader.result || "");
        const prev = document.getElementById("set-logo-prev");
        if (prev && prev.tagName === "IMG") prev.src = pendingLogo;
      };
      reader.readAsDataURL(f);
    });
    document.getElementById("set-logo-clear")?.addEventListener("click", () => {
      pendingLogo = "";
      toast("Logo cleared — click Save Business Profile to apply");
    });
    document.getElementById("set-save")?.addEventListener("click", async () => {
      try {
        await api("/api/core/profile/", {
          method: "PATCH",
          body: JSON.stringify({
            business_name: document.getElementById("set-biz").value,
            shop_id: document.getElementById("set-sid").value,
            gst_number: document.getElementById("set-gst").value,
            business_upi_id: document.getElementById("set-upi").value.trim(),
            min_margin_pct: document.getElementById("set-margin").value || "0.00",
            gst_inclusive: document.getElementById("set-incl").value === "true",
            pos_layout: document.getElementById("set-layout").value,
            business_logo: pendingLogo,
          }),
        });
        toast("Settings saved");
        await loadBootstrap();
      } catch (err) { toast(err.message, true); }
    });
    document.querySelectorAll("[data-feat-toggle]").forEach((cb) =>
      cb.addEventListener("change", async () => {
        try {
          await api("/api/core/features/", { method: "PATCH", body: JSON.stringify({ integrations: { [cb.getAttribute("data-feat-toggle")]: cb.checked } }) });
          toast("Integration toggle updated");
          await loadBootstrap();
        } catch (err) { toast(err.message, true); }
      })
    );
    document.querySelectorAll("[data-switch-mode]").forEach((el) =>
      el.addEventListener("click", async () => {
        try {
          await api("/api/core/profile/", { method: "PATCH", body: JSON.stringify({ business_mode: el.getAttribute("data-switch-mode") }) });
          toast("Business mode switched — existing records preserved");
          await loadBootstrap();
        } catch (err) { toast(err.message, true); }
      })
    );
  }

  function openReceiptPrintWindow(sale, paperWidth = "80mm") {
    const p = state.boot.profile || {};
    const cur = p.currency_symbol || "₹";
    const win = window.open("", "_blank", "width=460,height=720");
    if (!win) { toast("Allow popups to open print preview", true); return; }
    const widthCss = paperWidth === "58mm" ? "58mm" : (paperWidth === "A4" ? "190mm" : "80mm");
    const itemsHtml = (sale.items || []).map((it) => `
      <tr>
        <td>${esc(it.name)}<br/><small>${esc(it.net_qty)} ${esc(it.unit_code || "")} x ${cur}${esc(it.unit_price)}</small></td>
        <td style="text-align:right;vertical-align:top;">${cur}${esc(it.total)}</td>
      </tr>
    `).join("");
    const payHtml = (sale.payments || []).map((pm) => `<div>${esc(pm.method.toUpperCase())}: ${cur}${esc(pm.amount)}</div>`).join("");
    win.document.write(`<!DOCTYPE html><html><head><meta charset="utf-8"/><title>${esc(sale.invoice_number)}</title>
      <style>
        body{font-family:monospace;font-size:12px;margin:0 auto;padding:8px;width:${widthCss};color:#111;}
        .center{text-align:center;} hr{border:none;border-top:1px dashed #444;margin:6px 0;}
        table{width:100%;border-collapse:collapse;} td{padding:3px 0;}
        @media print { .no-print{display:none;} }
      </style></head><body>
      <div class="center">
        ${p.business_logo ? `<img src="${esc(p.business_logo)}" style="max-height:48px;margin-bottom:4px;" /><br/>` : ""}
        <strong style="font-size:15px;">${esc(p.business_name || "AL POS ERP")}</strong><br/>
        <span>Shop ID: ${esc(p.shop_id || "")} ${p.gst_number ? `· GSTIN: ${esc(p.gst_number)}` : ""}</span>
      </div>
      <hr/>
      <div>Invoice: <strong>${esc(sale.invoice_number)}</strong> · Status: ${esc(sale.status.toUpperCase())}</div>
      <div>Date: ${esc((sale.created_at || "").slice(0, 19).replace("T", " "))}</div>
      <div>Customer: ${esc(sale.customer_name || "Walk-in")}</div>
      <hr/>
      <table><tbody>${itemsHtml}</tbody></table>
      <hr/>
      <div>Subtotal: <span style="float:right;">${cur}${esc(sale.subtotal)}</span></div>
      <div>Discount: <span style="float:right;">-${cur}${esc(sale.discount_total)}</span></div>
      <div>CGST / SGST / IGST: <span style="float:right;">${cur}${esc(sale.cgst_total)} / ${cur}${esc(sale.sgst_total)} / ${cur}${esc(sale.igst_total)}</span></div>
      <div style="font-size:14px;font-weight:700;margin-top:4px;">GRAND TOTAL: <span style="float:right;">${cur}${esc(sale.total)}</span></div>
      <hr/>
      ${payHtml}
      <div>Paid: ${cur}${esc(sale.paid_amount)} · Change: ${cur}${esc(sale.change_due)}</div>
      <div class="center" style="margin-top:10px;">Thank you for shopping!</div>
      <div class="center no-print" style="margin-top:12px;"><button onclick="window.print()">Print Receipt</button></div>
    </body></html>`);
    win.document.close();
  }

  async function renderSalesHistory(host) {
    const sales = await api("/api/sales/sales/");
    const cur = state.boot.profile?.currency_symbol || "₹";
    host.innerHTML = `
      <div class="page-header">
        <h2 class="page-title">Sales Invoices & Thermal Receipts (${sales.length})</h2>
      </div>
      <div class="panel">
        <div class="panel-body">
          <table class="erp-table">
            <thead><tr><th>Invoice #</th><th>Date</th><th>Customer</th><th>Cashier</th><th class="num">Tax</th><th class="num">Total</th><th>Status</th><th>Actions</th></tr></thead>
            <tbody>
              ${sales.map((s) => `
                <tr>
                  <td class="mono"><strong>${esc(s.invoice_number)}</strong></td>
                  <td>${esc((s.created_at || "").slice(0, 19).replace("T", " "))}</td>
                  <td>${esc(s.customer_name)}</td>
                  <td>${esc(s.cashier_name || "-")}</td>
                  <td class="num">${cur}${esc(s.tax_total)}</td>
                  <td class="num"><strong>${cur}${esc(s.total)}</strong></td>
                  <td><span class="badge ${s.status === "paid" ? "ok" : "danger"}">${esc(s.status)}</span></td>
                  <td style="display:flex;gap:4px;">
                    <button class="btn sm" data-print58="${esc(s.id)}">58mm</button>
                    <button class="btn sm" data-print80="${esc(s.id)}">80mm</button>
                    <button class="btn sm" data-printa4="${esc(s.id)}">A4</button>
                    ${s.status === "paid" ? `<button class="btn sm danger" data-void-sale="${esc(s.id)}">Void</button>` : ""}
                  </td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      </div>
    `;
    const findSale = (id) => sales.find((x) => x.id === id);
    host.querySelectorAll("[data-print58]").forEach((b) => b.addEventListener("click", () => openReceiptPrintWindow(findSale(b.dataset.print58), "58mm")));
    host.querySelectorAll("[data-print80]").forEach((b) => b.addEventListener("click", () => openReceiptPrintWindow(findSale(b.dataset.print80), "80mm")));
    host.querySelectorAll("[data-printa4]").forEach((b) => b.addEventListener("click", () => openReceiptPrintWindow(findSale(b.dataset.printa4), "A4")));
    host.querySelectorAll("[data-void-sale]").forEach((b) =>
      b.addEventListener("click", async () => {
        try {
          await api(`/api/sales/sales/${b.dataset.voidSale}/void/`, { method: "POST", body: JSON.stringify({ reason: "Counter void" }) });
          toast("Sale voided & stock restored");
          await loadCatalogData();
          renderSalesHistory(host);
        } catch (err) { toast(err.message, true); }
      })
    );
  }

  async function renderContacts(host) {
    const [customers, suppliers] = await Promise.all([api("/api/sales/customers/"), api("/api/intel/suppliers/")]);
    const cur = state.boot.profile?.currency_symbol || "₹";
    host.innerHTML = `
      <div class="page-header"><h2 class="page-title">Customers (Credit Limit &amp; Balance) &amp; Suppliers</h2></div>
      <div class="grid-2">
        <div class="panel">
          <div class="panel-head"><span>Customers (${customers.length})</span></div>
          <div class="panel-body">
            <div style="display:flex;gap:6px;margin-bottom:8px;flex-wrap:wrap;">
              <input id="cu-name" class="input" placeholder="Customer Name *" />
              <input id="cu-phone" class="input" placeholder="Phone" />
              <input id="cu-gst" class="input mono" placeholder="GSTIN" />
              <input id="cu-limit" class="input num" style="width:110px;" placeholder="Credit Limit" value="0.00" />
              <button id="cu-add" class="btn primary">Add Customer</button>
            </div>
            <table class="erp-table">
              <thead><tr><th>Name</th><th>Phone</th><th class="num">Limit</th><th class="num">Balance</th><th>Payment</th></tr></thead>
              <tbody>
                ${customers.map((c) => `
                  <tr>
                    <td><strong>${esc(c.name)}</strong></td>
                    <td class="mono">${esc(c.phone || "-")}</td>
                    <td class="num">${cur}${esc(c.credit_limit)}</td>
                    <td class="num"><strong>${cur}${esc(c.balance)}</strong></td>
                    <td><button class="btn sm" data-cu-pay="${esc(c.id)}">Receive Pay</button></td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
        </div>
        <div class="panel">
          <div class="panel-head"><span>Suppliers (${suppliers.length})</span></div>
          <div class="panel-body">
            <div style="display:flex;gap:6px;margin-bottom:8px;flex-wrap:wrap;">
              <input id="su-name" class="input" placeholder="Supplier Name *" />
              <input id="su-phone" class="input" placeholder="Phone" />
              <input id="su-gst" class="input mono" placeholder="GSTIN" />
              <button id="su-add" class="btn primary">Add Supplier</button>
            </div>
            <table class="erp-table">
              <thead><tr><th>Name</th><th>Phone</th><th>GSTIN</th><th class="num">Payable Balance</th></tr></thead>
              <tbody>
                ${suppliers.map((s) => `
                  <tr>
                    <td><strong>${esc(s.name)}</strong></td>
                    <td class="mono">${esc(s.phone || "-")}</td>
                    <td class="mono">${esc(s.gst_number || "-")}</td>
                    <td class="num"><strong>${cur}${esc(s.balance || "0.00")}</strong></td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    `;
    document.getElementById("cu-add")?.addEventListener("click", async () => {
      try {
        await api("/api/sales/customers/", {
          method: "POST",
          body: JSON.stringify({
            name: document.getElementById("cu-name").value.trim(),
            phone: document.getElementById("cu-phone").value.trim(),
            gst_number: document.getElementById("cu-gst").value.trim(),
            credit_limit: document.getElementById("cu-limit").value || "0.00",
          }),
        });
        toast("Customer saved");
        renderContacts(host);
      } catch (err) { toast(err.message, true); }
    });
    document.getElementById("su-add")?.addEventListener("click", async () => {
      try {
        await api("/api/intel/suppliers/", {
          method: "POST",
          body: JSON.stringify({
            name: document.getElementById("su-name").value.trim(),
            phone: document.getElementById("su-phone").value.trim(),
            gst_number: document.getElementById("su-gst").value.trim(),
          }),
        });
        toast("Supplier saved");
        renderContacts(host);
      } catch (err) { toast(err.message, true); }
    });
    host.querySelectorAll("[data-cu-pay]").forEach((b) =>
      b.addEventListener("click", async () => {
        const amt = prompt("Enter payment amount received:");
        if (!amt) return;
        try {
          await api(`/api/sales/customers/${b.dataset.cuPay}/payment/`, { method: "POST", body: JSON.stringify({ amount: amt }) });
          toast("Customer payment recorded");
          renderContacts(host);
        } catch (err) { toast(err.message, true); }
      })
    );
  }

  async function renderExpenses(host) {
    const res = await api("/api/sales/expenses/");
    const cur = state.boot.profile?.currency_symbol || "₹";
    host.innerHTML = `
      <div class="page-header">
        <h2 class="page-title">Expense Management</h2>
        <div style="display:flex;gap:8px;">
          <span class="badge">Daily: ${cur}${esc(res.daily_total)}</span>
          <span class="badge">Monthly: ${cur}${esc(res.monthly_total)}</span>
        </div>
      </div>
      <div class="grid-2">
        <div class="panel">
          <div class="panel-head"><span>Record Expense &amp; Category Totals</span></div>
          <div class="panel-body">
            <div style="display:flex;gap:6px;margin-bottom:10px;flex-wrap:wrap;">
              <input id="ex-name" class="input" placeholder="Expense Title *" />
              <input id="ex-cat" class="input" placeholder="Category (Rent, Power...)" value="General" />
              <input id="ex-amt" class="input num" style="width:110px;" placeholder="Amount" />
              <select id="ex-meth" class="input"><option value="cash">Cash</option><option value="upi">UPI</option><option value="bank">Bank</option></select>
              <button id="ex-add" class="btn primary">Save Expense</button>
            </div>
            <table class="erp-table">
              <thead><tr><th>Category</th><th class="num">Total</th></tr></thead>
              <tbody>${(res.category_totals || []).map((c) => `<tr><td>${esc(c.category)}</td><td class="num">${cur}${esc(c.total)}</td></tr>`).join("")}</tbody>
            </table>
          </div>
        </div>
        <div class="panel">
          <div class="panel-head"><span>Expense Entries (${(res.items || []).length})</span></div>
          <div class="panel-body">
            <table class="erp-table">
              <thead><tr><th>Date</th><th>Title</th><th>Category</th><th>Method</th><th class="num">Amount</th></tr></thead>
              <tbody>${(res.items || []).map((e) => `<tr><td>${esc(e.date)}</td><td>${esc(e.name)}</td><td>${esc(e.category)}</td><td>${esc(e.payment_method)}</td><td class="num">${cur}${esc(e.amount)}</td></tr>`).join("")}</tbody>
            </table>
          </div>
        </div>
      </div>
    `;
    document.getElementById("ex-add")?.addEventListener("click", async () => {
      try {
        await api("/api/sales/expenses/", {
          method: "POST",
          body: JSON.stringify({
            name: document.getElementById("ex-name").value.trim(),
            category: document.getElementById("ex-cat").value.trim() || "General",
            amount: document.getElementById("ex-amt").value || "0",
            payment_method: document.getElementById("ex-meth").value,
          }),
        });
        toast("Expense recorded");
        renderExpenses(host);
      } catch (err) { toast(err.message, true); }
    });
  }

  async function renderReports(host) {
    const rep = await api("/api/sales/reports/");
    const cur = state.boot.profile?.currency_symbol || "₹";
    host.innerHTML = `
      <div class="page-header">
        <h2 class="page-title">Financial, Profit &amp; GST Reports</h2>
        <div class="toolbar">
          <button id="rep-csv" class="btn sm">Export CSV</button>
          <button id="rep-print" class="btn sm primary">Print / Save PDF</button>
        </div>
      </div>
      <div class="kpi-grid">
        <div class="kpi-card"><div class="kpi-label">Gross Sales (${rep.sales_count})</div><div class="kpi-val">${cur}${esc(rep.gross_sales)}</div></div>
        <div class="kpi-card"><div class="kpi-label">Today's Sales</div><div class="kpi-val">${cur}${esc(rep.today_sales)}</div></div>
        <div class="kpi-card"><div class="kpi-label">COGS</div><div class="kpi-val">${cur}${esc(rep.cogs)}</div></div>
        <div class="kpi-card"><div class="kpi-label">Net Profit</div><div class="kpi-val">${cur}${esc(rep.net_profit)}</div></div>
      </div>
      <div class="grid-2" style="margin-top:10px;">
        <div class="panel">
          <div class="panel-head"><span>Profit, Refunds, Expenses &amp; Stock Valuation</span></div>
          <div class="panel-body">
            <table class="erp-table">
              <tbody>
                <tr><td>Gross Sales</td><td class="num">${cur}${esc(rep.gross_sales)}</td></tr>
                <tr><td>Sales Refunds</td><td class="num">-${cur}${esc(rep.refunds_total)}</td></tr>
                <tr><td>Cost of Goods Sold (COGS)</td><td class="num">-${cur}${esc(rep.cogs)}</td></tr>
                <tr><td>Operating Expenses</td><td class="num">-${cur}${esc(rep.expenses_total)}</td></tr>
                <tr><td><strong>Net Profit</strong></td><td class="num"><strong>${cur}${esc(rep.net_profit)}</strong></td></tr>
                <tr><td>Closing Stock Valuation (Cost)</td><td class="num">${cur}${esc(rep.stock_valuation)}</td></tr>
              </tbody>
            </table>
          </div>
        </div>
        <div class="panel">
          <div class="panel-head"><span>GST Summary &amp; Payment Split</span></div>
          <div class="panel-body">
            <table class="erp-table">
              <thead><tr><th>Tax / Method</th><th class="num">Amount</th></tr></thead>
              <tbody>
                <tr><td>CGST Output</td><td class="num">${cur}${esc(rep.gst_summary?.cgst || "0.00")}</td></tr>
                <tr><td>SGST Output</td><td class="num">${cur}${esc(rep.gst_summary?.sgst || "0.00")}</td></tr>
                <tr><td>IGST Output</td><td class="num">${cur}${esc(rep.gst_summary?.igst || "0.00")}</td></tr>
                ${(rep.payment_methods || []).map((pm) => `<tr><td>Paid via ${esc(pm.method.toUpperCase())}</td><td class="num">${cur}${esc(pm.total)}</td></tr>`).join("")}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    `;
    document.getElementById("rep-print")?.addEventListener("click", () => window.print());
    document.getElementById("rep-csv")?.addEventListener("click", () => {
      const rows = [
        ["Metric", "Amount"],
        ["Gross Sales", rep.gross_sales],
        ["Today Sales", rep.today_sales],
        ["Refunds", rep.refunds_total],
        ["COGS", rep.cogs],
        ["Expenses", rep.expenses_total],
        ["Net Profit", rep.net_profit],
        ["CGST", rep.gst_summary?.cgst || "0.00"],
        ["SGST", rep.gst_summary?.sgst || "0.00"],
        ["IGST", rep.gst_summary?.igst || "0.00"],
        ["Stock Valuation", rep.stock_valuation],
      ];
      const csv = rows.map((r) => r.join(",")).join("\n");
      const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = "al-pos-financial-report.csv";
      a.click();
    });
  }

  function renderLicensing(host) {
    const lic = state.boot.license;
    host.innerHTML = `
      <div class="page-header"><h2 class="page-title">${esc(t("nav.licensing"))}</h2></div>
      <div class="grid-2">
        <div class="panel">
          <div class="panel-head"><span>Activate Offline License (AL1- / .alposlic / TK1- / .terplic)</span></div>
          <div class="panel-body">
            <div class="alert info" style="margin-bottom:10px;">
              <strong>Machine Fingerprint (System ID):</strong> <span class="mono">${esc(lic.system_id)}</span><br/>
              Status: <strong>${esc((lic.mode || "").toUpperCase())}</strong> · Plan: <strong>${esc(lic.plan || "")}</strong> · Expiry: <strong>${esc(lic.permanent ? "Lifetime" : (lic.expiry_date || (lic.expires_at || "").slice(0, 10) || "Trial"))}</strong>
            </div>
            <div class="field"><label>Customer / Shop Name</label><input id="lic-cust" class="input" value="${esc(state.boot.profile.business_name)}" /></div>
            <div class="field" style="margin-top:8px;"><label>Paste Activation Key (AL1-... or TK1-...)</label><textarea id="lic-key" class="input mono" rows="4"></textarea></div>
            <div class="field" style="margin-top:8px;"><label>Or Upload License File (.alposlic / .terplic)</label><input id="lic-file" type="file" class="input" /></div>
            <div style="margin-top:10px;"><button id="lic-activate" class="btn primary">Activate License</button></div>
          </div>
        </div>
        <div class="panel">
          <div class="panel-head"><span>Bought &amp; Unlocked Features (${(lic.enabled_modules || []).length})</span></div>
          <div class="panel-body">
            <div style="margin-bottom:10px;font-size:12px;color:var(--fg-muted);">Allowed Business Modes: <span class="mono">${esc((lic.allowed_modes || []).join(", "))}</span></div>
            ${renderLicenseFeaturesBadges(lic)}
          </div>
        </div>
      </div>
      <div class="panel" style="margin-top:10px;">
        <div class="panel-head"><span>License History (${(lic.history || []).length})</span></div>
        <div class="panel-body">
          <table class="erp-table">
            <thead><tr><th>Date</th><th>License ID</th><th>Format</th><th>Plan</th><th>Expiry</th></tr></thead>
            <tbody>${(lic.history || []).map((h) => `<tr><td>${esc((h.activated_at||"").slice(0,10))}</td><td class="mono">${esc(h.license_id)}</td><td>${esc(h.format)}</td><td>${esc(h.plan)}</td><td>${esc(h.expiry_date || "Lifetime")}</td></tr>`).join("")}</tbody>
          </table>
        </div>
      </div>
    `;
    document.getElementById("lic-activate")?.addEventListener("click", async () => {
      const fileInput = document.getElementById("lic-file");
      const cust = document.getElementById("lic-cust").value.trim();
      try {
        if (fileInput.files.length > 0) {
          const fd = new FormData();
          fd.append("file", fileInput.files[0]);
          fd.append("customer", cust);
          await api("/api/licensing/activate/", { method: "POST", body: fd });
        } else {
          await api("/api/licensing/activate/", { method: "POST", body: JSON.stringify({ activation_key: document.getElementById("lic-key").value.trim(), customer: cust }) });
        }
        toast("License activated cleanly");
        await loadBootstrap();
      } catch (err) { toast(err.message, true); }
    });
  }

  async function renderUsers(host) {
    const [users, logs] = await Promise.all([api("/api/core/users/"), api("/api/core/audit/")]);
    host.innerHTML = `
      <div class="page-header"><h2 class="page-title">${esc(t("nav.users"))}</h2></div>
      <div class="grid-2">
        <div class="panel">
          <div class="panel-head"><span>Local Accounts</span></div>
          <div class="panel-body">
            <div style="display:flex;gap:6px;margin-bottom:10px;flex-wrap:wrap;">
              <input id="u-name" class="input" placeholder="Username" />
              <input id="u-pass" type="password" class="input" placeholder="Password (6+)" />
              <select id="u-role" class="input"><option value="cashier">Cashier</option><option value="manager">Manager</option><option value="technician">Technician</option><option value="waiter">Waiter</option><option value="administrator">Administrator</option></select>
              <button id="u-add" class="btn primary">Add User</button>
            </div>
            <table class="erp-table">
              <thead><tr><th>Username</th><th>Role</th><th>Permissions</th></tr></thead>
              <tbody>${users.map((u) => `<tr><td><strong>${esc(u.username)}</strong></td><td>${esc(u.role)}</td><td>${u.effective_permissions.length} perms</td></tr>`).join("")}</tbody>
            </table>
          </div>
        </div>
        <div class="panel">
          <div class="panel-head"><span>Security & Activity Audit Log</span></div>
          <div class="panel-body">
            <table class="erp-table">
              <thead><tr><th>Time</th><th>User</th><th>Action</th></tr></thead>
              <tbody>${logs.slice(0, 40).map((l) => `<tr><td>${esc(l.created_at.slice(0,19).replace("T"," "))}</td><td>${esc(l.username || "-")}</td><td>${esc(l.action)}</td></tr>`).join("")}</tbody>
            </table>
          </div>
        </div>
      </div>
    `;
    document.getElementById("u-add")?.addEventListener("click", async () => {
      try {
        await api("/api/core/users/", { method: "POST", body: JSON.stringify({ username: document.getElementById("u-name").value.trim(), password: document.getElementById("u-pass").value, role: document.getElementById("u-role").value }) });
        toast("User created");
        renderUsers(host);
      } catch (err) { toast(err.message, true); }
    });
  }

  async function renderBackups(host) {
    const res = await api("/api/core/backup/");
    host.innerHTML = `
      <div class="page-header">
        <h2 class="page-title">${esc(t("nav.backup"))}</h2>
        <button id="bk-create" class="btn primary">Create Verified Backup Now</button>
      </div>
      <div class="panel">
        <div class="panel-head"><span>Local Backups (${esc(res.backup_dir)})</span></div>
        <div class="panel-body">
          <table class="erp-table">
            <thead><tr><th>Archive</th><th class="num">Size (bytes)</th><th>Created</th><th>Action</th></tr></thead>
            <tbody>${(res.backups || []).map((b) => `<tr><td class="mono">${esc(b.filename)}</td><td class="num">${b.size}</td><td>${esc(b.modified_at.slice(0,19).replace("T"," "))}</td><td><button class="btn sm" data-restore="${esc(b.filename)}">Verify & Restore</button></td></tr>`).join("")}</tbody>
          </table>
        </div>
      </div>
    `;
    document.getElementById("bk-create")?.addEventListener("click", async () => {
      try {
        await api("/api/core/backup/", { method: "POST", body: JSON.stringify({}) });
        toast("Verified SHA-256 backup archive created");
        renderBackups(host);
      } catch (err) { toast(err.message, true); }
    });
    host.querySelectorAll("[data-restore]").forEach((btn) =>
      btn.addEventListener("click", async () => {
        try {
          const r = await api("/api/core/backup/restore/", { method: "POST", body: JSON.stringify({ filename: btn.getAttribute("data-restore") }) });
          toast(`Restored cleanly (safety backup: ${r.safety_backup})`);
          await loadBootstrap();
        } catch (err) { toast(err.message, true); }
      })
    );
  }

  loadBootstrap().catch((err) => {
    document.getElementById("app").innerHTML = `<div class="boot-state">Failed to start AL POS ERP: ${esc(err.message)}</div>`;
  });
})();

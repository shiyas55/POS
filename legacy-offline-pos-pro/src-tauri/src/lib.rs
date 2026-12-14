pub mod database;
pub mod money;
pub mod printing;
pub mod security;

mod catalog;
mod transactions;

use chrono::Utc;
use database::{Database, Result};
use serde_json::{json, Map, Value};
use std::{
    collections::HashMap,
    path::{Path, PathBuf},
};

pub fn id() -> String {
    uuid::Uuid::new_v4().to_string()
}

pub fn now() -> String {
    Utc::now().to_rfc3339_opts(chrono::SecondsFormat::Millis, true)
}

pub fn strv<'a>(v: &'a Value, k: &str) -> &'a str {
    v[k].as_str().unwrap_or("")
}

pub fn int(v: &Value, k: &str) -> i64 {
    v[k].as_i64().unwrap_or(0)
}

pub fn required(v: &Value, k: &str) -> Result<String> {
    let s = strv(v, k).trim();
    if s.is_empty() || s.len() > 255 {
        Err(format!("{k} is required (maximum 255 characters)"))
    } else {
        Ok(s.to_owned())
    }
}

pub fn number(v: &Value, k: &str, min: i64, max: i64) -> Result<i64> {
    let n = v[k].as_i64().ok_or(format!("{k} must be an integer"))?;
    if n < min || n > max {
        Err(format!("{k} is out of range"))
    } else {
        Ok(n)
    }
}

pub fn nullable(v: &Value, k: &str) -> Value {
    if strv(v, k).is_empty() {
        Value::Null
    } else {
        v[k].clone()
    }
}

#[derive(Clone)]
pub struct Session {
    pub user: Value,
    pub expires: i64,
}

#[derive(Clone)]
pub struct OverrideToken {
    pub permission: String,
    pub authorizer_id: String,
    pub expires: i64,
}

pub struct App {
    pub db: Database,
    pub dir: PathBuf,
    pub license: security::licensing::License,
    sessions: HashMap<String, Session>,
    overrides: HashMap<String, OverrideToken>,
    failures: HashMap<String, (u32, i64)>,
}

impl App {
    pub fn open(dir: &Path) -> Result<Self> {
        std::fs::create_dir_all(dir).map_err(|e| e.to_string())?;
        let config = dir.join("database.json");
        let db = if config.exists() {
            let conf: Value =
                serde_json::from_slice(&std::fs::read(config).map_err(|e| e.to_string())?)
                    .map_err(|e| e.to_string())?;
            if strv(&conf, "provider") == "sqlserver" {
                #[cfg(feature = "sqlserver")]
                {
                    Database::SqlServer(database::sqlserver::Server::connect(strv(
                        &conf,
                        "connection_string",
                    ))?)
                }
                #[cfg(not(feature = "sqlserver"))]
                {
                    return Err(
                        "This build does not include SQL Server. Install the Windows SQL Server edition."
                            .into(),
                    );
                }
            } else {
                Database::open(&dir.join("pos.db"))?
            }
        } else {
            Database::open(&dir.join("pos.db"))?
        };
        let mut app = Self {
            db,
            dir: dir.into(),
            license: security::licensing::License::open(dir)?,
            sessions: HashMap::new(),
            overrides: HashMap::new(),
            failures: HashMap::new(),
        };
        app.initialize()?;
        if app.setting("auto_backup") == json!(true) {
            app.auto_backup()?;
        }
        Ok(app)
    }

    fn initialize(&mut self) -> Result<()> {
        for (role, name) in [
            ("admin", "Administrator"),
            ("manager", "Manager"),
            ("cashier", "Cashier"),
            ("technician", "Technician"),
        ] {
            if self
                .db
                .rows("SELECT id FROM roles WHERE id=?", &[role.into()])?
                .is_empty()
            {
                self.db
                    .exec("INSERT INTO roles(id,name) VALUES(?,?)", &[role.into(), name.into()])?;
            }
        }
        for (perm, name) in security::PERMISSIONS {
            if self
                .db
                .rows("SELECT id FROM permissions WHERE id=?", &[(*perm).into()])?
                .is_empty()
            {
                self.db.exec(
                    "INSERT INTO permissions(id,name) VALUES(?,?)",
                    &[(*perm).into(), (*name).into()],
                )?;
            }
        }
        let defaults = json!({
            "shop_id": "SHOP-001",
            "business_name": "Offline POS Pro",
            "business_logo": "",
            "business_tagline": "",
            "address": "",
            "phone": "",
            "email": "",
            "tax_number": "",
            "currency": "INR",
            "currency_symbol": "₹",
            "invoice_prefix": "INV",
            "allow_negative": false,
            "theme": "dark",
            "layout": "desktop",
            "scanner_suffix": "Enter",
            "receipt_width": 80,
            "receipt_footer": "Thank you for shopping with us!",
            "auto_backup": true,
            "receipt_printer": "",
            "label_printer": "",
            "label_protocol": "TSPL",
            "cash_drawer": false,
            "tax_mode": "inclusive",
            "default_discount_bp": 0,
            "label_darkness": 8,
            "label_speed": 4,
            "startup_fullscreen": true,
            "auto_start": true
        });
        for (k, v) in defaults.as_object().unwrap() {
            if self
                .db
                .rows("SELECT id FROM settings WHERE id=?", &[k.to_string().into()])?
                .is_empty()
            {
                self.db.exec(
                    "INSERT INTO settings(id,value) VALUES(?,?)",
                    &[k.to_string().into(), v.to_string().into()],
                )?;
            }
        }
        Ok(())
    }

    fn auto_backup(&mut self) -> Result<()> {
        let dir = self.dir.join("backups");
        std::fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
        let extension = if self.db.kind() == "SQLite" {
            "db"
        } else {
            "bak"
        };
        let dest = dir.join(format!("daily-{}.{}", Utc::now().format("%Y-%m-%d"), extension));
        if !dest.exists() {
            self.db.backup(&dest)?;
        }
        Ok(())
    }

    pub fn setting(&mut self, k: &str) -> Value {
        self.db
            .one("SELECT value FROM settings WHERE id=?", &[k.to_string().into()])
            .ok()
            .and_then(|v| serde_json::from_str(strv(&v, "value")).ok())
            .unwrap_or(Value::Null)
    }

    pub fn transaction<F>(&mut self, f: F) -> Result<Value>
    where
        F: FnOnce(&mut Self) -> Result<Value>,
    {
        self.db.begin()?;
        match f(self) {
            Ok(v) => {
                if let Err(e) = self.db.commit() {
                    self.db.rollback();
                    return Err(e);
                }
                Ok(v)
            }
            Err(e) => {
                self.db.rollback();
                Err(e)
            }
        }
    }

    pub fn audit(&mut self, user: &str, action: &str, entity: &str, detail: &str) -> Result<()> {
        self.db.exec(
            "INSERT INTO audit_logs(id,user_id,created_at,action,entity_id,detail) VALUES(?,?,?,?,?,?)",
            &[
                id().into(),
                user.into(),
                now().into(),
                action.into(),
                entity.into(),
                detail.into(),
            ],
        )?;
        Ok(())
    }

    pub fn insert(&mut self, table: &str, fields: &Map<String, Value>) -> Result<()> {
        let keys: Vec<_> = fields.keys().cloned().collect();
        let sql = format!(
            "INSERT INTO {table}({}) VALUES({})",
            keys.join(","),
            vec!["?"; keys.len()].join(",")
        );
        self.db.exec(
            &sql,
            &keys.iter().map(|k| fields[k].clone()).collect::<Vec<_>>(),
        )?;
        Ok(())
    }

    pub fn update(&mut self, table: &str, key: &str, fields: &Map<String, Value>) -> Result<()> {
        let mut args: Vec<_> = fields.values().cloned().collect();
        args.push(key.into());
        let sql = format!(
            "UPDATE {table} SET {} WHERE id=?",
            fields
                .keys()
                .map(|k| format!("{k}=?"))
                .collect::<Vec<_>>()
                .join(",")
        );
        if self.db.exec(&sql, &args)? == 0 {
            return Err("Record not found".into());
        }
        Ok(())
    }

    pub fn user_permissions_list(&mut self, uid: &str, role: &str) -> Result<Vec<String>> {
        let row = self
            .db
            .one("SELECT custom_permissions FROM users WHERE id=?", &[uid.into()])?;
        if int(&row, "custom_permissions") == 1 {
            let rows = self.db.rows(
                "SELECT permission_id FROM user_permissions WHERE user_id=?",
                &[uid.into()],
            )?;
            Ok(rows
                .into_iter()
                .map(|r| strv(&r, "permission_id").to_string())
                .collect())
        } else {
            Ok(security::role_permissions(role)
                .into_iter()
                .map(str::to_string)
                .collect())
        }
    }

    pub fn has_permission(&mut self, uid: &str, role: &str, permission: &str) -> bool {
        if permission == "read" {
            return true;
        }
        self.user_permissions_list(uid, role)
            .map(|list| list.iter().any(|p| p == permission))
            .unwrap_or_else(|_| security::allowed(role, permission))
    }

    pub fn can_perform(
        &mut self,
        uid: &str,
        role: &str,
        permission: &str,
        override_token: &str,
    ) -> bool {
        if self.has_permission(uid, role, permission) {
            return true;
        }
        if override_token.is_empty() {
            return false;
        }
        let now_ts = Utc::now().timestamp();
        self.overrides
            .get(override_token)
            .is_some_and(|o| o.expires > now_ts && o.permission == permission)
    }

    pub fn consume_override(&mut self, token: &str) {
        self.overrides.remove(token);
    }

    pub fn call(&mut self, command: &str, args: Value, token: &str) -> Result<Value> {
        match command {
            "status" => {
                return Ok(json!({
                    "needs_setup": int(&self.db.one("SELECT COUNT(*) AS count FROM users", &[])?, "count") == 0,
                    "license": self.license.status()?,
                    "database": self.db.kind(),
                    "version": "1.0.0",
                    "business_name": self.setting("business_name").as_str().unwrap_or("Offline POS Pro"),
                    "business_logo": self.setting("business_logo").as_str().unwrap_or(""),
                    "shop_id": self.setting("shop_id").as_str().unwrap_or("SHOP-001")
                }))
            }
            "setup" => return self.setup(args),
            "login" => return self.login(args),
            _ => {}
        }

        let session = self
            .sessions
            .get(token)
            .filter(|s| s.expires > Utc::now().timestamp())
            .cloned()
            .ok_or("Session expired. Sign in again.")?;
        let user = self.db.one(
            "SELECT id,name,username,role,active,custom_permissions FROM users WHERE id=?",
            &[session.user["id"].clone()],
        )?;
        if int(&user, "active") != 1 {
            return Err("This user account is disabled".into());
        }
        let role = strv(&user, "role");
        let uid = strv(&user, "id");
        let override_tok = strv(&args, "override_token");

        let permission = match command {
            "snapshot" | "sale_detail" | "stock_history" | "logout" | "authorize" => "read",
            "checkout" => "sale",
            "hold" | "resume" | "discard_hold" => "hold",
            "save_product" => {
                if strv(&args, "id").is_empty() {
                    "add_products"
                } else {
                    "edit_products"
                }
            }
            "import_products" => "add_products",
            "archive_product" | "delete_product" => "delete_products",
            "save_category" => "edit_products",
            "adjust_stock" | "bulk_stock" => "inventory",
            "purchase" | "supplier_payment" | "save_supplier" => "purchases",
            "refund" => "refund_sales",
            "void_sale" => "void_sales",
            "save_customer" | "customer_payment" => "customers",
            "save_expense" => "expenses",
            "save_user" => "manage_users",
            "save_settings" | "demo" => "configure_settings",
            "activate" => "license",
            "backup" => "backup",
            "restore" => "restore",
            "printers"
            | "print_raw"
            | "open_drawer"
            | "save_barcode_template"
            | "delete_barcode_template" => "print",
            _ => return Err("Unknown command".into()),
        };

        if !self.can_perform(uid, role, permission, override_tok) {
            return Err(format!("Your role cannot perform this action ({permission})"));
        }

        if !matches!(
            command,
            "snapshot"
                | "sale_detail"
                | "stock_history"
                | "activate"
                | "backup"
                | "restore"
                | "logout"
                | "printers"
                | "print_raw"
                | "open_drawer"
                | "authorize"
        ) && !self.license.status()?["active"]
            .as_bool()
            .unwrap_or(false)
        {
            return Err(
                "Licence expired. Activate a key to continue. Your records and backups remain available."
                    .into(),
            );
        }

        match command {
            "logout" => {
                self.sessions.remove(token);
                Ok(json!({ "ok": true }))
            }
            "authorize" => self.authorize(&args, uid),
            "snapshot" => self.snapshot(&user),
            "save_product" => self.transaction(|s| s.save_product(&args, uid)),
            "archive_product" => self.transaction(|s| {
                s.db.exec("UPDATE products SET active=0 WHERE id=?", &[args["id"].clone()])?;
                s.audit(uid, "archive_product", strv(&args, "id"), "")?;
                Ok(json!({ "ok": true }))
            }),
            "delete_product" => self.transaction(|s| s.delete_product(&args, uid)),
            "import_products" => self.transaction(|s| {
                let rows = args["rows"].as_array().ok_or("Expected CSV rows")?;
                if rows.len() > 10000 {
                    return Err("Import a maximum of 10,000 products at a time".into());
                }
                for row in rows {
                    s.save_product(row, uid)?;
                }
                Ok(json!({ "count": rows.len() }))
            }),
            "bulk_stock" => self.transaction(|s| s.bulk_stock(&args, uid)),
            "save_category" => self.transaction(|s| s.save_category(&args, uid)),
            "save_customer" => self.transaction(|s| s.save_contact("customers", &args, uid)),
            "save_supplier" => self.transaction(|s| s.save_contact("suppliers", &args, uid)),
            "save_expense" => self.transaction(|s| s.save_expense(&args, uid)),
            "save_user" => self.transaction(|s| s.save_user(&args, uid)),
            "save_settings" => self.transaction(|s| s.save_settings(&args, uid)),
            "save_barcode_template" => self.transaction(|s| s.save_barcode_template(&args, uid)),
            "delete_barcode_template" => {
                self.transaction(|s| s.delete_barcode_template(&args, uid))
            }
            "adjust_stock" => self.transaction(|s| s.adjust(&args, uid)),
            "checkout" => self.transaction(|s| s.checkout(&args, &user)),
            "void_sale" => self.transaction(|s| s.void_sale(&args, uid)),
            "purchase" => self.transaction(|s| s.purchase(&args, uid)),
            "refund" => self.transaction(|s| s.refund(&args, uid)),
            "customer_payment" => self.transaction(|s| s.account_payment("customers", &args, uid)),
            "supplier_payment" => self.transaction(|s| s.account_payment("suppliers", &args, uid)),
            "hold" => self.transaction(|s| s.hold(&args, uid)),
            "resume" => {
                let row = self
                    .db
                    .one("SELECT * FROM held_sales WHERE id=?", &[args["id"].clone()])?;
                Ok(json!({
                    "id": row["id"],
                    "cart": serde_json::from_str::<Value>(strv(&row, "payload")).map_err(|e| e.to_string())?
                }))
            }
            "discard_hold" => self.transaction(|s| {
                s.db.exec(
                    "DELETE FROM held_sale_items WHERE held_sale_id=?",
                    &[args["id"].clone()],
                )?;
                s.db.exec("DELETE FROM held_sales WHERE id=?", &[args["id"].clone()])?;
                s.audit(uid, "discard_hold", strv(&args, "id"), "")?;
                Ok(json!({ "ok": true }))
            }),
            "sale_detail" => self.sale_detail(strv(&args, "id")),
            "stock_history" => Ok(json!(self.db.rows(
                "SELECT m.*,p.name AS product_name,p.unit AS unit,u.name AS user_name FROM stock_movements m JOIN products p ON p.id=m.product_id JOIN users u ON u.id=m.user_id WHERE product_id=? ORDER BY created_at DESC",
                &[args["id"].clone()]
            )?)),
            "activate" => {
                let status = self.license.activate(strv(&args, "key"), strv(&args, "customer"))?;
                self.audit(uid, "activate_license", "", "")?;
                Ok(status)
            }
            "backup" => {
                let name = format!(
                    "pos-backup-{}.{}",
                    Utc::now().format("%Y%m%d-%H%M%S-%f"),
                    if self.db.kind() == "SQLite" { "db" } else { "bak" }
                );
                let path = if strv(&args, "path").is_empty() {
                    let d = self.dir.join("backups");
                    std::fs::create_dir_all(&d).map_err(|e| e.to_string())?;
                    d.join(name)
                } else {
                    PathBuf::from(strv(&args, "path"))
                };
                if path.exists() {
                    return Err(
                        "Choose a new backup filename to preserve the existing backup".into(),
                    );
                }
                self.db.backup(&path)?;
                self.audit(uid, "backup", "", &path.to_string_lossy())?;
                Ok(json!({ "path": path }))
            }
            "restore" => {
                if strv(&args, "confirmation") != "RESTORE" {
                    return Err("Type RESTORE to confirm".into());
                }
                let source = PathBuf::from(required(&args, "path")?);
                if !source.is_file() {
                    return Err("Backup file not found".into());
                }
                let safety = self.dir.join(format!("before-restore-{}.db", id()));
                self.db.backup(&safety)?;
                self.db.restore(&source)?;
                self.sessions.clear();
                self.overrides.clear();
                Ok(json!({ "ok": true, "safety_backup": safety }))
            }
            "printers" => printing::printers(),
            "print_raw" => {
                let printer = required(&args, "printer")?;
                printing::print(&printer, &args)
            }
            "open_drawer" => {
                let printer = required(&args, "printer")?;
                printing::print(&printer, &json!({ "protocol": "DRAWER" }))
            }
            "demo" => self.transaction(|s| s.demo(uid)),
            _ => Err("Unknown command".into()),
        }
    }

    fn authorize(&mut self, args: &Value, requester_uid: &str) -> Result<Value> {
        let username = required(args, "username")?.to_lowercase();
        let password = strv(args, "password");
        let permission = required(args, "permission")?;
        let auth_user = self
            .db
            .one("SELECT * FROM users WHERE username=?", &[username.into()])
            .map_err(|_| "Incorrect authorizing username or password".to_string())?;
        if int(&auth_user, "active") != 1
            || !security::verify(password, strv(&auth_user, "password_hash"))
        {
            return Err("Incorrect authorizing username or password".into());
        }
        let auth_id = strv(&auth_user, "id");
        let auth_role = strv(&auth_user, "role");
        if !self.has_permission(auth_id, auth_role, &permission) {
            return Err("Selected user does not have permission to authorize this action".into());
        }
        let tok = id();
        self.overrides.insert(
            tok.clone(),
            OverrideToken {
                permission: permission.clone(),
                authorizer_id: auth_id.to_string(),
                expires: Utc::now().timestamp() + 300,
            },
        );
        self.audit(
            requester_uid,
            "override_authorized",
            auth_id,
            &format!("{} authorized by {}", permission, strv(&auth_user, "username")),
        )?;
        Ok(json!({
            "override_token": tok,
            "authorized_by": strv(&auth_user, "name")
        }))
    }

    fn setup(&mut self, args: Value) -> Result<Value> {
        let hash = security::hash(strv(&args, "password"))?;
        let username = required(&args, "username")?.to_lowercase();
        let name = required(&args, "name")?;
        self.transaction(|s| {
            if int(
                &s.db.one("SELECT COUNT(*) AS count FROM users", &[])?,
                "count",
            ) != 0
            {
                return Err("An administrator already exists".into());
            }
            s.db.exec(
                "INSERT INTO users(id,name,username,password_hash,role,active,created_at) VALUES(?,?,?,?,?,?,?)",
                &[
                    id().into(),
                    name.into(),
                    username.into(),
                    hash.into(),
                    "admin".into(),
                    1.into(),
                    now().into(),
                ],
            )?;
            if !strv(&args, "business_name").is_empty() {
                s.db.exec(
                    "UPDATE settings SET value=? WHERE id=?",
                    &[args["business_name"].to_string().into(), "business_name".into()],
                )?;
            }
            if !strv(&args, "shop_id").is_empty() {
                s.db.exec(
                    "UPDATE settings SET value=? WHERE id=?",
                    &[args["shop_id"].to_string().into(), "shop_id".into()],
                )?;
            }
            Ok(json!({ "ok": true }))
        })
    }

    fn login(&mut self, args: Value) -> Result<Value> {
        let username = required(&args, "username")?.to_lowercase();
        let t = Utc::now().timestamp();
        if self
            .failures
            .get(&username)
            .is_some_and(|(n, at)| *n >= 5 && t - *at < 60)
        {
            return Err("Too many attempts. Wait one minute before trying again.".into());
        }
        let user = self
            .db
            .one("SELECT * FROM users WHERE username=?", &[username.clone().into()]);
        let valid = user.as_ref().is_ok_and(|u| {
            int(u, "active") == 1 && security::verify(strv(&args, "password"), strv(u, "password_hash"))
        });
        if !valid {
            let x = self.failures.entry(username).or_insert((0, t));
            if t - x.1 >= 60 {
                *x = (0, t);
            }
            x.0 += 1;
            return Err("Incorrect username or password".into());
        }
        self.failures.remove(&username);
        let mut user = user?;
        user.as_object_mut().unwrap().remove("password_hash");
        let token = id() + &id();
        self.sessions.insert(
            token.clone(),
            Session {
                user: user.clone(),
                expires: t + 12 * 3600,
            },
        );
        Ok(json!({ "token": token, "user": user }))
    }

    fn snapshot(&mut self, user: &Value) -> Result<Value> {
        let mut out = Map::new();
        let role = strv(user, "role");
        let uid = strv(user, "id");
        let effective_perms = self.user_permissions_list(uid, role)?;
        let can_users = effective_perms.iter().any(|p| p == "manage_users") || role == "admin" || role == "technician";
        let can_reports = effective_perms.iter().any(|p| p == "view_reports") || role != "cashier";

        for (key, sql) in [
            ("categories", "SELECT * FROM categories ORDER BY name"),
            ("brands", "SELECT * FROM brands ORDER BY name"),
            ("products", "SELECT p.*,c.name AS category FROM products p LEFT JOIN categories c ON c.id=p.category_id ORDER BY p.name"),
            ("customers", "SELECT * FROM customers ORDER BY name"),
            ("sales", "SELECT s.*,c.name AS customer_name,u.name AS cashier FROM sales s LEFT JOIN customers c ON c.id=s.customer_id JOIN users u ON u.id=s.user_id ORDER BY s.created_at DESC"),
            ("held_sales", "SELECT id,name,user_id,created_at FROM held_sales ORDER BY created_at"),
            ("barcode_templates", "SELECT * FROM barcode_templates ORDER BY name"),
        ] {
            let mut rows = self.db.rows(sql, &[])?;
            if key == "products" && !can_reports {
                for p in &mut rows {
                    p.as_object_mut().unwrap().remove("cost");
                }
            }
            out.insert(key.into(), rows.into());
        }

        for (key, sql) in [
            ("suppliers", "SELECT * FROM suppliers ORDER BY name"),
            ("purchases", "SELECT p.*,s.name AS supplier_name FROM purchases p JOIN suppliers s ON s.id=p.supplier_id ORDER BY created_at DESC"),
            ("expenses", "SELECT * FROM expenses ORDER BY date DESC"),
            ("stock_movements", "SELECT m.*,p.name AS product_name FROM stock_movements m JOIN products p ON p.id=m.product_id ORDER BY created_at DESC"),
            ("sale_items", "SELECT * FROM sale_items"),
            ("sale_payments", "SELECT * FROM sale_payments"),
            ("refunds", "SELECT * FROM refunds ORDER BY created_at DESC"),
            ("refund_items", "SELECT * FROM refund_items"),
            ("account_payments", "SELECT * FROM account_payments ORDER BY created_at DESC"),
        ] {
            let show = match key {
                "sale_items" | "sale_payments" | "refunds" | "refund_items" => {
                    effective_perms.iter().any(|p| p == "view_sales") || can_reports
                }
                _ => can_reports || role != "cashier",
            };
            out.insert(
                key.into(),
                if show {
                    json!(self.db.rows(sql, &[])?)
                } else {
                    json!([])
                },
            );
        }

        if can_users {
            let mut users = self.db.rows(
                "SELECT id,name,username,role,active,custom_permissions,created_at FROM users ORDER BY name",
                &[],
            )?;
            for u in &mut users {
                let u_id = strv(u, "id").to_string();
                let u_role = strv(u, "role").to_string();
                let perms = self.user_permissions_list(&u_id, &u_role)?;
                u.as_object_mut().unwrap().insert("permissions".into(), json!(perms));
            }
            out.insert("users".into(), json!(users));
        } else {
            out.insert("users".into(), json!([]));
        }

        let mut settings = Map::new();
        for r in self.db.rows("SELECT * FROM settings", &[])? {
            settings.insert(
                strv(&r, "id").into(),
                serde_json::from_str(strv(&r, "value")).unwrap_or(Value::Null),
            );
        }
        let mut user_with_perms = user.clone();
        user_with_perms
            .as_object_mut()
            .unwrap()
            .insert("permissions".into(), json!(effective_perms));

        out.insert("settings".into(), settings.into());
        out.insert("user".into(), user_with_perms);
        out.insert("all_permissions".into(), json!(security::PERMISSIONS.iter().map(|(id, name)| json!({"id": id, "name": name})).collect::<Vec<_>>()));
        out.insert("license".into(), self.license.status()?);
        out.insert("database".into(), self.db.kind().into());
        out.insert(
            "audit_logs".into(),
            if can_users {
                json!(self
                    .db
                    .rows(
                        "SELECT a.*,u.name AS user_name FROM audit_logs a LEFT JOIN users u ON u.id=a.user_id ORDER BY created_at DESC",
                        &[]
                    )?
                    .into_iter()
                    .take(200)
                    .collect::<Vec<_>>())
            } else {
                json!([])
            },
        );
        let backups = std::fs::read_dir(self.dir.join("backups"))
            .ok()
            .into_iter()
            .flatten()
            .filter_map(|e| e.ok())
            .filter(|e| e.path().is_file())
            .map(|e| {
                json!({
                    "name": e.file_name().to_string_lossy(),
                    "path": e.path(),
                    "size": e.metadata().map(|m| m.len()).unwrap_or(0)
                })
            })
            .collect::<Vec<_>>();
        out.insert("backups".into(), backups.into());
        Ok(out.into())
    }

    fn sale_detail(&mut self, key: &str) -> Result<Value> {
        Ok(json!({
            "sale": self.db.one(
                "SELECT s.*,c.name AS customer_name,u.name AS cashier FROM sales s LEFT JOIN customers c ON c.id=s.customer_id JOIN users u ON u.id=s.user_id WHERE s.id=?",
                &[key.into()]
            )?,
            "items": self.db.rows("SELECT * FROM sale_items WHERE sale_id=?", &[key.into()])?,
            "payments": self.db.rows("SELECT * FROM sale_payments WHERE sale_id=?", &[key.into()])?,
            "refunds": self.db.rows("SELECT * FROM refunds WHERE sale_id=?", &[key.into()])?
        }))
    }
}

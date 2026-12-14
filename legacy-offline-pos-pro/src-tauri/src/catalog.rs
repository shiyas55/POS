use crate::*;

impl App {
    pub fn save_product(&mut self, v: &Value, uid: &str) -> Result<Value> {
        let name = required(v, "name")?;
        let sku = required(v, "sku")?;
        let price = number(v, "price", 0, 100_000_000_000)?;
        let cost = number(v, "cost", 0, 100_000_000_000)?;
        let tax = number(v, "tax_bp", 0, 10000)?;
        let min = number(v, "min_stock", 0, 1_000_000_000)?;
        let default_qty = if v["default_quantity"].is_i64() {
            number(v, "default_quantity", 1, 1_000_000_000)?
        } else {
            1000
        };
        let age_restriction = if v["age_restriction"].is_i64() {
            number(v, "age_restriction", 0, 120)?
        } else {
            0
        };
        let barcode = strv(v, "barcode").trim();
        if barcode.len() > 100 {
            return Err("Barcode is too long".into());
        }
        let brand = strv(v, "brand").trim();
        if !brand.is_empty() && self.db.rows("SELECT id FROM brands WHERE name=?", &[brand.into()])?.is_empty() {
            self.db.exec("INSERT INTO brands(id,name) VALUES(?,?)", &[id().into(), brand.into()])?;
        }
        let key = if strv(v, "id").is_empty() {
            id()
        } else {
            strv(v, "id").to_string()
        };
        let existing = self.db.rows("SELECT * FROM products WHERE id=?", &[key.clone().into()])?;
        let mut f = json!({
            "name": name,
            "sku": sku,
            "barcode": if barcode.is_empty() { Value::Null } else { barcode.into() },
            "category_id": nullable(v, "category_id"),
            "description": strv(v, "description"),
            "cost": cost,
            "price": price,
            "tax_bp": tax,
            "min_stock": min,
            "unit": required(v, "unit")?,
            "brand": brand,
            "supplier_id": nullable(v, "supplier_id"),
            "image": strv(v, "image"),
            "color": strv(v, "color"),
            "active": if v["active"] == json!(false) || v["active"] == json!(0) { 0 } else { 1 },
            "service": if v["service"] == json!(true) || v["service"] == json!(1) { 1 } else { 0 },
            "default_quantity": default_qty,
            "age_restriction": age_restriction,
            "comments": strv(v, "comments"),
        })
        .as_object()
        .unwrap()
        .clone();

        if existing.is_empty() {
            f.insert("id".into(), key.clone().into());
            f.insert("stock".into(), 0.into());
            f.insert("created_at".into(), now().into());
            self.insert("products", &f)?;
            let opening = v["stock"].as_i64().unwrap_or(0);
            if opening < 0 || opening > 1_000_000_000 {
                return Err("Opening stock is out of range".into());
            }
            if opening != 0 && int(&Value::Object(f.clone()), "service") == 0 {
                self.move_stock(&key, opening, uid, "opening", "", "Opening stock")?;
            }
        } else {
            if int(&existing[0], "stock") != 0 && existing[0]["service"] != f["service"] {
                return Err("Reconcile stock to zero before changing service status".into());
            }
            self.update("products", &key, &f)?;
        }
        self.audit(uid, "save_product", &key, &name)?;
        Ok(json!({ "id": key }))
    }

    pub fn delete_product(&mut self, v: &Value, uid: &str) -> Result<Value> {
        let key = required(v, "id")?;
        let product = self.db.one("SELECT name FROM products WHERE id=?", &[key.clone().into()])?;
        for table in ["sale_items", "purchase_items", "stock_movements", "held_sale_items"] {
            let count = int(
                &self.db.one(
                    &format!("SELECT COUNT(*) AS count FROM {table} WHERE product_id=?"),
                    &[key.clone().into()],
                )?,
                "count",
            );
            if count > 0 {
                return Err(
                    "This product has transaction or stock history and cannot be deleted. Archive it instead."
                        .into(),
                );
            }
        }
        self.db.exec("DELETE FROM products WHERE id=?", &[key.clone().into()])?;
        self.audit(uid, "delete_product", &key, strv(&product, "name"))?;
        Ok(json!({ "ok": true }))
    }

    pub fn bulk_stock(&mut self, v: &Value, uid: &str) -> Result<Value> {
        let rows = v["items"].as_array().ok_or("Expected stock update items")?;
        if rows.is_empty() || rows.len() > 1000 {
            return Err("Provide between 1 and 1,000 products for bulk stock update".into());
        }
        let reason = required(v, "reason")?;
        let mode = if strv(v, "mode") == "set" { "set" } else { "delta" };
        let mut updated = 0i64;
        for row in rows {
            let pid = required(row, "product_id")?;
            let qty = number(row, "quantity", -1_000_000_000, 1_000_000_000)?;
            let delta = if mode == "set" {
                let p = self.db.one("SELECT stock FROM products WHERE id=?", &[pid.clone().into()])?;
                qty - int(&p, "stock")
            } else {
                qty
            };
            if delta != 0 {
                self.move_stock(&pid, delta, uid, "adjustment", "BULK", &reason)?;
                updated += 1;
            }
        }
        self.audit(uid, "bulk_stock", "", &format!("{updated} products ({reason})"))?;
        Ok(json!({ "updated": updated }))
    }

    pub fn save_category(&mut self, v: &Value, uid: &str) -> Result<Value> {
        let name = required(v, "name")?;
        let key = if strv(v, "id").is_empty() {
            id()
        } else {
            strv(v, "id").into()
        };
        let color = if strv(v, "color").is_empty() {
            "#219dd3"
        } else {
            strv(v, "color")
        };
        if strv(v, "id").is_empty() {
            self.db.exec(
                "INSERT INTO categories(id,name,color) VALUES(?,?,?)",
                &[key.clone().into(), name.clone().into(), color.into()],
            )?;
        } else {
            self.db.exec(
                "UPDATE categories SET name=?,color=? WHERE id=?",
                &[name.clone().into(), color.into(), key.clone().into()],
            )?;
        }
        self.audit(uid, "save_category", &key, &name)?;
        Ok(json!({ "id": key }))
    }

    pub fn save_contact(&mut self, table: &str, v: &Value, uid: &str) -> Result<Value> {
        let name = required(v, "name")?;
        let key = if strv(v, "id").is_empty() {
            id()
        } else {
            strv(v, "id").into()
        };
        let mut fields = json!({
            "name": name,
            "phone": strv(v, "phone"),
            "email": strv(v, "email"),
            "address": strv(v, "address"),
            "tax_number": strv(v, "tax_number")
        })
        .as_object()
        .unwrap()
        .clone();
        if table == "customers" {
            fields.insert(
                "credit_limit".into(),
                number(v, "credit_limit", 0, 100_000_000_000)?.into(),
            );
        }
        if strv(v, "id").is_empty() {
            fields.insert("id".into(), key.clone().into());
            fields.insert("balance".into(), 0.into());
            self.insert(table, &fields)?;
        } else {
            self.update(table, &key, &fields)?;
        }
        self.audit(uid, &format!("save_{table}"), &key, &name)?;
        Ok(json!({ "id": key }))
    }

    pub fn save_expense(&mut self, v: &Value, uid: &str) -> Result<Value> {
        let key = id();
        let date = required(v, "date")?;
        chrono::NaiveDate::parse_from_str(&date, "%Y-%m-%d")
            .map_err(|_| "Invalid expense date")?;
        let f = json!({
            "id": key,
            "name": required(v, "name")?,
            "category": required(v, "category")?,
            "amount": number(v, "amount", 1, 100_000_000_000)?,
            "date": date,
            "description": strv(v, "description"),
            "method": required(v, "method")?,
            "user_id": uid
        });
        self.insert("expenses", f.as_object().unwrap())?;
        self.audit(uid, "expense", &key, "")?;
        Ok(json!({ "id": key }))
    }

    pub fn save_user(&mut self, v: &Value, uid: &str) -> Result<Value> {
        let name = required(v, "name")?;
        let username = required(v, "username")?.to_lowercase();
        let role = required(v, "role")?;
        if !["admin", "manager", "cashier", "technician"].contains(&role.as_str()) {
            return Err("Invalid role".into());
        }
        let active = if v["active"] == json!(false) || v["active"] == json!(0) {
            0
        } else {
            1
        };
        let key = if strv(v, "id").is_empty() {
            id()
        } else {
            strv(v, "id").into()
        };
        if key == uid && (role != "admin" || active == 0) {
            let current = self.db.one("SELECT role FROM users WHERE id=?", &[key.clone().into()])?;
            if strv(&current, "role") == "admin" && (role != "admin" || active == 0) {
                return Err("You cannot remove your own administrator access".into());
            }
            if active == 0 {
                return Err("You cannot disable your own active account".into());
            }
        }
        let mut f = json!({
            "name": name,
            "username": username,
            "role": role,
            "active": active
        })
        .as_object()
        .unwrap()
        .clone();
        if !strv(v, "password").is_empty() {
            f.insert(
                "password_hash".into(),
                security::hash(strv(v, "password"))?.into(),
            );
        }
        if let Some(perms) = v["permissions"].as_array() {
            f.insert("custom_permissions".into(), 1.into());
            let _ = perms;
        } else if v["reset_permissions"] == json!(true) {
            f.insert("custom_permissions".into(), 0.into());
        }

        if strv(v, "id").is_empty() {
            if !f.contains_key("password_hash") {
                return Err("Password is required".into());
            }
            f.insert("id".into(), key.clone().into());
            f.insert("created_at".into(), now().into());
            self.insert("users", &f)?;
        } else {
            self.update("users", &key, &f)?;
        }

        if let Some(perms) = v["permissions"].as_array() {
            self.db.exec("DELETE FROM user_permissions WHERE user_id=?", &[key.clone().into()])?;
            for p in perms {
                if let Some(pid) = p.as_str() {
                    if security::PERMISSIONS.iter().any(|(k, _)| *k == pid) {
                        self.db.exec(
                            "INSERT INTO user_permissions(user_id,permission_id) VALUES(?,?)",
                            &[key.clone().into(), pid.into()],
                        )?;
                    }
                }
            }
        } else if v["reset_permissions"] == json!(true) {
            self.db.exec("DELETE FROM user_permissions WHERE user_id=?", &[key.clone().into()])?;
        }

        self.audit(uid, "save_user", &key, &name)?;
        Ok(json!({ "id": key }))
    }

    pub fn save_barcode_template(&mut self, v: &Value, uid: &str) -> Result<Value> {
        let name = required(v, "name")?;
        let key = if strv(v, "id").is_empty() {
            id()
        } else {
            strv(v, "id").into()
        };
        let value = v["config"].to_string();
        if strv(v, "id").is_empty() {
            self.db.exec(
                "INSERT INTO barcode_templates(id,name,value) VALUES(?,?,?)",
                &[key.clone().into(), name.clone().into(), value.into()],
            )?;
        } else {
            self.db.exec(
                "UPDATE barcode_templates SET name=?,value=? WHERE id=?",
                &[name.clone().into(), value.into(), key.clone().into()],
            )?;
        }
        self.audit(uid, "save_barcode_template", &key, &name)?;
        Ok(json!({ "id": key }))
    }

    pub fn delete_barcode_template(&mut self, v: &Value, uid: &str) -> Result<Value> {
        let key = required(v, "id")?;
        self.db.exec("DELETE FROM barcode_templates WHERE id=?", &[key.clone().into()])?;
        self.audit(uid, "delete_barcode_template", &key, "")?;
        Ok(json!({ "ok": true }))
    }

    pub fn save_settings(&mut self, v: &Value, uid: &str) -> Result<Value> {
        let fields = v.as_object().ok_or("Invalid settings")?;
        for (k, value) in fields {
            if self
                .db
                .rows("SELECT id FROM settings WHERE id=?", &[k.to_string().into()])?
                .is_empty()
            {
                return Err(format!("Unknown setting: {k}"));
            }
            match k.as_str() {
                "business_name" | "currency" | "invoice_prefix" => {
                    if value.as_str().unwrap_or("").trim().is_empty() {
                        return Err(format!("{k} is required"));
                    }
                }
                "allow_negative"
                | "auto_backup"
                | "cash_drawer"
                | "startup_fullscreen"
                | "auto_start" => {
                    if !value.is_boolean() {
                        return Err("Expected a boolean setting".into());
                    }
                    #[cfg(windows)]
                    if k == "auto_start" {
                        if let Ok(exe) = std::env::current_exe() {
                            let val = exe.to_string_lossy().to_string();
                            let _ = if value == &json!(true) {
                                std::process::Command::new("reg.exe")
                                    .args([
                                        "add",
                                        r"HKCU\Software\Microsoft\Windows\CurrentVersion\Run",
                                        "/v",
                                        "OfflinePOSPro",
                                        "/t",
                                        "REG_SZ",
                                        "/d",
                                        &format!("\"{val}\""),
                                        "/f",
                                    ])
                                    .output()
                            } else {
                                std::process::Command::new("reg.exe")
                                    .args([
                                        "delete",
                                        r"HKCU\Software\Microsoft\Windows\CurrentVersion\Run",
                                        "/v",
                                        "OfflinePOSPro",
                                        "/f",
                                    ])
                                    .output()
                            };
                        }
                    }
                }
                "business_logo" => {
                    if value.as_str().unwrap_or("").len() > 2_000_000 {
                        return Err("Logo image is too large (maximum 1 MB)".into());
                    }
                }
                "receipt_width" => {
                    if ![json!(58), json!(80)].contains(value) {
                        return Err("Receipt width must be 58 or 80 mm".into());
                    }
                }
                "tax_mode" => {
                    if !["inclusive", "exclusive"].contains(&value.as_str().unwrap_or("")) {
                        return Err("Tax mode must be inclusive or exclusive".into());
                    }
                }
                "default_discount_bp" => {
                    let bp = value.as_i64().ok_or("Default discount must be an integer")?;
                    if !(0..=10000).contains(&bp) {
                        return Err("Default discount must be between 0% and 100%".into());
                    }
                }
                _ => {}
            }
            self.db.exec(
                "UPDATE settings SET value=? WHERE id=?",
                &[value.to_string().into(), k.to_string().into()],
            )?;
        }
        self.audit(
            uid,
            "settings",
            "",
            &fields.keys().cloned().collect::<Vec<_>>().join(","),
        )?;
        Ok(json!({ "ok": true }))
    }

    pub fn move_stock(
        &mut self,
        pid: &str,
        qty: i64,
        uid: &str,
        kind: &str,
        reference: &str,
        reason: &str,
    ) -> Result<()> {
        let p = self.db.one("SELECT stock,service FROM products WHERE id=?", &[pid.into()])?;
        if int(&p, "service") == 1 {
            return Ok(());
        }
        let balance = int(&p, "stock")
            .checked_add(qty)
            .ok_or("Stock quantity overflow")?;
        if balance < 0 && self.setting("allow_negative") != json!(true) {
            return Err(
                "Insufficient stock. Receive stock or enable negative inventory in Settings.".into(),
            );
        }
        self.db.exec(
            "UPDATE products SET stock=? WHERE id=?",
            &[balance.into(), pid.into()],
        )?;
        self.db.exec(
            "INSERT INTO stock_movements(id,product_id,user_id,created_at,kind,reference,quantity,balance,reason) VALUES(?,?,?,?,?,?,?,?,?)",
            &[
                id().into(),
                pid.into(),
                uid.into(),
                now().into(),
                kind.into(),
                reference.into(),
                qty.into(),
                balance.into(),
                reason.into(),
            ],
        )?;
        Ok(())
    }

    pub fn adjust(&mut self, v: &Value, uid: &str) -> Result<Value> {
        let p = required(v, "product_id")?;
        let q = number(v, "quantity", -1_000_000_000, 1_000_000_000)?;
        if q == 0 {
            return Err("Adjustment cannot be zero".into());
        }
        let reason = required(v, "reason")?;
        self.move_stock(&p, q, uid, "adjustment", "", &reason)?;
        self.audit(uid, "stock_adjustment", &p, &reason)?;
        Ok(json!({ "ok": true }))
    }

    pub fn hold(&mut self, v: &Value, uid: &str) -> Result<Value> {
        let items = v["items"].as_array().ok_or("Cart is empty")?;
        if items.is_empty() {
            return Err("Cart is empty".into());
        }
        let key = if strv(v, "held_id").is_empty() {
            id()
        } else {
            strv(v, "held_id").into()
        };
        if !strv(v, "held_id").is_empty() {
            self.db.exec(
                "DELETE FROM held_sale_items WHERE held_sale_id=?",
                &[key.clone().into()],
            )?;
            self.db.exec("DELETE FROM held_sales WHERE id=?", &[key.clone().into()])?;
        }
        let name = required(v, "name")?;
        self.db.exec(
            "INSERT INTO held_sales(id,name,user_id,created_at,payload) VALUES(?,?,?,?,?)",
            &[
                key.clone().into(),
                name.into(),
                uid.into(),
                now().into(),
                v.to_string().into(),
            ],
        )?;
        for item in items {
            self.db.exec(
                "INSERT INTO held_sale_items(id,held_sale_id,product_id,quantity) VALUES(?,?,?,?)",
                &[
                    id().into(),
                    key.clone().into(),
                    item["product_id"].clone(),
                    number(item, "quantity", 1, 1_000_000_000)?.into(),
                ],
            )?;
        }
        Ok(json!({ "id": key }))
    }

    pub fn demo(&mut self, uid: &str) -> Result<Value> {
        if int(
            &self.db.one("SELECT COUNT(*) AS count FROM products", &[])?,
            "count",
        ) > 0
        {
            return Err("Demo catalogue can only be loaded into an empty product database".into());
        }
        let categories = [
            ("Everyday essentials", "#20a6d2"),
            ("Food & beverages", "#8cae52"),
            ("Personal care", "#b98bbd"),
            ("Home & living", "#d6a55e"),
        ];
        let mut ids = vec![];
        for (name, color) in categories {
            ids.push(self.save_category(&json!({ "name": name, "color": color }), uid)?["id"].clone());
        }
        for (i, (name, price, cost, stock, cat, tax)) in [
            ("Classic cotton T-shirt", 49900, 27000, 48, 0, 500),
            ("Organic whole milk · 1 L", 6800, 5000, 36, 1, 0),
            ("Arabica coffee · 250 g", 34900, 21000, 24, 1, 500),
            ("Handmade oat soap", 12900, 6500, 40, 2, 1800),
            ("Pure cotton towel", 29900, 15000, 18, 3, 500),
            ("Mineral water · 1 L", 2000, 1200, 96, 1, 1800),
            ("Everyday tote bag", 19900, 9000, 32, 0, 500),
            ("Dark chocolate · 90 g", 15900, 9500, 6, 1, 1800),
            ("Ceramic coffee mug", 24900, 13000, 22, 3, 1200),
            ("Aloe hand wash · 250 ml", 14900, 8500, 8, 2, 1800),
            ("Basmati rice · 1 kg", 15900, 11000, 45, 1, 500),
            ("Linen notebook · A5", 18900, 9500, 28, 0, 1200),
        ]
        .into_iter()
        .enumerate()
        {
            self.save_product(
                &json!({
                    "name": name,
                    "sku": format!("POS-{:04}", i + 1),
                    "barcode": format!("200000{:06}", i + 1),
                    "category_id": ids[cat],
                    "price": price,
                    "cost": cost,
                    "stock": stock * 1000,
                    "min_stock": 10000,
                    "tax_bp": tax,
                    "unit": "pcs",
                    "color": categories[cat].1,
                    "active": true,
                    "service": false
                }),
                uid,
            )?;
        }
        self.save_contact(
            "customers",
            &json!({ "name": "Aarav Mehta", "phone": "9876543210", "credit_limit": 500000 }),
            uid,
        )?;
        self.save_contact(
            "suppliers",
            &json!({ "name": "Metro Wholesale", "phone": "0484 220 0044" }),
            uid,
        )?;
        self.audit(
            uid,
            "demo_catalogue",
            "",
            "Explicit demo initialization; no sample sales",
        )?;
        Ok(json!({ "ok": true }))
    }
}

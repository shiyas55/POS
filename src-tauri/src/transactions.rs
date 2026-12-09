use crate::*;

fn items(v: &Value) -> Result<&Vec<Value>> {
    let a = v["items"].as_array().ok_or("No line items")?;
    if a.is_empty() || a.len() > 500 {
        return Err("A document must contain 1–500 lines".into());
    }
    Ok(a)
}

fn payment_method(v: &Value) -> Result<String> {
    let m = required(v, "method")?;
    if ![
        "Cash",
        "Card",
        "UPI",
        "GPay",
        "Bank transfer",
        "Gift Card",
        "Other",
        "Credit",
    ]
    .contains(&m.as_str())
    {
        return Err("Invalid payment method".into());
    }
    Ok(m)
}

impl App {
    pub fn checkout(&mut self, v: &Value, user: &Value) -> Result<Value> {
        let request = required(v, "request_id")?;
        if let Some(old) = self
            .db
            .rows("SELECT id FROM sales WHERE request_id=?", &[request.clone().into()])?
            .first()
        {
            return self.sale_detail(strv(old, "id"));
        }

        let uid = strv(user, "id");
        let role = strv(user, "role");
        let override_tok = strv(v, "override_token");
        let discount_bp = number(v, "discount_bp", 0, 10000)?;
        if discount_bp > 0 && !self.can_perform(uid, role, "apply_discounts", override_tok) {
            return Err("A manager must authorize discounts".into());
        }
        let rounding = if v["rounding"].is_i64() {
            number(v, "rounding", -100, 100)?
        } else {
            0
        };
        let tax_exclusive = self.setting("tax_mode").as_str() == Some("exclusive");

        let mut lines = vec![];
        let mut subtotal = 0i64;
        let mut total = 0i64;
        let mut tax = 0i64;
        let mut discount = 0i64;

        for item in items(v)? {
            let pid = required(item, "product_id")?;
            let p = self.db.one("SELECT * FROM products WHERE id=?", &[pid.clone().into()])?;
            if int(&p, "active") == 0 {
                return Err(format!("{} is archived", strv(&p, "name")));
            }
            let quantity = number(item, "quantity", 1, 1_000_000_000)?;
            let price = number(item, "price", 0, 100_000_000_000)?;
            let item_discount = number(item, "discount_bp", 0, 10000)?;
            if price != int(&p, "price") && !self.can_perform(uid, role, "change_prices", override_tok) {
                return Err("A manager must authorize price changes".into());
            }
            if item_discount > 0 && !self.can_perform(uid, role, "apply_discounts", override_tok) {
                return Err("A manager must authorize item discounts".into());
            }

            let gross = money::amount(price, quantity)?;
            let d1 = money::percent(gross, item_discount)?;
            let d2 = money::percent(gross - d1, discount_bp)?;
            let after_disc = gross - d1 - d2;
            let (net, line_tax, line_total) = if tax_exclusive {
                let (lt, total_with_tax) = money::tax_exclusive(after_disc, int(&p, "tax_bp"))?;
                (after_disc, lt, total_with_tax)
            } else {
                let (net_val, lt) = money::tax_inclusive(after_disc, int(&p, "tax_bp"))?;
                (net_val, lt, after_disc)
            };

            subtotal = subtotal.checked_add(gross).ok_or("Sale is too large")?;
            total = total.checked_add(line_total).ok_or("Sale is too large")?;
            tax += line_tax;
            discount += d1 + d2;
            lines.push(json!({
                "id": id(),
                "product_id": pid,
                "name": p["name"],
                "sku": p["sku"],
                "quantity": quantity,
                "price": price,
                "cost": p["cost"],
                "tax_bp": p["tax_bp"],
                "discount_bp": item_discount,
                "net": net,
                "tax": line_tax,
                "total": line_total,
                "refunded_qty": 0,
                "refunded_amount": 0
            }));
        }

        total = (total + rounding).max(0);

        let payments = v["payments"].as_array().ok_or("Payment is required")?;
        if payments.is_empty() || payments.len() > 10 {
            return Err("Add 1–10 payment lines".into());
        }
        let mut tender = 0i64;
        let mut cash = 0i64;
        let mut credit = 0i64;
        for p in payments {
            let method = payment_method(p)?;
            let amount = number(p, "amount", 0, 100_000_000_000)?;
            tender += amount;
            if method == "Cash" {
                cash += amount;
            }
            if method == "Credit" {
                credit += amount;
            }
        }
        if tender < total {
            return Err("Payment does not cover the sale total".into());
        }
        let change = tender - total;
        if change > cash {
            return Err(
                "Only cash can be overpaid. Adjust the card or digital payment amount.".into(),
            );
        }
        let customer = nullable(v, "customer_id");
        if credit > 0 {
            if customer.is_null() {
                return Err("Select a customer for a credit sale".into());
            }
            let c = self.db.one("SELECT * FROM customers WHERE id=?", &[customer.clone()])?;
            if int(&c, "balance") + credit > int(&c, "credit_limit") {
                return Err("Customer credit limit exceeded".into());
            }
            self.db.exec(
                "UPDATE customers SET balance=balance+? WHERE id=?",
                &[credit.into(), customer.clone()],
            )?;
        }

        let count = int(&self.db.one("SELECT COUNT(*) AS count FROM sales", &[])?, "count") + 1;
        let prefix = self
            .setting("invoice_prefix")
            .as_str()
            .unwrap_or("INV")
            .to_string();
        let invoice = format!("{}-{}-{:06}", prefix, Utc::now().format("%y"), count);
        let key = id();
        self.insert(
            "sales",
            json!({
                "id": key,
                "invoice": invoice,
                "request_id": request,
                "customer_id": customer,
                "user_id": uid,
                "created_at": now(),
                "subtotal": subtotal,
                "discount": discount,
                "tax": tax,
                "total": total,
                "paid": total - credit,
                "change_due": change,
                "status": if credit > 0 { "unpaid" } else { "paid" },
                "note": strv(v, "note"),
                "refunded": 0,
                "rounding": rounding,
                "void_reason": ""
            })
            .as_object()
            .unwrap(),
        )?;

        for mut l in lines {
            l.as_object_mut().unwrap().insert("sale_id".into(), key.clone().into());
            self.insert("sale_items", l.as_object().unwrap())?;
            self.move_stock(
                strv(&l, "product_id"),
                -int(&l, "quantity"),
                uid,
                "sale",
                &invoice,
                "",
            )?;
        }

        let mut remaining_change = change;
        for p in payments {
            let method = payment_method(p)?;
            let mut a = int(p, "amount");
            if method == "Cash" {
                let take = a.min(remaining_change);
                a -= take;
                remaining_change -= take;
            }
            self.db.exec(
                "INSERT INTO sale_payments(id,sale_id,method,amount) VALUES(?,?,?,?)",
                &[id().into(), key.clone().into(), method.into(), a.into()],
            )?;
        }

        if !strv(v, "held_id").is_empty() {
            if self
                .db
                .rows("SELECT id FROM held_sales WHERE id=?", &[v["held_id"].clone()])?
                .is_empty()
            {
                return Err("This held sale was already completed or removed".into());
            }
            self.db.exec(
                "DELETE FROM held_sale_items WHERE held_sale_id=?",
                &[v["held_id"].clone()],
            )?;
            self.db.exec("DELETE FROM held_sales WHERE id=?", &[v["held_id"].clone()])?;
        }

        if !override_tok.is_empty() {
            self.consume_override(override_tok);
        }
        self.audit(uid, "sale", &key, &invoice)?;
        self.sale_detail(&key)
    }

    pub fn void_sale(&mut self, v: &Value, uid: &str) -> Result<Value> {
        let sid = required(v, "sale_id")?;
        let reason = required(v, "reason")?;
        let sale = self.db.one("SELECT * FROM sales WHERE id=?", &[sid.clone().into()])?;
        if strv(&sale, "status") == "voided" {
            return Err("This sale has already been voided".into());
        }
        if int(&sale, "refunded") > 0 {
            return Err("Cannot void a sale with recorded refunds. Use Return items instead.".into());
        }
        let sale_items = self.db.rows("SELECT * FROM sale_items WHERE sale_id=?", &[sid.clone().into()])?;
        for item in &sale_items {
            self.move_stock(
                strv(item, "product_id"),
                int(item, "quantity"),
                uid,
                "void",
                strv(&sale, "invoice"),
                &reason,
            )?;
        }
        if !sale["customer_id"].is_null() {
            let owing = (int(&sale, "total") - int(&sale, "paid")).max(0);
            if owing > 0 {
                let cust = self.db.one("SELECT balance FROM customers WHERE id=?", &[sale["customer_id"].clone()])?;
                let dec = owing.min(int(&cust, "balance"));
                if dec > 0 {
                    self.db.exec(
                        "UPDATE customers SET balance=balance-? WHERE id=?",
                        &[dec.into(), sale["customer_id"].clone()],
                    )?;
                }
            }
        }
        self.db.exec(
            "UPDATE sales SET status='voided', void_reason=? WHERE id=?",
            &[reason.clone().into(), sid.clone().into()],
        )?;
        let override_tok = strv(v, "override_token");
        if !override_tok.is_empty() {
            self.consume_override(override_tok);
        }
        self.audit(uid, "void_sale", &sid, &reason)?;
        self.sale_detail(&sid)
    }

    pub fn purchase(&mut self, v: &Value, uid: &str) -> Result<Value> {
        let request = required(v, "request_id")?;
        if let Some(old) = self
            .db
            .rows("SELECT * FROM purchases WHERE request_id=?", &[request.clone().into()])?
            .first()
        {
            return Ok(old.clone());
        }
        let supplier = required(v, "supplier_id")?;
        self.db.one("SELECT id FROM suppliers WHERE id=?", &[supplier.clone().into()])?;
        let mut lines = vec![];
        let mut total = 0;
        for item in items(v)? {
            let pid = required(item, "product_id")?;
            let q = number(item, "quantity", 1, 1_000_000_000)?;
            let cost = number(item, "cost", 0, 100_000_000_000)?;
            let tax = number(item, "tax_bp", 0, 10000)?;
            let a = money::amount(cost, q)?;
            let lt = a + money::percent(a, tax)?;
            total += lt;
            lines.push(json!({
                "id": id(),
                "product_id": pid,
                "quantity": q,
                "cost": cost,
                "tax_bp": tax,
                "total": lt
            }));
        }
        let method = if strv(v, "payment_method").is_empty() {
            "Cash".to_string()
        } else {
            let m = strv(v, "payment_method").to_string();
            if !["Cash", "GPay", "UPI", "Card", "Bank transfer", "Credit", "Other"]
                .contains(&m.as_str())
            {
                return Err("Invalid purchase payment method".into());
            }
            m
        };
        let paid = if method == "Credit" {
            0
        } else {
            number(v, "paid", 0, total)?
        };
        let key = id();
        let count = int(&self.db.one("SELECT COUNT(*) AS count FROM purchases", &[])?, "count") + 1;
        let number = format!("PUR-{}-{:06}", Utc::now().format("%y"), count);
        self.insert(
            "purchases",
            json!({
                "id": key,
                "number": number,
                "request_id": request,
                "supplier_id": supplier,
                "user_id": uid,
                "created_at": now(),
                "total": total,
                "paid": paid,
                "status": if paid == total { "paid" } else { "unpaid" },
                "payment_method": method,
                "note": strv(v, "note")
            })
            .as_object()
            .unwrap(),
        )?;
        if paid > 0 {
            self.insert(
                "account_payments",
                json!({
                    "id": id(),
                    "kind": "suppliers",
                    "contact_id": supplier,
                    "document_id": key,
                    "amount": paid,
                    "method": method,
                    "created_at": now(),
                    "user_id": uid
                })
                .as_object()
                .unwrap(),
            )?;
        }
        for mut line in lines {
            line.as_object_mut().unwrap().insert("purchase_id".into(), key.clone().into());
            self.insert("purchase_items", line.as_object().unwrap())?;
            self.move_stock(
                strv(&line, "product_id"),
                int(&line, "quantity"),
                uid,
                "purchase",
                &number,
                "",
            )?;
            self.db.exec(
                "UPDATE products SET cost=? WHERE id=?",
                &[line["cost"].clone(), line["product_id"].clone()],
            )?;
        }
        self.db.exec(
            "UPDATE suppliers SET balance=balance+? WHERE id=?",
            &[(total - paid).into(), supplier.into()],
        )?;
        self.audit(uid, "purchase", &key, &number)?;
        Ok(json!({ "id": key, "number": number }))
    }

    pub fn refund(&mut self, v: &Value, uid: &str) -> Result<Value> {
        let request = required(v, "request_id")?;
        if let Some(old) = self
            .db
            .rows("SELECT * FROM refunds WHERE request_id=?", &[request.clone().into()])?
            .first()
        {
            return Ok(old.clone());
        }
        let sid = required(v, "sale_id")?;
        let sale = self.db.one("SELECT * FROM sales WHERE id=?", &[sid.clone().into()])?;
        if strv(&sale, "status") == "voided" {
            return Err("Voided sales cannot be refunded".into());
        }
        let reason = required(v, "reason")?;
        let method = payment_method(v)?;
        let key = id();
        let mut lines = vec![];
        let mut total = 0;
        let mut seen = std::collections::HashSet::new();
        for item in items(v)? {
            let line_id = required(item, "sale_item_id")?;
            if !seen.insert(line_id.clone()) {
                return Err("Duplicate refund line".into());
            }
            let old = self.db.one(
                "SELECT * FROM sale_items WHERE id=? AND sale_id=?",
                &[line_id.clone().into(), sid.clone().into()],
            )?;
            let qty = number(
                item,
                "quantity",
                1,
                int(&old, "quantity") - int(&old, "refunded_qty"),
            )?;
            // Cumulative allocation makes the final partial return exactly match the original amount.
            let cumulative = money::rounded(
                int(&old, "total") as i128 * (int(&old, "refunded_qty") + qty) as i128,
                int(&old, "quantity") as i128,
            )?;
            let amount = cumulative - int(&old, "refunded_amount");
            total += amount;
            lines.push((old, qty, amount));
        }

        if method == "Credit" {
            if sale["customer_id"].is_null() {
                return Err("No customer credit account on this sale".into());
            }
            let c = self.db.one(
                "SELECT balance FROM customers WHERE id=?",
                &[sale["customer_id"].clone()],
            )?;
            let owing = (int(&sale, "total") - int(&sale, "refunded") - int(&sale, "paid")).max(0);
            if total > int(&c, "balance") || total > owing {
                return Err(
                    "Refund exceeds this invoice's outstanding credit. Use a cash or original-method refund for the paid portion."
                        .into(),
                );
            }
            self.db.exec(
                "UPDATE customers SET balance=balance-? WHERE id=?",
                &[total.into(), sale["customer_id"].clone()],
            )?;
        } else {
            let paid_available = int(&sale, "paid");
            if total > paid_available {
                return Err(
                    "Refund the outstanding credit first, or split the return into credit and paid portions."
                        .into(),
                );
            }
        }

        self.insert(
            "refunds",
            json!({
                "id": key,
                "sale_id": sid,
                "request_id": request,
                "user_id": uid,
                "created_at": now(),
                "amount": total,
                "method": method,
                "reason": reason
            })
            .as_object()
            .unwrap(),
        )?;
        for (old, qty, amount) in lines {
            let prev = int(&old, "refunded_qty");
            let full = int(&old, "quantity");
            let net = money::rounded(
                int(&old, "net") as i128 * (prev + qty) as i128,
                full as i128,
            )? - money::rounded(int(&old, "net") as i128 * prev as i128, full as i128)?;
            let cost = money::rounded(int(&old, "cost") as i128 * (prev + qty) as i128, 1000)?
                - money::rounded(int(&old, "cost") as i128 * prev as i128, 1000)?;
            self.insert(
                "refund_items",
                json!({
                    "id": id(),
                    "refund_id": key,
                    "sale_item_id": old["id"],
                    "quantity": qty,
                    "amount": amount,
                    "net": net,
                    "tax": amount - net,
                    "cost": cost
                })
                .as_object()
                .unwrap(),
            )?;
            self.db.exec(
                "UPDATE sale_items SET refunded_qty=refunded_qty+?,refunded_amount=refunded_amount+? WHERE id=?",
                &[qty.into(), amount.into(), old["id"].clone()],
            )?;
            self.move_stock(
                strv(&old, "product_id"),
                qty,
                uid,
                "refund",
                strv(&sale, "invoice"),
                &reason,
            )?;
        }
        let refunded = int(&sale, "refunded") + total;
        self.db.exec(
            "UPDATE sales SET refunded=?,paid=?,status=? WHERE id=?",
            &[
                refunded.into(),
                (int(&sale, "paid") - if method == "Credit" { 0 } else { total }).into(),
                if refunded == int(&sale, "total") {
                    "refunded".into()
                } else {
                    "partially refunded".into()
                },
                sid.into(),
            ],
        )?;
        let override_tok = strv(v, "override_token");
        if !override_tok.is_empty() {
            self.consume_override(override_tok);
        }
        self.audit(uid, "refund", &key, &reason)?;
        Ok(json!({ "id": key, "amount": total }))
    }

    pub fn account_payment(&mut self, table: &str, v: &Value, uid: &str) -> Result<Value> {
        let contact = required(v, "contact_id")?;
        let document = required(v, "document_id")?;
        let c = self.db.one(&format!("SELECT * FROM {table} WHERE id=?"), &[contact.clone().into()])?;
        let amount = number(v, "amount", 1, int(&c, "balance"))?;
        let method = payment_method(v)?;
        if method == "Credit" {
            return Err("Use a settled payment method".into());
        }
        let (docs, field) = if table == "customers" {
            ("sales", "customer_id")
        } else {
            ("purchases", "supplier_id")
        };
        let doc = self.db.one(
            &format!("SELECT * FROM {docs} WHERE id=? AND {field}=?"),
            &[document.clone().into(), contact.clone().into()],
        )?;
        let total = int(&doc, "total") - int(&doc, "refunded");
        let new_paid = int(&doc, "paid") + amount;
        if new_paid > total {
            return Err("Payment exceeds this document's outstanding balance".into());
        }
        self.db.exec(
            &format!("UPDATE {docs} SET paid=?,status=? WHERE id=?"),
            &[
                new_paid.into(),
                if new_paid == total {
                    "paid".into()
                } else {
                    "unpaid".into()
                },
                document.clone().into(),
            ],
        )?;
        self.db.exec(
            &format!("UPDATE {table} SET balance=balance-? WHERE id=?"),
            &[amount.into(), contact.clone().into()],
        )?;
        self.insert(
            "account_payments",
            json!({
                "id": id(),
                "kind": table,
                "contact_id": contact,
                "document_id": document,
                "amount": amount,
                "method": method,
                "created_at": now(),
                "user_id": uid
            })
            .as_object()
            .unwrap(),
        )?;
        self.audit(uid, "account_payment", strv(v, "document_id"), "")?;
        Ok(json!({ "ok": true }))
    }
}

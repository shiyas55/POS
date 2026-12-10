use pos_core::{App,int,strv,money};
use serde_json::{Value,json};
use tempfile::TempDir;
struct Store{app:App,token:String,_dir:TempDir}
impl Store{fn new()->Self{let dir=TempDir::new().unwrap();let mut app=App::open(dir.path()).unwrap();app.call("setup",json!({"name":"Admin","username":"admin","password":"Secure-test-123","business_name":"Test Store","shop_id":"SHOP-CORE-1"}),"").unwrap();assert_eq!(app.call("status",json!({}),"").unwrap()["shop_id"],"SHOP-CORE-1");let auth=app.call("login",json!({"username":"admin","password":"Secure-test-123"}),"").unwrap();let token=strv(&auth,"token").into();Self{app,token,_dir:dir}}fn call(&mut self,c:&str,a:Value)->Value{self.app.call(c,a,&self.token).unwrap()}fn product(&mut self,price:i64,stock:i64)->Value{let result=self.call("save_product",json!({"name":"Test product","sku":pos_core::id(),"barcode":pos_core::id(),"price":price,"cost":price/2,"tax_bp":1800,"stock":stock,"min_stock":1000,"unit":"pcs","color":"#219dd3"}));let mut p=self.app.db.one("SELECT * FROM products WHERE id=?",&[result["id"].clone()]).unwrap();p["product_id"]=p["id"].clone();p["quantity"]=1000.into();p["discount_bp"]=0.into();p}fn sale(&mut self,p:Value,payments:Value,request:&str)->Value{self.call("checkout",json!({"items":[p],"discount_bp":0,"payments":payments,"request_id":request}))}}
#[test]fn fresh_setup_auth_and_permissions(){let mut s=Store::new();assert_eq!(s.app.call("status",json!({}),"").unwrap()["needs_setup"],false);assert!(s.app.call("setup",json!({"name":"X","username":"x","password":"12345678"}),"").is_err());let u=s.call("save_user",json!({"name":"Cashier","username":"cashier","password":"cashier-123","role":"cashier","active":true}));let auth=s.app.call("login",json!({"username":"cashier","password":"cashier-123"}),"").unwrap();let t=strv(&auth,"token");assert!(s.app.call("save_settings",json!({"business_name":"Hacked"}),t).is_err());assert!(s.app.call("refund",json!({}),t).is_err());assert!(s.app.call("save_product",json!({}),t).is_err());let snap=s.app.call("snapshot",json!({}),t).unwrap();assert!(snap["users"].as_array().unwrap().is_empty());let stored=s.app.db.one("SELECT password_hash FROM users WHERE id=?",&[u["id"].clone()]).unwrap();assert!(strv(&stored,"password_hash").starts_with("$argon2id$"));s.call("save_user",json!({"id":u["id"],"name":"Cashier","username":"cashier","role":"cashier","active":false}));assert!(s.app.call("snapshot",json!({}),t).is_err());}
#[test]fn cash_split_payment_idempotency_and_stock(){let mut s=Store::new();let p=s.product(11800,10000);let pid=p["id"].clone();let req=pos_core::id();let sale=s.sale(p.clone(),json!([{"method":"Cash","amount":6000},{"method":"Card","amount":6000}]),&req);assert_eq!(sale["sale"]["total"],11800);assert_eq!(sale["sale"]["tax"],1800);assert_eq!(sale["sale"]["change_due"],200);assert_eq!(sale["payments"].as_array().unwrap().iter().map(|p|int(p,"amount")).sum::<i64>(),11800);let again=s.sale(p,json!([{"method":"Cash","amount":11800}]),&req);assert_eq!(again["sale"]["id"],sale["sale"]["id"]);assert_eq!(s.app.db.one("SELECT stock FROM products WHERE id=?",&[pid]).unwrap()["stock"],9000);}
#[test]fn failed_sale_rolls_back_all_lines_and_finances(){let mut s=Store::new();let p=s.product(100,1000);let mut second=s.product(200,0);second["quantity"]=2000.into();let args=json!({"request_id":pos_core::id(),"discount_bp":0,"items":[p.clone(),second],"payments":[{"method":"Cash","amount":500}]});assert!(s.app.call("checkout",args,&s.token).is_err());assert_eq!(s.app.db.one("SELECT COUNT(*) AS count FROM sales",&[]).unwrap()["count"],0);assert_eq!(s.app.db.one("SELECT stock FROM products WHERE id=?",&[p["id"].clone()]).unwrap()["stock"],1000);assert!(s.app.call("checkout",json!({"request_id":pos_core::id(),"discount_bp":0,"items":[p.clone()],"payments":[{"method":"Card","amount":101}]}),&s.token).is_err());assert!(s.app.call("checkout",json!({"request_id":pos_core::id(),"discount_bp":0,"items":[p],"payments":[{"method":"Cash","amount":99}]}),&s.token).is_err());}
#[test]fn refunds_are_cumulative_atomic_and_cannot_over_return(){let mut s=Store::new();let mut p=s.product(101,10000);p["quantity"]=3000.into();let sale=s.sale(p.clone(),json!([{"method":"Cash","amount":303}]),&pos_core::id());let line=&sale["items"][0];let mut refunded=0;for _ in 0..3 {let r=s.call("refund",json!({"request_id":pos_core::id(),"sale_id":sale["sale"]["id"],"items":[{"sale_item_id":line["id"],"quantity":1000}],"method":"Cash","reason":"Return"}));refunded+=int(&r,"amount");}assert_eq!(refunded,303);assert!(s.app.call("refund",json!({"request_id":pos_core::id(),"sale_id":sale["sale"]["id"],"items":[{"sale_item_id":line["id"],"quantity":1}],"method":"Cash","reason":"Extra"}),&s.token).is_err());let totals=s.app.db.one("SELECT SUM(net) AS net,SUM(tax) AS tax,SUM(cost) AS cost FROM refund_items",&[]).unwrap();assert_eq!(totals["net"],line["net"]);assert_eq!(totals["tax"],line["tax"]);assert_eq!(totals["cost"],150);assert_eq!(s.app.db.one("SELECT stock FROM products WHERE id=?",&[p["id"].clone()]).unwrap()["stock"],10000);}
#[test]fn supplier_purchase_and_credit_payment(){let mut s=Store::new();let p=s.product(11800,0);let supplier=s.call("save_supplier",json!({"name":"Supplier"}));let req=pos_core::id();let args=json!({"request_id":req,"supplier_id":supplier["id"],"items":[{"product_id":p["id"],"quantity":5000,"cost":5000,"tax_bp":1800}],"paid":10000});let purchase=s.call("purchase",args.clone());let again=s.call("purchase",args);assert_eq!(again["id"],purchase["id"]);assert_eq!(s.app.db.one("SELECT balance FROM suppliers WHERE id=?",&[supplier["id"].clone()]).unwrap()["balance"],19500);s.call("supplier_payment",json!({"contact_id":supplier["id"],"document_id":purchase["id"],"amount":19500,"method":"Bank transfer"}));let c=s.call("save_customer",json!({"name":"Customer","credit_limit":20000}));let sale=s.call("checkout",json!({"request_id":pos_core::id(),"customer_id":c["id"],"items":[p],"discount_bp":0,"payments":[{"method":"Credit","amount":11800}]}));s.call("customer_payment",json!({"contact_id":c["id"],"document_id":sale["sale"]["id"],"amount":5800,"method":"Cash"}));s.call("refund",json!({"request_id":pos_core::id(),"sale_id":sale["sale"]["id"],"items":[{"sale_item_id":sale["items"][0]["id"],"quantity":500}],"reason":"Partial credit return","method":"Credit"}));assert_eq!(s.app.db.one("SELECT balance FROM customers WHERE id=?",&[c["id"].clone()]).unwrap()["balance"],100);s.call("customer_payment",json!({"contact_id":c["id"],"document_id":sale["sale"]["id"],"amount":100,"method":"Cash"}));}
#[test]fn holds_import_constraints_backup_restore_and_restart(){let mut s=Store::new();let p=s.product(1000,5000);let h=s.call("hold",json!({"name":"Test hold","items":[p.clone()],"discount_bp":0}));assert_eq!(s.call("resume",json!({"id":h["id"]}))["cart"]["name"],"Test hold");let backup=s.call("backup",json!({}));s.call("adjust_stock",json!({"product_id":p["id"],"quantity":-1000,"reason":"Damaged"}));s.call("restore",json!({"path":backup["path"],"confirmation":"RESTORE"}));assert!(s.app.call("snapshot",json!({}),&s.token).is_err());assert_eq!(s.app.db.one("SELECT stock FROM products WHERE id=?",&[p["id"].clone()]).unwrap()["stock"],5000);let mut reopened=App::open(s._dir.path()).unwrap();assert_eq!(reopened.call("status",json!({}),"").unwrap()["needs_setup"],false);assert!(reopened.call("login",json!({"username":"admin","password":"Secure-test-123"}),"").is_ok());}
#[test]fn duplicate_barcodes_rollback_import(){let mut s=Store::new();let p=s.product(1000,0);let row=json!({"name":"Duplicate","sku":"unique","barcode":p["barcode"],"price":1000,"cost":0,"tax_bp":0,"stock":0,"min_stock":0,"unit":"pcs"});assert!(s.app.call("import_products",json!({"rows":[row]}),&s.token).is_err());assert_eq!(s.app.db.one("SELECT COUNT(*) AS count FROM products",&[]).unwrap()["count"],1);}
#[test]fn integer_money_and_printer_validation(){assert_eq!(money::amount(12345,1500).unwrap(),18518);assert_eq!(money::tax_inclusive(11800,1800).unwrap(),(10000,1800));assert!(money::percent(100,10001).is_err());assert!(pos_core::printing::build_raw(&json!({"protocol":"ESC/POS","text":"Test\u{1b}"})).is_err());assert!(pos_core::printing::build_raw(&json!({"protocol":"TSPL","name":"Product","barcode":"123456789","price":"INR 10.00","width":60,"height":40,"copies":1})).unwrap().starts_with(b"SIZE 60 mm"));}
#[test]fn textile_activation_compatible_signature_and_device_binding(){use ed25519_dalek::{SigningKey,Signer,pkcs8::{EncodePublicKey,spki::der::pem::LineEnding}};use base64::{Engine,engine::general_purpose::URL_SAFE_NO_PAD};let private=SigningKey::generate(&mut rand_core::OsRng);let public=private.verifying_key().to_public_key_pem(LineEnding::LF).unwrap();let mut payload=vec![1,1];payload.extend([0xab;12]);payload.extend(100u32.to_be_bytes());payload.extend(0u32.to_be_bytes());payload.extend(42u16.to_be_bytes());let mut message=b"TERP-KEY-V1:".to_vec();message.extend(&payload);payload.extend(private.sign(&message).to_bytes());let token=format!("TK1-{}",URL_SAFE_NO_PAD.encode(&payload));let good=pos_core::security::licensing::verify_token(&token,&"ab".repeat(32),&public).unwrap();assert_eq!(good,(1735689700,None));assert!(pos_core::security::licensing::verify_token(&token,&"cd".repeat(32),&public).is_err());payload[5]^=1;assert!(pos_core::security::licensing::verify_token(&format!("TK1-{}",URL_SAFE_NO_PAD.encode(payload)),&"ab".repeat(32),&public).is_err());}

#[test]
fn technician_role_custom_permissions_override_and_void_sale() {
    let mut s = Store::new();
    let p = s.product(10000, 10000);
    let tech = s.call("save_user", json!({
        "name": "Tech Support",
        "username": "tech1",
        "password": "tech-password-123",
        "role": "technician",
        "active": true
    }));
    let tech_auth = s.app.call("login", json!({"username": "tech1", "password": "tech-password-123"}), "").unwrap();
    let tech_tok = strv(&tech_auth, "token");
    // Technician can configure settings and view users
    s.app.call("save_settings", json!({"receipt_width": 58}), tech_tok).unwrap();
    assert!(!s.app.call("snapshot", json!({}), tech_tok).unwrap()["users"].as_array().unwrap().is_empty());

    // Cashier with custom permission cannot void, but manager override token authorizes void_sale
    s.call("save_user", json!({
        "name": "Cashier Two",
        "username": "cashier2",
        "password": "cashier2-pass",
        "role": "cashier",
        "active": true,
        "permissions": ["view_products", "view_sales", "sale", "hold"]
    }));
    let c_auth = s.app.call("login", json!({"username": "cashier2", "password": "cashier2-pass"}), "").unwrap();
    let c_tok = strv(&c_auth, "token");
    let sale = s.app.call("checkout", json!({
        "items": [p.clone()],
        "discount_bp": 0,
        "payments": [{"method": "Gift Card", "amount": 10000}],
        "request_id": pos_core::id()
    }), c_tok).unwrap();
    assert!(s.app.call("void_sale", json!({"sale_id": sale["sale"]["id"], "reason": "Mistake"}), c_tok).is_err());

    let ov = s.app.call("authorize", json!({
        "username": "admin",
        "password": "Secure-test-123",
        "permission": "void_sales"
    }), c_tok).unwrap();
    let voided = s.app.call("void_sale", json!({
        "sale_id": sale["sale"]["id"],
        "reason": "Manager approved void",
        "override_token": ov["override_token"]
    }), c_tok).unwrap();
    assert_eq!(voided["sale"]["status"], "voided");
    assert_eq!(s.app.db.one("SELECT stock FROM products WHERE id=?", &[p["id"].clone()]).unwrap()["stock"], 10000);

    // Bulk stock & delete product safety
    s.call("bulk_stock", json!({
        "mode": "set",
        "reason": "Physical count",
        "items": [{"product_id": p["id"], "quantity": 25000}]
    }));
    assert_eq!(s.app.db.one("SELECT stock FROM products WHERE id=?", &[p["id"].clone()]).unwrap()["stock"], 25000);
    assert!(s.app.call("delete_product", json!({"id": p["id"]}), &s.token).is_err());
    let unused = s.call("save_product", json!({"name": "Unused", "sku": "UNUSED-1", "price": 500, "cost": 200, "tax_bp": 0, "stock": 0, "min_stock": 0, "unit": "pcs", "color": "#219dd3"}));
    s.call("delete_product", json!({"id": unused["id"]}));
    let _ = tech;
}

#[test]
fn drawer_and_label_template_commands() {
    let mut s = Store::new();
    assert_eq!(pos_core::printing::build_raw(&json!({"protocol": "DRAWER"})).unwrap(), vec![27, 112, 0, 25, 250]);
    let zpl = pos_core::printing::build_raw(&json!({
        "protocol": "ZPL",
        "name": "Shirt",
        "barcode": "12345678",
        "price": "INR 99.00",
        "width": 50,
        "height": 25,
        "copies": 2,
        "bar_width": 3,
        "darkness": 10,
        "speed": 4
    })).unwrap();
    let zpl_s = String::from_utf8(zpl).unwrap();
    assert!(zpl_s.contains("^MD20^PR4"));
    assert!(zpl_s.contains("^BY3"));
    let tpl = s.call("save_barcode_template", json!({"name": "50x25 Standard", "config": {"width": 50, "height": 25}}));
    assert_eq!(s.call("snapshot", json!({}))["barcode_templates"].as_array().unwrap().len(), 1);
    s.call("delete_barcode_template", json!({"id": tpl["id"]}));
}

#[test]
fn purchase_payment_methods_shop_id_and_license_tamper_seal() {
    let mut s = Store::new();
    let p = s.product(10000, 0);
    let sup = s.call("save_supplier", json!({"name": "Textile Mills"}));

    // Purchase via GPay (partial payment) + Credit purchase
    let pur_gpay = s.call("purchase", json!({
        "request_id": pos_core::id(),
        "supplier_id": sup["id"],
        "payment_method": "GPay",
        "paid": 4000,
        "items": [{"product_id": p["id"], "quantity": 1000, "cost": 5000, "tax_bp": 0}]
    }));
    let row = s.app.db.one("SELECT payment_method, paid, total FROM purchases WHERE id=?", &[pur_gpay["id"].clone()]).unwrap();
    assert_eq!(row["payment_method"], "GPay");
    assert_eq!(row["paid"], 4000);
    assert_eq!(s.app.db.one("SELECT balance FROM suppliers WHERE id=?", &[sup["id"].clone()]).unwrap()["balance"], 1000);

    let pur_credit = s.call("purchase", json!({
        "request_id": pos_core::id(),
        "supplier_id": sup["id"],
        "payment_method": "Credit",
        "paid": 9999,
        "items": [{"product_id": p["id"], "quantity": 1000, "cost": 3000, "tax_bp": 0}]
    }));
    assert_eq!(s.app.db.one("SELECT paid, payment_method FROM purchases WHERE id=?", &[pur_credit["id"].clone()]).unwrap()["paid"], 0);
    assert_eq!(s.app.db.one("SELECT balance FROM suppliers WHERE id=?", &[sup["id"].clone()]).unwrap()["balance"], 4000);

    // Shop ID setting
    s.call("save_settings", json!({"shop_id": "TEX-MUM-01"}));
    assert_eq!(s.call("snapshot", json!({}))["settings"]["shop_id"], "TEX-MUM-01");

    // .terplic JSON extraction & tamper seal check
    let (tok, cust) = pos_core::security::licensing::parse_activation_input(
        r#"{"key":"TK1-EXAMPLEKEY","customer":"Loom & Thread"}"#
    ).unwrap();
    assert_eq!(tok, "TK1-EXAMPLEKEY");
    assert_eq!(cust, "Loom & Thread");

    // Tampering with license.json first_run must be rejected by App::open
    let lic_path = s._dir.path().join("license.json");
    let mut lic: Value = serde_json::from_slice(&std::fs::read(&lic_path).unwrap()).unwrap();
    lic["first_run"] = json!(100);
    std::fs::write(&lic_path, serde_json::to_vec(&lic).unwrap()).unwrap();
    assert!(App::open(s._dir.path()).is_err());
}

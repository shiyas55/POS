use crate::database::Result;
use argon2::{
    password_hash::{PasswordHash, SaltString},
    Argon2, PasswordHasher, PasswordVerifier,
};
use rand_core::OsRng;

pub mod licensing;

pub const PERMISSIONS: &[(&str, &str)] = &[
    ("view_products", "View products"),
    ("add_products", "Add products"),
    ("edit_products", "Edit products"),
    ("delete_products", "Delete or archive products"),
    ("view_sales", "View sales and receipts"),
    ("sale", "Process POS sales"),
    ("hold", "Hold and resume sales"),
    ("apply_discounts", "Apply discounts"),
    ("change_prices", "Change unit prices"),
    ("refund_sales", "Refund / return items"),
    ("void_sales", "Void / cancel completed sales"),
    ("inventory", "Adjust and bulk-update stock"),
    ("purchases", "Manage suppliers and purchases"),
    ("customers", "Manage customers and credit payments"),
    ("expenses", "Record and view expenses"),
    ("view_reports", "View reports and dashboard"),
    ("print", "Print receipts, labels, and open cash drawer"),
    ("manage_users", "Manage users and permissions"),
    ("configure_settings", "Configure store and hardware settings"),
    ("license", "Activate offline licence keys"),
    ("backup", "Create database backups"),
    ("restore", "Restore database backups"),
];

pub fn hash(password: &str) -> Result<String> {
    if password.len() < 8 || password.len() > 256 {
        return Err("Password must contain 8–256 characters".into());
    }
    Argon2::default()
        .hash_password(password.as_bytes(), &SaltString::generate(&mut OsRng))
        .map(|p| p.to_string())
        .map_err(|e| e.to_string())
}

pub fn verify(password: &str, hash: &str) -> bool {
    PasswordHash::new(hash)
        .ok()
        .map(|h| Argon2::default().verify_password(password.as_bytes(), &h).is_ok())
        .unwrap_or(false)
}

pub fn role_permissions(role: &str) -> Vec<&'static str> {
    match role {
        "admin" => PERMISSIONS.iter().map(|(k, _)| *k).collect(),
        "technician" => vec![
            "view_products",
            "add_products",
            "edit_products",
            "view_sales",
            "sale",
            "hold",
            "apply_discounts",
            "change_prices",
            "view_reports",
            "print",
            "manage_users",
            "configure_settings",
            "license",
            "backup",
            "restore",
            "inventory",
            "customers",
        ],
        "manager" => PERMISSIONS
            .iter()
            .map(|(k, _)| *k)
            .filter(|k| !matches!(*k, "manage_users" | "configure_settings" | "restore" | "license"))
            .collect(),
        "cashier" => vec![
            "view_products",
            "view_sales",
            "sale",
            "hold",
            "customers",
            "print",
        ],
        _ => vec![],
    }
}

pub fn allowed(role: &str, action: &str) -> bool {
    if action == "read" {
        return true;
    }
    role_permissions(role).contains(&action)
}

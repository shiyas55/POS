#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::sync::Mutex;
use tauri::Manager;

#[tauri::command]
async fn command(
    state: tauri::State<'_, std::sync::Arc<Mutex<pos_core::App>>>,
    command: String,
    args: serde_json::Value,
    token: String,
) -> Result<serde_json::Value, String> {
    let app = state.inner().clone();
    tauri::async_runtime::spawn_blocking(move || {
        app.lock()
            .map_err(|_| "Application state is unavailable".to_string())?
            .call(&command, args, &token)
    })
    .await
    .map_err(|e| e.to_string())?
}

fn main() {
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .setup(|app| {
            let path = app.path().app_data_dir()?;
            let core = pos_core::App::open(&path).map_err(std::io::Error::other)?;
            app.manage(std::sync::Arc::new(Mutex::new(core)));
            if let Some(window) = app.get_webview_window("main") {
                let _ = window.maximize();
            }
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![command])
        .run(tauri::generate_context!())
        .expect("Unable to start Offline POS Pro");
}

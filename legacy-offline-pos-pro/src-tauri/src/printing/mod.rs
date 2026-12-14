use crate::{database::Result, int, strv};
use serde_json::{json, Value};

#[cfg(windows)]
mod windows;

pub fn printers() -> Result<Value> {
    #[cfg(windows)]
    {
        let o = std::process::Command::new("powershell.exe")
            .args([
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                "ConvertTo-Json -Compress -InputObject @(Get-Printer | Select-Object Name,DriverName,PortName)",
            ])
            .output()
            .map_err(|e| e.to_string())?;
        if !o.status.success() {
            return Err(String::from_utf8_lossy(&o.stderr).into());
        }
        serde_json::from_slice(&o.stdout).map_err(|e| e.to_string())
    }
    #[cfg(not(windows))]
    {
        Ok(json!([]))
    }
}

pub fn build_raw(v: &Value) -> Result<Vec<u8>> {
    let protocol = strv(v, "protocol");
    let text = strv(v, "text");
    if text.len() > 100_000 {
        return Err("Print job is too large".into());
    }
    match protocol {
        "DRAWER" => Ok(vec![27, 112, 0, 25, 250]),
        "ESC/POS" => {
            if text.bytes().any(|b| b == 27 || b == 29 || b == 0) {
                return Err("Control bytes are not allowed in receipt text".into());
            }
            let mut b = vec![27, 64];
            b.extend(text.bytes().map(|c| if c < 128 { c } else { b'?' }));
            b.extend_from_slice(b"\n\n\n");
            b.extend([29, 86, 0]);
            if v["drawer"] == json!(true) {
                b.extend([27, 112, 0, 25, 250]);
            }
            Ok(b)
        }
        "TSPL" | "ZPL" => {
            let name = strv(v, "name");
            let barcode = strv(v, "barcode");
            let price = strv(v, "price");
            if [name, barcode, price].iter().any(|s| {
                s.chars()
                    .any(|c| !c.is_ascii() || c.is_control() || ['"', '^', '~', '\\'].contains(&c))
            }) {
                return Err(
                    "Direct label printing requires ASCII text without printer control characters. Use the print preview for Unicode labels."
                        .into(),
                );
            }
            let width = int(v, "width");
            let height = int(v, "height");
            let copies = int(v, "copies");
            if !(20..=150).contains(&width)
                || !(15..=150).contains(&height)
                || !(1..=1000).contains(&copies)
                || barcode.is_empty()
            {
                return Err("Invalid label size, barcode, or copy count".into());
            }
            let bar_width = int(v, "bar_width").clamp(1, 6);
            let bar_width = if bar_width == 0 { 2 } else { bar_width };
            let bar_height = int(v, "bar_height");
            let bar_height = if bar_height <= 0 { 48 } else { bar_height.clamp(20, 200) };
            let darkness = int(v, "darkness");
            let darkness = if darkness <= 0 { 8 } else { darkness.clamp(1, 15) };
            let speed = int(v, "speed");
            let speed = if speed <= 0 { 4 } else { speed.clamp(1, 12) };
            let gap = int(v, "gap");
            let gap = if gap <= 0 { 2 } else { gap.clamp(0, 20) };
            if protocol == "TSPL" {
                Ok(format!(
                    "SIZE {width} mm,{height} mm\r\nGAP {gap} mm,0 mm\r\nDENSITY {darkness}\r\nSPEED {speed}\r\nDIRECTION 1\r\nCLS\r\nTEXT 20,16,\"2\",0,1,1,\"{name}\"\r\nBARCODE 20,48,\"128\",{bar_height},1,0,{bar_width},{bar_width},\"{barcode}\"\r\nTEXT 20,{},\"2\",0,1,1,\"{price}\"\r\nPRINT {copies},1\r\n",
                    58 + bar_height + 24
                )
                .into_bytes())
            } else {
                let zpl_darkness = (darkness * 2).min(30);
                Ok(format!(
                    "^XA^MD{zpl_darkness}^PR{speed}^PW{}^LL{}^FO20,16^A0N,24,24^FD{name}^FS^FO20,48^BY{bar_width}^BCN,{bar_height},Y,N,N^FD{barcode}^FS^FO20,{}^A0N,24,24^FD{price}^FS^PQ{copies}^XZ",
                    width * 8,
                    height * 8,
                    58 + bar_height + 24
                )
                .into_bytes())
            }
        }
        _ => Err("Unsupported printer language".into()),
    }
}

pub fn print(printer: &str, v: &Value) -> Result<Value> {
    let bytes = build_raw(v)?;
    #[cfg(windows)]
    {
        windows::send(printer, &bytes)?;
        Ok(json!({ "ok": true }))
    }
    #[cfg(not(windows))]
    {
        let _ = (printer, bytes);
        Err("Direct printing requires Windows. Use Print preview and the system print dialog on this computer.".into())
    }
}

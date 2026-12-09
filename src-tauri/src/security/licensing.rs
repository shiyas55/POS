use crate::database::Result;
use base64::{engine::general_purpose::URL_SAFE_NO_PAD, Engine};
use ed25519_dalek::{pkcs8::DecodePublicKey, Signature, VerifyingKey};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::{
    path::{Path, PathBuf},
    process::Command,
};

const EPOCH: i64 = 1735689600;

#[derive(Serialize, Deserialize)]
pub struct License {
    pub token: String,
    pub first_run: i64,
    pub high_water: i64,
    pub issued: i64,
    pub customer: String,
    #[serde(default)]
    pub seal: String,
    #[serde(skip)]
    pub device: String,
    #[serde(skip)]
    path: PathBuf,
    #[serde(skip)]
    anchor_path: PathBuf,
}

#[derive(Serialize, Deserialize)]
struct AnchorState {
    first_run: i64,
    high_water: i64,
    issued: i64,
    seal: String,
}

impl License {
    pub fn open(dir: &Path) -> Result<Self> {
        let path = dir.join("license.json");
        let anchor_path = dir.join(".sys_state");
        let now = chrono::Utc::now().timestamp();
        let device = device_id(dir)?;

        let anchor = if anchor_path.exists() {
            let raw = std::fs::read(&anchor_path).map_err(|e| e.to_string())?;
            let a = serde_json::from_slice::<AnchorState>(&raw)
                .map_err(|_| "System licence anchor is damaged. Contact vendor support.".to_string())?;
            if a.seal != anchor_seal(&device, a.first_run, a.high_water, a.issued) {
                return Err("System licence anchor integrity check failed.".into());
            }
            Some(a)
        } else {
            None
        };

        let mut s = if path.exists() {
            let mut loaded = serde_json::from_slice::<Self>(
                &std::fs::read(&path).map_err(|e| e.to_string())?,
            )
            .map_err(|_| {
                "Licence state is damaged. Restore license.json from backup or contact the vendor."
                    .to_string()
            })?;
            loaded.device = device.clone();
            loaded.path = path;
            loaded.anchor_path = anchor_path;

            // Verify cryptographic seal when present (backward compatible with legacy unsealed state on first upgrade).
            if !loaded.seal.is_empty() && loaded.seal != loaded.compute_seal() {
                return Err("Licence state failed tamper verification. Contact vendor support.".into());
            }
            loaded
        } else {
            Self {
                token: String::new(),
                first_run: anchor.as_ref().map(|a| a.first_run).unwrap_or(now),
                high_water: anchor.as_ref().map(|a| a.high_water).unwrap_or(now),
                issued: anchor.as_ref().map(|a| a.issued).unwrap_or(0),
                customer: String::new(),
                seal: String::new(),
                device,
                path,
                anchor_path,
            }
        };

        if let Some(a) = anchor {
            // Prevent resetting trial start or high-water clock by replacing/deleting license.json.
            s.first_run = s.first_run.min(a.first_run);
            s.high_water = s.high_water.max(a.high_water);
            s.issued = s.issued.max(a.issued);
        }

        s.persist()?;
        Ok(s)
    }

    fn compute_seal(&self) -> String {
        hex::encode(Sha256::digest(format!(
            "TERP-SEAL-V1:{}:{}:{}:{}:{}:{}",
            self.device, self.first_run, self.high_water, self.issued, self.token, self.customer
        )))
    }

    fn persist(&mut self) -> Result<()> {
        self.seal = self.compute_seal();
        let tmp = self.path.with_extension("tmp");
        std::fs::write(&tmp, serde_json::to_vec(self).unwrap()).map_err(|e| e.to_string())?;
        if cfg!(windows) && self.path.exists() {
            std::fs::remove_file(&self.path).map_err(|e| e.to_string())?;
        }
        std::fs::rename(tmp, &self.path).map_err(|e| e.to_string())?;

        let anchor = AnchorState {
            first_run: self.first_run,
            high_water: self.high_water,
            issued: self.issued,
            seal: anchor_seal(&self.device, self.first_run, self.high_water, self.issued),
        };
        let anchor_tmp = self.anchor_path.with_extension("tmp");
        std::fs::write(&anchor_tmp, serde_json::to_vec(&anchor).unwrap())
            .map_err(|e| e.to_string())?;
        if cfg!(windows) && self.anchor_path.exists() {
            std::fs::remove_file(&self.anchor_path).map_err(|e| e.to_string())?;
        }
        std::fs::rename(anchor_tmp, &self.anchor_path).map_err(|e| e.to_string())
    }

    pub fn status(&mut self) -> Result<Value> {
        let now = chrono::Utc::now().timestamp();
        let clock_ok = now + 300 >= self.high_water;
        self.high_water = self.high_water.max(now);
        self.persist()?;
        let verified = if self.token.is_empty() {
            None
        } else {
            Some(verify_token(
                &self.token,
                &self.device,
                include_str!("licence_public_key.pem"),
            )?)
        };
        let expires = verified
            .as_ref()
            .and_then(|v| v.1)
            .or_else(|| if verified.is_none() { Some(self.first_run + 30 * 86400) } else { None });
        let active = clock_ok && expires.map(|e| now <= e).unwrap_or(true);
        let id = self.device[..24]
            .to_uppercase()
            .as_bytes()
            .chunks(4)
            .map(|v| String::from_utf8_lossy(v).to_string())
            .collect::<Vec<_>>()
            .join("-");
        Ok(json!({
            "active": active,
            "mode": if verified.is_some() { "activated" } else { "trial" },
            "system_id": id,
            "customer": self.customer,
            "expires_at": expires.and_then(|x| chrono::DateTime::from_timestamp(x, 0).map(|d| d.to_rfc3339())),
            "days_remaining": expires.map(|e| ((e - now).max(0) + 86399) / 86400),
            "permanent": expires.is_none(),
            "clock_ok": clock_ok
        }))
    }

    pub fn activate(&mut self, input: &str, customer: &str) -> Result<Value> {
        let (token, embedded_customer) = parse_activation_input(input)?;
        let (issued, expires) = verify_token(
            &token,
            &self.device,
            include_str!("licence_public_key.pem"),
        )?;
        let now = chrono::Utc::now().timestamp();
        if issued < self.issued {
            return Err("A newer activation key has already been applied".into());
        }
        if issued > now + 300 || expires.is_some_and(|e| e < now) {
            return Err("Activation key has expired or the computer clock is incorrect".into());
        }
        self.token = token;
        self.issued = issued;
        self.customer = if !customer.trim().is_empty() {
            customer.trim().to_owned()
        } else {
            embedded_customer
        };
        self.persist()?;
        self.status()
    }
}

fn anchor_seal(device: &str, first_run: i64, high_water: i64, issued: i64) -> String {
    hex::encode(Sha256::digest(format!(
        "TERP-ANCHOR-V1:{device}:{first_run}:{high_water}:{issued}"
    )))
}

/// Parses either a pasted `TK1-...` key string or an exported `.terplic` offline licence file.
pub fn parse_activation_input(raw: &str) -> Result<(String, String)> {
    let trimmed = raw.trim();
    if trimmed.is_empty() {
        return Err("Activation key or .terplic licence file is required".into());
    }
    if let Ok(val) = serde_json::from_str::<Value>(trimmed) {
        let token = val["key"]
            .as_str()
            .or_else(|| val["token"].as_str())
            .or_else(|| val["activation_key"].as_str())
            .unwrap_or("")
            .split_whitespace()
            .collect::<String>();
        let customer = val["customer"]
            .as_str()
            .or_else(|| val["shop"].as_str())
            .or_else(|| val["owner"].as_str())
            .unwrap_or("")
            .trim()
            .to_string();
        if !token.is_empty() {
            return Ok((token, customer));
        }
    }
    if let Some(pos) = trimmed.find("TK1-") {
        let token: String = trimmed[pos..]
            .split(|c: char| c.is_whitespace() || c == '"' || c == '\'')
            .next()
            .unwrap_or("")
            .to_string();
        if !token.is_empty() {
            return Ok((token, String::new()));
        }
    }
    Ok((trimmed.split_whitespace().collect::<String>(), String::new()))
}

pub fn verify_token(token: &str, device: &str, pem: &str) -> Result<(i64, Option<i64>)> {
    let raw = URL_SAFE_NO_PAD
        .decode(
            token
                .strip_prefix("TK1-")
                .ok_or("Activation key must start with TK1-")?,
        )
        .map_err(|_| "Invalid activation key encoding")?;
    if raw.len() != 88 {
        return Err("Invalid activation key length".into());
    }
    let key = VerifyingKey::from_public_key_pem(pem).map_err(|_| "Invalid vendor public key")?;
    let mut message = b"TERP-KEY-V1:".to_vec();
    message.extend_from_slice(&raw[..24]);
    key.verify_strict(
        &message,
        &Signature::from_slice(&raw[24..]).map_err(|_| "Invalid signature")?,
    )
    .map_err(|_| "Activation signature is invalid")?;
    if raw[0] != 1 || raw[1] > 1 || hex::encode(&raw[2..14]) != device[..24] {
        return Err("Activation key belongs to a different system or version".into());
    }
    let issued = EPOCH + u32::from_be_bytes(raw[14..18].try_into().unwrap()) as i64;
    let expiry = EPOCH + u32::from_be_bytes(raw[18..22].try_into().unwrap()) as i64;
    if raw[1] == 0 && expiry < issued {
        return Err("Invalid licence period".into());
    }
    Ok((issued, if raw[1] == 1 { None } else { Some(expiry) }))
}

fn device_id(dir: &Path) -> Result<String> {
    let mut material = String::new();
    #[cfg(target_os = "macos")]
    if let Ok(o) = Command::new("/usr/sbin/ioreg")
        .args(["-rd1", "-c", "IOPlatformExpertDevice"])
        .output()
    {
        let s = String::from_utf8_lossy(&o.stdout);
        if let Some(line) = s.lines().find(|l| l.contains("\"IOPlatformUUID\"")) {
            if let Some(id) = line.split('"').nth(3) {
                material = format!("mac_uuid:{id}");
            }
        }
    }
    #[cfg(target_os = "windows")]
    {
        let script = r#"$a=@();$g=(Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Cryptography').MachineGuid;if($g){$a+='win_guid:'+$g.Trim()};$b=Get-ItemProperty 'HKLM:\HARDWARE\DESCRIPTION\System\BIOS';foreach($f in @('SystemManufacturer','SystemProductName')){if($b.$f){$a+=$f+':'+$b.$f.Trim()}};$v=(Get-CimInstance Win32_LogicalDisk -Filter ('DeviceID="'+$env:SystemDrive+'"')).VolumeSerialNumber;if($v){$a+='vol:'+$v.Replace('-','').ToLower()};$a -join '|'"#;
        if let Ok(o) = Command::new("powershell.exe")
            .args(["-NoProfile", "-NonInteractive", "-Command", script])
            .output()
        {
            if o.status.success() {
                material = String::from_utf8_lossy(&o.stdout).trim().to_string();
            }
        }
    }
    #[cfg(target_os = "linux")]
    if let Ok(id) = std::fs::read_to_string("/etc/machine-id") {
        material = format!("linux_id:{}", id.trim());
    }
    if material.is_empty() {
        let p = dir.join(".device_seed");
        let seed = if p.exists() {
            std::fs::read_to_string(&p).map_err(|e| e.to_string())?
        } else {
            let s = uuid::Uuid::new_v4().simple().to_string();
            std::fs::write(&p, &s).map_err(|e| e.to_string())?;
            s
        };
        material = format!("seed:{seed}");
    }
    Ok(hex::encode(Sha256::digest(format!(
        "textile-erp-device-v1:{material}"
    ))))
}

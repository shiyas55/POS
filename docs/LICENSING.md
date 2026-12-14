# AL POS ERP — Offline Ed25519 Licensing & AL License Manager

## Security Architecture
1. **Asymmetric Ed25519 Signatures**: Private signing keys live **exclusively** inside the developer's encrypted `.alvault` (`PBKDF2-HMAC-SHA256`, 600,000 iterations + `AES-256-GCM`), never shipped with **AL POS ERP**.
2. **Customer Public Keys Embedded**:
   - `al_pos_erp/apps/licensing/keys/al_public_key.pem`: Verifies `AL1-...` keys and `.alposlic` files issued by **AL License Manager**.
   - `al_pos_erp/apps/licensing/keys/terp_public_key.pem`: Preserves backward compatibility with `TK1-...` / `.terplic` keys issued by Textile ERP Mac Licence Generator.
3. **Hardware Fingerprint & Anti-Rollback**:
   - Identical 24-hex hyphenated `System ID` across macOS (`IOPlatformUUID`), Windows (`MachineGuid` + BIOS + Volume Serial), and Linux (`/etc/machine-id`).
   - Dual SHA-256 sealed state (`license_state.json` + `.sys_state`) tracks high-water clock timestamps and blocks clock-rollback or replay of older keys.
4. **Safe Read-Only Expiry Mode**:
   - When expired or tampered, write operations on business endpoints return HTTP `403` (`license_read_only`), while all existing records, reports, exports, and backups remain accessible and untouched.

## Developer Workflow (`AL License Manager`)
```bash
# 1. Create encrypted developer vault and export public verification PEM to AL POS ERP
.venv/bin/python -m al_license_manager.cli init-vault \
  --export-public al_pos_erp/apps/licensing/keys/al_public_key.pem

# 2. Launch the developer desktop GUI
.venv/bin/python -m al_license_manager.gui
```

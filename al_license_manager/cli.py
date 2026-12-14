"""Command-line interface for developer-only AL License Manager."""

from __future__ import annotations

import argparse
import getpass
import json
import sys
from pathlib import Path

from .history import default_history_path, default_vault_path, record_issue
from .keystore import (
    VaultError,
    create_vault,
    export_public_key,
    read_public_key_pem,
    rotate_passphrase,
    unlock_private_key,
)
from .signer import (
    ALL_BUSINESS_MODES,
    ALL_MODULES,
    FEATURE_BUNDLES,
    LICENSE_PLANS,
    decode_and_verify,
    renew_license,
    sign_license,
    transfer_license,
)


def _prompt_passphrase(confirm: bool = False) -> str:
    p1 = getpass.getpass("Vault passphrase: ")
    if confirm:
        p2 = getpass.getpass("Confirm passphrase: ")
        if p1 != p2:
            raise VaultError("Passphrases do not match.")
    return p1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="al-license-manager", description="AL POS ERP Developer License Authority")
    parser.add_argument("--vault", type=Path, default=default_vault_path(), help="Path to encrypted .alvault file")
    parser.add_argument("--history", type=Path, default=default_history_path(), help="Path to issued history JSON")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init-vault", help="Create encrypted Ed25519 signing vault")
    p_init.add_argument("--overwrite", action="store_true")
    p_init.add_argument("--export-public", type=Path, help="Also write public key PEM to path")

    p_exp = sub.add_parser("export-public", help="Export public verification key PEM")
    p_exp.add_argument("--out", type=Path, required=True)

    sub.add_parser("rotate-passphrase", help="Change developer vault passphrase")

    p_issue = sub.add_parser("issue", help="Generate and sign a new offline license")
    p_issue.add_argument("--machine-id", required=True)
    p_issue.add_argument("--customer", required=True)
    p_issue.add_argument("--phone", default="")
    p_issue.add_argument("--email", default="")
    p_issue.add_argument("--shop-code", default="")
    p_issue.add_argument("--plan", choices=list(LICENSE_PLANS), default="annual")
    p_issue.add_argument("--days", type=int)
    p_issue.add_argument("--bundle", choices=list(FEATURE_BUNDLES), help="Preset bought feature bundle (overrides --modes/--modules)")
    p_issue.add_argument("--modes", default="all", help="Comma-separated modes or 'all'")
    p_issue.add_argument("--modules", default=",".join(ALL_MODULES), help="Comma-separated module IDs")
    p_issue.add_argument("--terminals", type=int, default=1)
    p_issue.add_argument("--notes", default="")
    p_issue.add_argument("--out-file", type=Path, help="Optional .alposlic file destination")

    p_renew = sub.add_parser("renew", help="Renew an existing AL1- key or .alposlic file")
    p_renew.add_argument("--input", required=True, help="Existing AL1- token or path to .alposlic")
    p_renew.add_argument("--plan", choices=list(LICENSE_PLANS), default="annual")
    p_renew.add_argument("--days", type=int)
    p_renew.add_argument("--terminals", type=int)
    p_renew.add_argument("--out-file", type=Path)

    p_tr = sub.add_parser("transfer", help="Transfer an existing license to a new machine ID")
    p_tr.add_argument("--input", required=True, help="Existing AL1- token or path to .alposlic")
    p_tr.add_argument("--new-machine-id", required=True)
    p_tr.add_argument("--days", type=int)
    p_tr.add_argument("--out-file", type=Path)

    p_insp = sub.add_parser("inspect", help="Verify and inspect an AL1- key or .alposlic file")
    p_insp.add_argument("--input", required=True)
    return parser


def _load_input_text(val: str) -> str:
    candidate = Path(val)
    if candidate.exists() and candidate.is_file():
        return candidate.read_text(encoding="utf-8")
    return val


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "init-vault":
            pw = _prompt_passphrase(confirm=True)
            pem = create_vault(args.vault, pw, overwrite=args.overwrite)
            print(f"Created encrypted signing vault: {args.vault}")
            if args.export_public:
                export_public_key(args.vault, args.export_public)
                print(f"Exported public key PEM: {args.export_public}")
            else:
                print(pem)
            return 0

        if args.command == "export-public":
            dest = export_public_key(args.vault, args.out)
            print(f"Exported public key PEM: {dest}")
            return 0

        if args.command == "rotate-passphrase":
            old_pw = getpass.getpass("Current vault passphrase: ")
            new_pw = _prompt_passphrase(confirm=True)
            rotate_passphrase(args.vault, old_pw, new_pw)
            print("Vault passphrase updated cleanly.")
            return 0

        if args.command == "inspect":
            pem = read_public_key_pem(args.vault)
            payload = decode_and_verify(_load_input_text(args.input), pem)
            print(json.dumps(payload, indent=2))
            return 0

        pw = _prompt_passphrase()
        priv, pem = unlock_private_key(args.vault, pw)

        if args.command == "issue":
            if args.bundle:
                bundle = FEATURE_BUNDLES[args.bundle]
                modes = list(bundle["modes"])
                modules = list(bundle["modules"])
            else:
                modes = [m.strip() for m in args.modes.split(",") if m.strip()]
                modules = [m.strip() for m in args.modules.split(",") if m.strip()]
            issued = sign_license(
                priv,
                machine_id=args.machine_id,
                customer_name=args.customer,
                customer_phone=args.phone,
                customer_email=args.email,
                shop_code=args.shop_code,
                plan=args.plan,
                valid_days=args.days,
                allowed_modes=modes,
                enabled_modules=modules,
                terminal_limit=args.terminals,
                notes=args.notes,
            )
            action = "issue"
        elif args.command == "renew":
            prev = decode_and_verify(_load_input_text(args.input), pem)
            issued = renew_license(
                priv,
                prev,
                plan=args.plan,
                valid_days=args.days,
                terminal_limit=args.terminals,
            )
            action = "renew"
        elif args.command == "transfer":
            prev = decode_and_verify(_load_input_text(args.input), pem)
            issued = transfer_license(
                priv,
                prev,
                new_machine_id=args.new_machine_id,
                valid_days=args.days,
            )
            action = "transfer"
        else:
            return 1

        record_issue(args.history, issued, action=action)
        if getattr(args, "out_file", None):
            args.out_file.parent.mkdir(parents=True, exist_ok=True)
            args.out_file.write_text(json.dumps(issued["license_document"], indent=2), encoding="utf-8")
            print(f"Saved license file: {args.out_file}")
        print(issued["activation_key"])
        return 0
    except VaultError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

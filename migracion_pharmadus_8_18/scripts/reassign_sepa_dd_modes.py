#!/usr/bin/env python3
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Cambia el diario fijo de los modos de adeudo directo SEPA 52 y 97.

- Modo 52 «Cobro Cli - Giro SEPA Abanca»: ABANCA - 01 8173 (102) ->
  CREDITO ABANCA - 02 0104 (211).
- Modo 97 «Cobro Cli - Giro SEPA Credito Santander»:
  CRÉDITO SANTANDER ESPAÑOL - 17 3453 (88) -> SANTANDER - 08 9356 (37).

Los IDs se comprueban contra los nombres esperados del modo y del diario
destino. Si en otra base no coinciden, el script se detiene antes de escribir
nada. También exige que el diario actual sea el de origen (o ya el de destino,
para ser idempotente) y que el diario destino tenga habilitado el método del
modo; si no, recuerda ejecutar antes configure_sepa_dd_journals.py.

No toca el origen: solo escribe en la base de destino del fichero de
configuración. Simula por defecto:

    # simulación
    python3 migracion_pharmadus_8_18/scripts/reassign_sepa_dd_modes.py \
      --config migracion_pharmadus_8_18/config.json.comunitea

    # escritura
    python3 migracion_pharmadus_8_18/scripts/reassign_sepa_dd_modes.py \
      --config migracion_pharmadus_8_18/config.json.comunitea --write
"""

import argparse
import json
import os
import sys
import xmlrpc.client

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PARENT_DIR = os.path.dirname(CURRENT_DIR)
if PARENT_DIR not in sys.path:
    sys.path.insert(0, PARENT_DIR)

from scripts.odoo_xmlrpc import OdooXmlRpcClient

MODE_MODEL = "account.payment.mode"
JOURNAL_MODEL = "account.journal"
LINE_MODEL = "account.payment.method.line"

CHANGES = (
    {
        "mode_id": 52,
        "mode_name": "Cobro Cli - Giro SEPA Abanca",
        "source_journal_id": 102,
        "source_journal_name": "ABANCA - 01 8173",
        "target_journal_id": 211,
        "target_journal_name": "CREDITO ABANCA - 02 0104",
    },
    {
        "mode_id": 97,
        "mode_name": "Cobro Cli - Giro SEPA Credito Santander",
        "source_journal_id": 88,
        "source_journal_name": "CRÉDITO SANTANDER ESPAÑOL - 17 3453",
        "target_journal_id": 37,
        "target_journal_name": "SANTANDER - 08 9356",
    },
)

MODE_FIELDS = [
    "id", "name", "active", "payment_type", "payment_method_id",
    "fixed_journal_id", "bank_account_link", "company_id",
]
JOURNAL_FIELDS = [
    "id", "name", "type", "active", "company_id",
    "inbound_payment_method_line_ids",
]
LINE_FIELDS = ["id", "journal_id", "payment_method_id", "payment_type"]


def log(message):
    print(message, flush=True)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description=(
            "Cambia el diario fijo de los modos 52 (Abanca) y 97 (Santander) "
            "a los diarios 211 y 37."
        )
    )
    parser.add_argument(
        "--config",
        required=True,
        help="Fichero de configuración (solo se usa la sección target).",
    )
    parser.add_argument(
        "--write",
        action="store_true",
        help="Escribe los cambios. Sin esta opción solo muestra la simulación.",
    )
    return parser.parse_args(argv)


def load_config(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def make_client(config):
    values = config["target"]
    return OdooXmlRpcClient(
        values["url"],
        values["db"],
        values["username"],
        values["password"],
        verify_ssl=values.get("verify_ssl", True),
    )


def check_fields(client):
    specs = (
        (
            MODE_MODEL,
            ["name", "active", "payment_type", "payment_method_id",
             "fixed_journal_id", "bank_account_link", "company_id"],
            "Falta el módulo account_payment_mode.",
        ),
        (
            JOURNAL_MODEL,
            ["name", "type", "active", "company_id",
             "inbound_payment_method_line_ids"],
            "Revisa los módulos de contabilidad instalados.",
        ),
        (
            LINE_MODEL,
            ["journal_id", "payment_method_id", "payment_type"],
            "Falta el modelo account.payment.method.line.",
        ),
    )
    for model, required, hint in specs:
        try:
            meta = client.execute(model, "fields_get", required)
        except xmlrpc.client.Fault as exc:
            message = (exc.faultString or "").strip().splitlines()[-1]
            raise SystemExit("No se pudo leer {}: {}\n{}".format(model, message, hint))
        missing = [name for name in required if name not in meta]
        if missing:
            raise SystemExit(
                "El modelo {} no tiene los campos {}.\n{}".format(
                    model, ", ".join(missing), hint
                )
            )


def read_mode(client, change):
    rows = client.read(MODE_MODEL, [change["mode_id"]], fields=MODE_FIELDS)
    if not rows:
        return None, "No existe el modo de pago {}.".format(change["mode_id"])
    return rows[0], None


def journal_method_line_ids(client, journal):
    line_ids = journal.get("inbound_payment_method_line_ids") or []
    if not line_ids:
        return set()
    lines = client.read(LINE_MODEL, line_ids, fields=LINE_FIELDS)
    return {
        line["payment_method_id"][0]
        for line in lines
        if line.get("payment_method_id")
    }


def validate_change(client, change):
    """Devuelve (plan, errores) sin escribir nada."""
    errors = []
    mode, error = read_mode(client, change)
    if error:
        return None, [error]
    if mode["name"] != change["mode_name"]:
        errors.append(
            "El modo {} se llama {!r}, no {!r}.".format(
                change["mode_id"], mode["name"], change["mode_name"]
            )
        )
    if not mode["active"]:
        errors.append("El modo {} está archivado.".format(change["mode_id"]))
    if mode["payment_type"] != "inbound":
        errors.append(
            "El modo {} no es entrante: payment_type={}.".format(
                change["mode_id"], mode["payment_type"]
            )
        )
    if mode["bank_account_link"] != "fixed":
        errors.append(
            "El modo {} no tiene banco fijo: bank_account_link={}.".format(
                change["mode_id"], mode["bank_account_link"]
            )
        )
    if not mode.get("fixed_journal_id"):
        errors.append("El modo {} no tiene diario fijo.".format(change["mode_id"]))
        return None, errors
    if errors:
        return None, errors

    current_journal_id = mode["fixed_journal_id"][0]
    if current_journal_id == change["target_journal_id"]:
        action = "already"
    elif current_journal_id == change["source_journal_id"]:
        action = "change"
        if mode["fixed_journal_id"][1] != change["source_journal_name"]:
            errors.append(
                "El diario actual del modo {} es {!r}, no {!r}.".format(
                    change["mode_id"],
                    mode["fixed_journal_id"][1],
                    change["source_journal_name"],
                )
            )
    else:
        errors.append(
            "El modo {} apunta al diario {} ({!r}); se esperaba {} o {}.".format(
                change["mode_id"],
                current_journal_id,
                mode["fixed_journal_id"][1],
                change["source_journal_id"],
                change["target_journal_id"],
            )
        )
        return None, errors

    journal_rows = client.read(
        JOURNAL_MODEL, [change["target_journal_id"]], fields=JOURNAL_FIELDS
    )
    if not journal_rows:
        errors.append(
            "No existe el diario destino {}.".format(change["target_journal_id"])
        )
        return None, errors
    journal = journal_rows[0]
    if journal["name"] != change["target_journal_name"]:
        errors.append(
            "El diario {} se llama {!r}, no {!r}.".format(
                change["target_journal_id"],
                journal["name"],
                change["target_journal_name"],
            )
        )
    if not journal["active"]:
        errors.append("El diario destino {} está archivado.".format(journal["id"]))
    if journal["type"] not in ("bank", "cash", "credit"):
        errors.append(
            "El diario destino {} es de tipo {}.".format(journal["id"], journal["type"])
        )
    if mode["company_id"] != journal["company_id"]:
        errors.append(
            "El modo {} y el diario {} son de compañías distintas.".format(
                change["mode_id"], journal["id"]
            )
        )
    method_id = mode["payment_method_id"][0]
    if method_id not in journal_method_line_ids(client, journal):
        errors.append(
            "El diario destino {} ({}) no tiene habilitado el método {} del "
            "modo. Ejecuta antes configure_sepa_dd_journals.py o añádelo en "
            "Pagos entrantes.".format(
                journal["id"], journal["name"], mode["payment_method_id"][1]
            )
        )

    if errors:
        return None, errors
    return {
        "change": change,
        "mode": mode,
        "journal": journal,
        "action": action,
    }, []


def print_plan(plans, write):
    log(
        "  {:>4}  {:<38} {:<44} {}".format(
            "modo", "nombre", "diario fijo", "acción"
        )
    )
    log("  " + "-" * 108)
    for plan in plans:
        change = plan["change"]
        mode = plan["mode"]
        if plan["action"] == "already":
            action = "ya apunta al destino"
        else:
            action = "CAMBIAR" if write else "cambiaría"
        log(
            "  {:>4}  {:<38} {:<44} {}".format(
                mode["id"],
                mode["name"][:38],
                "{} -> {}".format(
                    change["source_journal_id"], change["target_journal_id"]
                ),
                action,
            )
        )


def verify_modes(client, plans):
    missing = []
    for plan in plans:
        change = plan["change"]
        rows = client.read(
            MODE_MODEL, [change["mode_id"]], fields=["id", "name", "fixed_journal_id"]
        )
        if not rows:
            missing.append((change, None))
            continue
        journal = rows[0].get("fixed_journal_id")
        if not journal or journal[0] != change["target_journal_id"]:
            missing.append((change, rows[0]))
    return missing


def run(argv=None):
    args = parse_args(argv)
    client = make_client(load_config(args.config))
    log("Destino: {}".format(client.url))
    log("Base:    {}".format(client.db))
    log("Modo:    {}".format("ESCRITURA" if args.write else "SIMULACIÓN (sin --write no se escribe nada)"))

    check_fields(client)
    plans = []
    all_errors = []
    for change in CHANGES:
        plan, errors = validate_change(client, change)
        if errors:
            all_errors.extend(errors)
        else:
            plans.append(plan)
    if all_errors:
        log("No se puede continuar:")
        for error in all_errors:
            log("  - {}".format(error))
        return 1

    log("")
    print_plan(plans, args.write)
    pending = [plan for plan in plans if plan["action"] == "change"]
    log("")
    log(
        "{} modos: {} ya apuntan al destino, {} por {}.".format(
            len(plans),
            len(plans) - len(pending),
            len(pending),
            "cambiar" if args.write else "cambiar (simulación)",
        )
    )

    if pending and args.write:
        log("\nCambiando diario fijo...")
        errors = []
        for plan in pending:
            change = plan["change"]
            try:
                client.write(
                    MODE_MODEL,
                    [change["mode_id"]],
                    {"fixed_journal_id": change["target_journal_id"]},
                )
            except xmlrpc.client.Fault as exc:
                message = (exc.faultString or "").strip().splitlines()[-1]
                errors.append((plan, message))
                log(
                    "  FALLA modo {}: {}".format(change["mode_id"], message)
                )
            else:
                log(
                    "  CAMBIADO modo {} -> diario {}".format(
                        change["mode_id"], change["target_journal_id"]
                    )
                )

        missing = verify_modes(client, plans)
        log("")
        log("Comprobación tras escribir:")
        log("  errores:               {}".format(len(errors)))
        log("  modos sin el destino:  {}".format(len(missing)))
        for change, row in missing:
            log(
                "    modo {} (actual: {})".format(
                    change["mode_id"],
                    row.get("fixed_journal_id") if row else "no existe",
                )
            )
        return 1 if (errors or missing) else 0

    if pending:
        log("Simulación: repite con --write para cambiar los diarios fijos.")
    return 0


if __name__ == "__main__":
    sys.exit(run())

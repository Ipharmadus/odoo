#!/usr/bin/env python3
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Corrige el legado Popular y recoloca los modos 14 y 9 en el diario Santander.

Banco Santander absorbió a Banco Popular: la cuenta de empresa 36594
(IBAN ES79 0075 0197 4305 0017 3453) sigue siendo la misma en contenido pero
su entidad debe pasar de 248 POPULAR ESPAÑOL a 57 SANTANDER. No se toca el
IBAN ni la cuenta.

Además:

- Modo 14 «Pago Pro - Confirming Credito Santander»: pasa del diario 88 al
  37 (SANTANDER - 08 9356) y cambia el método conf_popular por
  [confirming_aef] Confirming AEF (id 19).
- Modo 9 «Cobro Cli - Transferencia Credito Santander»: pasa del diario 88 al
  37 y se le borra la nota.

Los IDs se comprueban contra los nombres esperados y contra el estado previo
(88 / método 17 / banco 248), de modo que el script se detiene si la base no es
la esperada. También exige que el diario 37 tenga habilitados Confirming AEF
(salida) y Manual Payment (entrada), que es lo que exige la restricción de
account_payment_mode. Simula por defecto.

    # simulación
    python3 migracion_pharmadus_8_18/scripts/fix_popular_to_santander.py \
      --config migracion_pharmadus_8_18/config.json.comunitea

    # escritura
    python3 migracion_pharmadus_8_18/scripts/fix_popular_to_santander.py \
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

BANK_ACCOUNT_MODEL = "res.partner.bank"
BANK_MODEL = "res.bank"
MODE_MODEL = "account.payment.mode"
METHOD_MODEL = "account.payment.method"
JOURNAL_MODEL = "account.journal"
LINE_MODEL = "account.payment.method.line"

BANK_ACCOUNT_ID = 36594
BANK_ACCOUNT_IBAN = "ES79 0075 0197 4305 0017 3453"
POPULAR_BANK_ID = 248
SANTANDER_BANK_ID = 57
SANTANDER_BANK_NAME = "SANTANDER"
SANTANDER_BIC = "BSCHESMMXXX"

SOURCE_JOURNAL_ID = 88
SOURCE_JOURNAL_NAME = "CRÉDITO SANTANDER ESPAÑOL - 17 3453"
TARGET_JOURNAL_ID = 37
TARGET_JOURNAL_NAME = "SANTANDER - 08 9356"

MODE_CONFIRMING_ID = 14
MODE_CONFIRMING_NAME = "Pago Pro - Confirming Credito Santander"
MODE_CONFIRMING_OLD_METHOD_ID = 17
CONFIRMING_AEF_METHOD_ID = 19
CONFIRMING_AEF_CODE = "confirming_aef"

MODE_TRANSFER_ID = 9
MODE_TRANSFER_NAME = "Cobro Cli - Transferencia Credito Santander"
MANUAL_INBOUND_METHOD_ID = 1
MANUAL_CODE = "manual"
INBOUND = "inbound"
OUTBOUND = "outbound"

BANK_ACCOUNT_FIELDS = [
    "id", "acc_number", "bank_id", "partner_id", "company_id",
]
BANK_FIELDS = ["id", "name", "bic", "active"]
MODE_FIELDS = [
    "id", "name", "active", "payment_type", "payment_method_id",
    "fixed_journal_id", "bank_account_link", "note", "payment_order_ok",
    "aef_confirming_contract", "aef_confirming_modality", "aef_confirming_type",
]
METHOD_FIELDS = ["id", "name", "code", "payment_type", "active"]
JOURNAL_FIELDS = [
    "id", "name", "type", "active", "company_id", "bank_account_id",
    "inbound_payment_method_line_ids", "outbound_payment_method_line_ids",
]
LINE_FIELDS = ["id", "journal_id", "payment_method_id", "payment_type"]


def log(message):
    print(message, flush=True)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description=(
            "Corrige la cuenta Popular->Santander y los modos 14 y 9 "
            "(diario 37 y Confirming AEF)."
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
            BANK_ACCOUNT_MODEL,
            ["acc_number", "bank_id", "partner_id", "company_id"],
            "Revisa el modelo res.partner.bank.",
        ),
        (
            BANK_MODEL,
            ["name", "bic", "active"],
            "Revisa el modelo res.bank.",
        ),
        (
            MODE_MODEL,
            ["name", "active", "payment_type", "payment_method_id",
             "fixed_journal_id", "bank_account_link", "note", "payment_order_ok",
             "aef_confirming_contract", "aef_confirming_modality",
             "aef_confirming_type"],
            "Falta account_payment_mode o l10n_es_payment_order_confirming_aef.",
        ),
        (
            METHOD_MODEL,
            ["name", "code", "payment_type", "active"],
            "Falta el modelo account.payment.method.",
        ),
        (
            JOURNAL_MODEL,
            ["name", "type", "active", "company_id", "bank_account_id",
             "inbound_payment_method_line_ids", "outbound_payment_method_line_ids"],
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


def method_line_ids(client, journals):
    """Devuelve {(journal_id, direction): set(payment_method_id)}."""
    line_ids = []
    for journal in journals:
        line_ids.extend(journal.get("inbound_payment_method_line_ids") or [])
        line_ids.extend(journal.get("outbound_payment_method_line_ids") or [])
    result = {}
    if not line_ids:
        return result
    lines = client.read(LINE_MODEL, sorted(set(line_ids)), fields=LINE_FIELDS)
    for line in lines:
        key = (line["journal_id"][0], line["payment_type"])
        result.setdefault(key, set())
        if line.get("payment_method_id"):
            result[key].add(line["payment_method_id"][0])
    return result


def build_plan(client):
    actions = []
    warnings = []
    errors = []

    banks = {
        row["id"]: row
        for row in client.read(
            BANK_MODEL, [SANTANDER_BANK_ID], fields=BANK_FIELDS
        )
    }
    target_bank = banks.get(SANTANDER_BANK_ID)
    if not target_bank:
        errors.append("No existe el banco {} (SANTANDER).".format(SANTANDER_BANK_ID))
    else:
        if target_bank["name"] != SANTANDER_BANK_NAME:
            errors.append(
                "El banco {} se llama {!r}, no {!r}.".format(
                    SANTANDER_BANK_ID, target_bank["name"], SANTANDER_BANK_NAME
                )
            )
        if target_bank["bic"] != SANTANDER_BIC:
            errors.append(
                "El banco {} tiene BIC {!r}, no {!r}.".format(
                    SANTANDER_BANK_ID, target_bank["bic"], SANTANDER_BIC
                )
            )
        if not target_bank["active"]:
            errors.append("El banco {} está archivado.".format(SANTANDER_BANK_ID))

    account_rows = client.read(
        BANK_ACCOUNT_MODEL, [BANK_ACCOUNT_ID], fields=BANK_ACCOUNT_FIELDS
    )
    if not account_rows:
        errors.append("No existe la cuenta bancaria {}.".format(BANK_ACCOUNT_ID))
        account = None
    else:
        account = account_rows[0]
        if account["acc_number"] != BANK_ACCOUNT_IBAN:
            errors.append(
                "La cuenta {} tiene IBAN {!r}, no {!r}; no se toca.".format(
                    BANK_ACCOUNT_ID, account["acc_number"], BANK_ACCOUNT_IBAN
                )
            )
        current_bank = account.get("bank_id")
        if not current_bank:
            errors.append("La cuenta {} no tiene banco.".format(BANK_ACCOUNT_ID))
        elif current_bank[0] == POPULAR_BANK_ID:
            actions.append(
                {
                    "model": BANK_ACCOUNT_MODEL,
                    "id": BANK_ACCOUNT_ID,
                    "label": "cuenta {} ({})".format(BANK_ACCOUNT_ID, current_bank[1]),
                    "changes": {"bank_id": SANTANDER_BANK_ID},
                    "details": [
                        "banco {} -> {} (IBAN sin cambios)".format(
                            POPULAR_BANK_ID, SANTANDER_BANK_ID
                        )
                    ],
                }
            )
        elif current_bank[0] != SANTANDER_BANK_ID:
            errors.append(
                "La cuenta {} apunta al banco {} ({!r}); se esperaba {} o {}.".format(
                    BANK_ACCOUNT_ID, current_bank[0], current_bank[1],
                    POPULAR_BANK_ID, SANTANDER_BANK_ID,
                )
            )

    journals = {
        row["id"]: row
        for row in client.read(
            JOURNAL_MODEL,
            [SOURCE_JOURNAL_ID, TARGET_JOURNAL_ID],
            fields=JOURNAL_FIELDS,
        )
    }
    source_journal = journals.get(SOURCE_JOURNAL_ID)
    target_journal = journals.get(TARGET_JOURNAL_ID)
    for journal_id, expected_name in (
        (SOURCE_JOURNAL_ID, SOURCE_JOURNAL_NAME),
        (TARGET_JOURNAL_ID, TARGET_JOURNAL_NAME),
    ):
        journal = journals.get(journal_id)
        if not journal:
            errors.append("No existe el diario {}.".format(journal_id))
            continue
        if journal["name"] != expected_name:
            errors.append(
                "El diario {} se llama {!r}, no {!r}.".format(
                    journal_id, journal["name"], expected_name
                )
            )
        if not journal["active"]:
            errors.append("El diario {} está archivado.".format(journal_id))
        if journal["type"] != "bank":
            errors.append(
                "El diario {} es de tipo {}, no banco.".format(
                    journal_id, journal["type"]
                )
            )
    if source_journal and source_journal.get("bank_account_id"):
        if source_journal["bank_account_id"][0] != BANK_ACCOUNT_ID:
            errors.append(
                "El diario {} usa la cuenta {}, no la {}.".format(
                    SOURCE_JOURNAL_ID,
                    source_journal["bank_account_id"][0],
                    BANK_ACCOUNT_ID,
                )
            )
    elif source_journal:
        errors.append("El diario {} no tiene cuenta bancaria.".format(SOURCE_JOURNAL_ID))

    methods = {
        row["id"]: row
        for row in client.read(
            METHOD_MODEL,
            [CONFIRMING_AEF_METHOD_ID, MANUAL_INBOUND_METHOD_ID],
            fields=METHOD_FIELDS,
        )
    }
    aef_method = methods.get(CONFIRMING_AEF_METHOD_ID)
    if not aef_method:
        errors.append(
            "No existe el método {} Confirming AEF.".format(CONFIRMING_AEF_METHOD_ID)
        )
    else:
        if (
            aef_method["code"] != CONFIRMING_AEF_CODE
            or aef_method["payment_type"] != OUTBOUND
            or not aef_method["active"]
        ):
            errors.append(
                "El método {} no es Confirming AEF activo: {} / {} / activo={}.".format(
                    CONFIRMING_AEF_METHOD_ID, aef_method["code"],
                    aef_method["payment_type"], aef_method["active"],
                )
            )
    manual_method = methods.get(MANUAL_INBOUND_METHOD_ID)
    if not manual_method:
        errors.append(
            "No existe el método {} Manual inbound.".format(MANUAL_INBOUND_METHOD_ID)
        )
    else:
        if (
            manual_method["code"] != MANUAL_CODE
            or manual_method["payment_type"] != INBOUND
            or not manual_method["active"]
        ):
            errors.append(
                "El método {} no es Manual inbound activo: {} / {} / activo={}.".format(
                    MANUAL_INBOUND_METHOD_ID, manual_method["code"],
                    manual_method["payment_type"], manual_method["active"],
                )
            )

    journal_lines = method_line_ids(
        client, list(journals.values())
    )
    if target_journal:
        if CONFIRMING_AEF_METHOD_ID not in journal_lines.get(
            (TARGET_JOURNAL_ID, OUTBOUND), set()
        ):
            errors.append(
                "El diario {} ({}) no tiene habilitado Confirming AEF en pagos "
                "salientes.".format(TARGET_JOURNAL_ID, target_journal["name"])
            )
        if MANUAL_INBOUND_METHOD_ID not in journal_lines.get(
            (TARGET_JOURNAL_ID, INBOUND), set()
        ):
            errors.append(
                "El diario {} ({}) no tiene habilitado Manual Payment en pagos "
                "entrantes.".format(TARGET_JOURNAL_ID, target_journal["name"])
            )

    modes = {
        row["id"]: row
        for row in client.read(
            MODE_MODEL, [MODE_CONFIRMING_ID, MODE_TRANSFER_ID], fields=MODE_FIELDS
        )
    }

    confirming = modes.get(MODE_CONFIRMING_ID)
    if not confirming:
        errors.append("No existe el modo {}.".format(MODE_CONFIRMING_ID))
    else:
        if confirming["name"] != MODE_CONFIRMING_NAME:
            errors.append(
                "El modo {} se llama {!r}, no {!r}.".format(
                    MODE_CONFIRMING_ID, confirming["name"], MODE_CONFIRMING_NAME
                )
            )
        if not confirming["active"]:
            errors.append("El modo {} está archivado.".format(MODE_CONFIRMING_ID))
        if confirming["payment_type"] != OUTBOUND:
            errors.append(
                "El modo {} no es outbound.".format(MODE_CONFIRMING_ID)
            )
        if confirming["bank_account_link"] != "fixed":
            errors.append(
                "El modo {} no tiene banco fijo.".format(MODE_CONFIRMING_ID)
            )
        current_journal_id = (
            confirming["fixed_journal_id"][0]
            if confirming.get("fixed_journal_id")
            else None
        )
        current_method_id = (
            confirming["payment_method_id"][0]
            if confirming.get("payment_method_id")
            else None
        )
        if current_journal_id not in (SOURCE_JOURNAL_ID, TARGET_JOURNAL_ID):
            errors.append(
                "El modo {} apunta al diario {}; se esperaba {} o {}.".format(
                    MODE_CONFIRMING_ID, current_journal_id,
                    SOURCE_JOURNAL_ID, TARGET_JOURNAL_ID,
                )
            )
        if current_method_id not in (
            MODE_CONFIRMING_OLD_METHOD_ID, CONFIRMING_AEF_METHOD_ID
        ):
            errors.append(
                "El modo {} usa el método {}; se esperaba {} o {}.".format(
                    MODE_CONFIRMING_ID, current_method_id,
                    MODE_CONFIRMING_OLD_METHOD_ID, CONFIRMING_AEF_METHOD_ID,
                )
            )
        changes = {}
        details = []
        if current_journal_id != TARGET_JOURNAL_ID:
            changes["fixed_journal_id"] = TARGET_JOURNAL_ID
            details.append(
                "diario {} -> {}".format(current_journal_id, TARGET_JOURNAL_ID)
            )
        if current_method_id != CONFIRMING_AEF_METHOD_ID:
            changes["payment_method_id"] = CONFIRMING_AEF_METHOD_ID
            details.append(
                "método {} -> {} (Confirming AEF)".format(
                    current_method_id, CONFIRMING_AEF_METHOD_ID
                )
            )
        if changes:
            actions.append(
                {
                    "model": MODE_MODEL,
                    "id": MODE_CONFIRMING_ID,
                    "label": "modo {} ({!r})".format(
                        MODE_CONFIRMING_ID, confirming["name"]
                    ),
                    "changes": changes,
                    "details": details,
                }
            )
        if not confirming.get("aef_confirming_contract"):
            warnings.append(
                "El modo {} queda con Confirming AEF pero sin contrato AEF "
                "(`aef_confirming_contract`); hay que informarlo con los datos "
                "de Santander antes de generar ficheros.".format(MODE_CONFIRMING_ID)
            )
        if not confirming.get("aef_confirming_modality"):
            warnings.append(
                "El modo {} no tiene modalidad AEF (`aef_confirming_modality`); "
                "es opcional, pero conviene consultarla con el banco.".format(
                    MODE_CONFIRMING_ID
                )
            )
        if not confirming.get("payment_order_ok"):
            warnings.append(
                "El modo {} tiene payment_order_ok=False; no aparecerá en "
                "órdenes de pago.".format(MODE_CONFIRMING_ID)
            )

    transfer = modes.get(MODE_TRANSFER_ID)
    if not transfer:
        errors.append("No existe el modo {}.".format(MODE_TRANSFER_ID))
    else:
        if transfer["name"] != MODE_TRANSFER_NAME:
            errors.append(
                "El modo {} se llama {!r}, no {!r}.".format(
                    MODE_TRANSFER_ID, transfer["name"], MODE_TRANSFER_NAME
                )
            )
        if not transfer["active"]:
            errors.append("El modo {} está archivado.".format(MODE_TRANSFER_ID))
        if transfer["payment_type"] != INBOUND:
            errors.append("El modo {} no es inbound.".format(MODE_TRANSFER_ID))
        if transfer["bank_account_link"] != "fixed":
            errors.append("El modo {} no tiene banco fijo.".format(MODE_TRANSFER_ID))
        current_method_id = (
            transfer["payment_method_id"][0]
            if transfer.get("payment_method_id")
            else None
        )
        if current_method_id != MANUAL_INBOUND_METHOD_ID:
            errors.append(
                "El modo {} usa el método {}, no el manual inbound {}.".format(
                    MODE_TRANSFER_ID, current_method_id, MANUAL_INBOUND_METHOD_ID
                )
            )
        current_journal_id = (
            transfer["fixed_journal_id"][0]
            if transfer.get("fixed_journal_id")
            else None
        )
        if current_journal_id not in (SOURCE_JOURNAL_ID, TARGET_JOURNAL_ID):
            errors.append(
                "El modo {} apunta al diario {}; se esperaba {} o {}.".format(
                    MODE_TRANSFER_ID, current_journal_id,
                    SOURCE_JOURNAL_ID, TARGET_JOURNAL_ID,
                )
            )
        changes = {}
        details = []
        if current_journal_id != TARGET_JOURNAL_ID:
            changes["fixed_journal_id"] = TARGET_JOURNAL_ID
            details.append(
                "diario {} -> {}".format(current_journal_id, TARGET_JOURNAL_ID)
            )
        if (transfer.get("note") or "").strip():
            changes["note"] = False
            details.append("nota -> vacía")
        if changes:
            actions.append(
                {
                    "model": MODE_MODEL,
                    "id": MODE_TRANSFER_ID,
                    "label": "modo {} ({!r})".format(
                        MODE_TRANSFER_ID, transfer["name"]
                    ),
                    "changes": changes,
                    "details": details,
                }
            )

    return actions, warnings, errors


def print_plan(actions, write):
    log("  {:<58} {}".format("objeto", "acción"))
    log("  " + "-" * 108)
    for action in actions:
        log(
            "  {:<58} {}".format(
                action["label"][:58],
                ("CAMBIAR: " if write else "cambiaría: ")
                + "; ".join(action["details"]),
            )
        )


def verify(client):
    wrong = []
    account_rows = client.read(
        BANK_ACCOUNT_MODEL, [BANK_ACCOUNT_ID], fields=BANK_ACCOUNT_FIELDS
    )
    if not account_rows:
        wrong.append("cuenta {} no existe".format(BANK_ACCOUNT_ID))
    else:
        account = account_rows[0]
        if account["acc_number"] != BANK_ACCOUNT_IBAN:
            wrong.append("cuenta {} con IBAN inesperado".format(BANK_ACCOUNT_ID))
        if not account.get("bank_id") or account["bank_id"][0] != SANTANDER_BANK_ID:
            wrong.append(
                "cuenta {} sigue en banco {}".format(
                    BANK_ACCOUNT_ID, account.get("bank_id")
                )
            )
    modes = {
        row["id"]: row
        for row in client.read(
            MODE_MODEL, [MODE_CONFIRMING_ID, MODE_TRANSFER_ID], fields=MODE_FIELDS
        )
    }
    confirming = modes.get(MODE_CONFIRMING_ID)
    if not confirming:
        wrong.append("modo {} no existe".format(MODE_CONFIRMING_ID))
    else:
        if not confirming.get("fixed_journal_id") or \
                confirming["fixed_journal_id"][0] != TARGET_JOURNAL_ID:
            wrong.append(
                "modo {} no apunta al diario {}".format(
                    MODE_CONFIRMING_ID, TARGET_JOURNAL_ID
                )
            )
        if not confirming.get("payment_method_id") or \
                confirming["payment_method_id"][0] != CONFIRMING_AEF_METHOD_ID:
            wrong.append(
                "modo {} no usa Confirming AEF".format(MODE_CONFIRMING_ID)
            )
    transfer = modes.get(MODE_TRANSFER_ID)
    if not transfer:
        wrong.append("modo {} no existe".format(MODE_TRANSFER_ID))
    else:
        if not transfer.get("fixed_journal_id") or \
                transfer["fixed_journal_id"][0] != TARGET_JOURNAL_ID:
            wrong.append(
                "modo {} no apunta al diario {}".format(
                    MODE_TRANSFER_ID, TARGET_JOURNAL_ID
                )
            )
        if (transfer.get("note") or "").strip():
            wrong.append("modo {} conserva nota".format(MODE_TRANSFER_ID))
    return wrong


def run(argv=None):
    args = parse_args(argv)
    client = make_client(load_config(args.config))
    log("Destino: {}".format(client.url))
    log("Base:    {}".format(client.db))
    log("Modo:    {}".format("ESCRITURA" if args.write else "SIMULACIÓN (sin --write no se escribe nada)"))

    check_fields(client)
    actions, warnings, errors = build_plan(client)
    if errors:
        log("No se puede continuar:")
        for error in errors:
            log("  - {}".format(error))
        return 1
    if not actions:
        log("Nada que hacer: la cuenta y los modos ya están en el estado esperado.")
    else:
        print_plan(actions, args.write)
        log("")
        log("Cambios pendientes: {}".format(len(actions)))

    if warnings:
        log("")
        for warning in warnings:
            log("AVISO: {}".format(warning))

    if not actions:
        return 0
    if not args.write:
        log("Simulación: repite con --write para aplicar los cambios.")
        return 0

    log("")
    log("Escribiendo cambios...")
    errors = []
    for action in actions:
        try:
            client.write(action["model"], [action["id"]], action["changes"])
        except xmlrpc.client.Fault as exc:
            message = (exc.faultString or "").strip().splitlines()[-1]
            errors.append((action, message))
            log("  FALLA {}: {}".format(action["label"], message))
        else:
            log("  ACTUALIZADO {}: {}".format(action["label"], "; ".join(action["details"])))

    wrong = verify(client)
    log("")
    log("Comprobación tras escribir:")
    log("  errores:                 {}".format(len(errors)))
    log("  comprobaciones fallidas: {}".format(len(wrong)))
    for item in wrong:
        log("    {}".format(item))
    return 1 if (errors or wrong) else 0


if __name__ == "__main__":
    sys.exit(run())

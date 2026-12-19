#!/usr/bin/env python3
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Corrige dirección y órdenes de pago de los modos «Cobro Cli».

Los modos cuyo nombre empieza por «Cobro Cli» son cobros a clientes y deben
ser entrantes (payment_type=inbound). La migración de SIGI los dejó con el
método [manual] Manual Payment (outbound) (payment_type=outbound) porque en
Odoo 8 eran «Manual Bank Transfer» con sale_ok; al pasar a Odoo 18 el tipo de
pago se deriva del método y quedaron del lado de proveedores.

Además, el campo `payment_order_ok` («Seleccionable en órdenes de pago») está
a True en todos los modos heredados. La vista de `account.payment.order`
muestra los modos con `payment_order_ok=True` y `payment_type` igual al de la
orden, así que tras corregir la dirección aparecerían todos los «Cobro Cli»
en las órdenes de cobro. Solo deben ser seleccionables los giros de
domiciliación SEPA:

- Método [manual] Manual Payment (inbound): `payment_order_ok=False`.
- Método [sepa_direct_debit] SEPA Direct Debit v02: `payment_order_ok=True`.
- Un modo «Cobro Cli» outbound con manual outbound se pasa a manual inbound y
  con `payment_order_ok=False`.

Incluye los archivados: siguen asignados a documentos históricos y deben ser
coherentes si se consultan o reactivan. No toca los «Pago Pro». Antes de
escribir valida los métodos y, cuando toca cambiar de dirección, que el diario
tenga habilitado el método manual inbound (la restricción de
account_payment_mode lo exige). Simula por defecto.

    # simulación
    python3 migracion_pharmadus_8_18/scripts/fix_cobro_cli_direction.py \
      --config migracion_pharmadus_8_18/config.json.comunitea

    # escritura
    python3 migracion_pharmadus_8_18/scripts/fix_cobro_cli_direction.py \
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
METHOD_MODEL = "account.payment.method"
JOURNAL_MODEL = "account.journal"
LINE_MODEL = "account.payment.method.line"

NAME_PREFIX = "Cobro Cli"
MANUAL_CODE = "manual"
SEPA_DIRECT_DEBIT_CODE = "sepa_direct_debit"
INBOUND = "inbound"
OUTBOUND = "outbound"

MODE_FIELDS = [
    "id", "name", "active", "payment_type", "payment_method_id",
    "payment_order_ok", "bank_account_link", "fixed_journal_id",
    "variable_journal_ids", "company_id",
]
METHOD_FIELDS = ["id", "name", "code", "payment_type", "active"]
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
            "Corrige los modos «Cobro Cli»: dirección a inbound y "
            "payment_order_ok (False para manuales, True para giros SEPA)."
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
             "payment_order_ok", "bank_account_link", "fixed_journal_id",
             "variable_journal_ids", "company_id"],
            "Falta el módulo account_payment_mode o account_payment_order.",
        ),
        (
            METHOD_MODEL,
            ["name", "code", "payment_type", "active"],
            "Falta el modelo account.payment.method.",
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


def resolve_manual_method(client, payment_type):
    rows = client.search_read(
        METHOD_MODEL,
        [("code", "=", MANUAL_CODE), ("payment_type", "=", payment_type)],
        fields=METHOD_FIELDS,
        context={"active_test": False},
    )
    if len(rows) != 1:
        ids = ", ".join(str(row["id"]) for row in rows) or "ninguno"
        raise SystemExit(
            "No se pudo identificar unívocamente el método manual {} "
            "(candidatos: {}).".format(payment_type, ids)
        )
    method = rows[0]
    if not method["active"]:
        raise SystemExit(
            "El método manual {} ({}) está archivado.".format(payment_type, method["id"])
        )
    return method


def read_cobro_modes(client):
    return client.search_read(
        MODE_MODEL,
        [("name", "like", NAME_PREFIX + "%")],
        fields=MODE_FIELDS,
        context={"active_test": False},
        order="id",
    )


def read_method_map(client, modes):
    ids = sorted(
        {
            mode["payment_method_id"][0]
            for mode in modes
            if mode.get("payment_method_id")
        }
    )
    if not ids:
        return {}
    rows = client.read(METHOD_MODEL, ids, fields=METHOD_FIELDS)
    return {row["id"]: row for row in rows}


def inbound_method_ids_by_journal(client, journals):
    """Devuelve {journal_id: {payment_method_id, ...}} con las líneas entrantes."""
    line_ids = []
    for journal in journals:
        line_ids.extend(journal.get("inbound_payment_method_line_ids") or [])
    result = {}
    if not line_ids:
        return result
    lines = client.read(LINE_MODEL, line_ids, fields=LINE_FIELDS)
    for line in lines:
        journal_id = line["journal_id"][0]
        result.setdefault(journal_id, set())
        if line.get("payment_method_id"):
            result[journal_id].add(line["payment_method_id"][0])
    return result


def validate_manual_journals(mode, target_method, journal_map, enabled):
    errors = []
    link = mode.get("bank_account_link")
    if link == "fixed":
        fixed = mode.get("fixed_journal_id")
        journal_ids = [fixed[0]] if fixed else []
    elif link == "variable":
        journal_ids = list(mode.get("variable_journal_ids") or [])
    else:
        return [
            "Modo {} ({!r}) con bank_account_link inesperado: {}.".format(
                mode["id"], mode["name"], link
            )
        ]
    if not journal_ids:
        return [
            "Modo {} ({!r}) sin diario fijo/variable.".format(
                mode["id"], mode["name"]
            )
        ]
    for journal_id in journal_ids:
        journal = journal_map.get(journal_id)
        if not journal:
            errors.append(
                "Modo {} ({!r}): no existe el diario {}.".format(
                    mode["id"], mode["name"], journal_id
                )
            )
            continue
        if mode["company_id"] != journal["company_id"]:
            errors.append(
                "Modo {} ({!r}): el diario {} es de otra compañía.".format(
                    mode["id"], mode["name"], journal_id
                )
            )
        if target_method["id"] not in enabled.get(journal_id, set()):
            errors.append(
                "Modo {} ({!r}): el diario {} ({!r}) no tiene habilitado el "
                "método manual inbound {}.".format(
                    mode["id"], mode["name"], journal_id, journal["name"],
                    target_method["id"],
                )
            )
    return errors


def build_plan(client, modes, source_method, target_method):
    """Valida y devuelve (pending, already, errors)."""
    pending = []
    already = []
    errors = []
    method_map = read_method_map(client, modes)

    # Los diarios solo hacen falta para los modos que cambian de dirección.
    journal_ids = set()
    for mode in modes:
        if mode["payment_type"] != OUTBOUND:
            continue
        if mode.get("fixed_journal_id"):
            journal_ids.add(mode["fixed_journal_id"][0])
        journal_ids.update(mode.get("variable_journal_ids") or [])
    journals = []
    if journal_ids:
        journals = client.read(JOURNAL_MODEL, sorted(journal_ids), fields=JOURNAL_FIELDS)
    journal_map = {journal["id"]: journal for journal in journals}
    enabled = inbound_method_ids_by_journal(client, journals)

    for mode in modes:
        method = method_map.get(
            mode["payment_method_id"][0] if mode.get("payment_method_id") else None
        )
        if not method:
            errors.append(
                "Modo {} ({!r}): no se pudo leer el método {}.".format(
                    mode["id"], mode["name"], mode.get("payment_method_id")
                )
            )
            continue

        if mode["payment_type"] == OUTBOUND:
            if mode["payment_method_id"][0] != source_method["id"]:
                errors.append(
                    "Modo {} ({!r}) en outbound usa {!r}, no el método manual "
                    "outbound {}.".format(
                        mode["id"], mode["name"], mode["payment_method_id"][1],
                        source_method["id"],
                    )
                )
                continue
            journal_errors = validate_manual_journals(
                mode, target_method, journal_map, enabled
            )
            if journal_errors:
                errors.extend(journal_errors)
                continue
            pending.append(
                {
                    "mode": mode,
                    "changes": {
                        "payment_method_id": target_method["id"],
                        "payment_order_ok": False,
                    },
                    "labels": [
                        "método -> manual inbound",
                        "payment_order_ok -> False",
                    ],
                }
            )
            continue

        if mode["payment_type"] != INBOUND:
            errors.append(
                "Modo {} ({!r}) con payment_type inesperado: {}.".format(
                    mode["id"], mode["name"], mode["payment_type"]
                )
            )
            continue

        if method["code"] == MANUAL_CODE:
            if mode["payment_order_ok"]:
                pending.append(
                    {
                        "mode": mode,
                        "changes": {"payment_order_ok": False},
                        "labels": ["payment_order_ok -> False"],
                    }
                )
            else:
                already.append(mode)
        elif method["code"] == SEPA_DIRECT_DEBIT_CODE:
            if not mode["payment_order_ok"]:
                pending.append(
                    {
                        "mode": mode,
                        "changes": {"payment_order_ok": True},
                        "labels": ["payment_order_ok -> True"],
                    }
                )
            else:
                already.append(mode)
        else:
            errors.append(
                "Modo {} ({!r}) entrante con método inesperado: {} ({}).".format(
                    mode["id"], mode["name"], method["code"], method["id"]
                )
            )

    return pending, already, errors


def print_plan(pending, already, write):
    log(
        "  {:>4}  {:<7} {:<44} {:<10} {}".format(
            "id", "activo", "nombre", "order_ok", "acción"
        )
    )
    log("  " + "-" * 96)
    for plan in pending:
        mode = plan["mode"]
        log(
            "  {:>4}  {:<7} {:<44} {:<10} {}".format(
                mode["id"],
                "si" if mode["active"] else "no",
                mode["name"][:44],
                "si" if mode["payment_order_ok"] else "no",
                ("CAMBIAR: " if write else "cambiaría: ") + "; ".join(plan["labels"]),
            )
        )
    if already:
        log(
            "  ({} modos ya son entrantes y tienen payment_order_ok correcto; "
            "no se tocan)".format(len(already))
        )


def verify_modes(modes_after, method_map):
    wrong = []
    for mode in modes_after:
        method = method_map.get(
            mode["payment_method_id"][0] if mode.get("payment_method_id") else None
        )
        if not method or mode["payment_type"] != INBOUND:
            wrong.append((mode, method))
            continue
        if method["code"] == MANUAL_CODE and mode["payment_order_ok"]:
            wrong.append((mode, method))
        elif method["code"] == SEPA_DIRECT_DEBIT_CODE and not mode["payment_order_ok"]:
            wrong.append((mode, method))
        elif method["code"] not in (MANUAL_CODE, SEPA_DIRECT_DEBIT_CODE):
            wrong.append((mode, method))
    return wrong


def run(argv=None):
    args = parse_args(argv)
    client = make_client(load_config(args.config))
    log("Destino: {}".format(client.url))
    log("Base:    {}".format(client.db))
    log("Modo:    {}".format("ESCRITURA" if args.write else "SIMULACIÓN (sin --write no se escribe nada)"))

    check_fields(client)
    source_method = resolve_manual_method(client, OUTBOUND)
    target_method = resolve_manual_method(client, INBOUND)
    log(
        "Método manual outbound: {} | {} | {}".format(
            source_method["id"], source_method["name"], source_method["code"]
        )
    )
    log(
        "Método manual inbound:  {} | {} | {}".format(
            target_method["id"], target_method["name"], target_method["code"]
        )
    )
    log("Órdenes de pago: manual inbound -> payment_order_ok=False; SEPA DD -> payment_order_ok=True")

    modes = read_cobro_modes(client)
    if not modes:
        log("No hay modos de pago que empiecen por {!r}.".format(NAME_PREFIX))
        return 0
    pending, already, errors = build_plan(
        client, modes, source_method, target_method
    )
    log("")
    log(
        "Modos {!r}: {} ({} activos, {} archivados); {} ya correctos, {} con cambios.".format(
            NAME_PREFIX,
            len(modes),
            sum(1 for mode in modes if mode["active"]),
            sum(1 for mode in modes if not mode["active"]),
            len(already),
            len(pending),
        )
    )
    if errors:
        log("No se puede continuar:")
        for error in errors:
            log("  - {}".format(error))
        return 1
    if not pending:
        log(
            "Nada que hacer: todos los modos del ámbito ya son entrantes y "
            "tienen payment_order_ok correcto."
        )
        return 0

    print_plan(pending, already, args.write)
    log("")
    if not args.write:
        log("Simulación: repite con --write para cambiar {} modos.".format(len(pending)))
        return 0

    log("Actualizando {} modos...".format(len(pending)))
    errors = []
    for plan in pending:
        mode = plan["mode"]
        try:
            client.write(MODE_MODEL, [mode["id"]], plan["changes"])
        except xmlrpc.client.Fault as exc:
            message = (exc.faultString or "").strip().splitlines()[-1]
            errors.append((mode["id"], message))
            log("  FALLA modo {}: {}".format(mode["id"], message))
        else:
            log(
                "  ACTUALIZADO modo {} ({}): {}".format(
                    mode["id"], mode["name"], "; ".join(plan["labels"])
                )
            )

    modes_after = read_cobro_modes(client)
    wrong = verify_modes(modes_after, read_method_map(client, modes_after))
    log("")
    log("Comprobación tras escribir:")
    log("  errores:                 {}".format(len(errors)))
    log("  modos fuera del destino: {}".format(len(wrong)))
    for mode, method in wrong:
        log(
            "    modo {} ({!r}) payment_type={} order_ok={} metodo={}".format(
                mode["id"], mode["name"], mode["payment_type"],
                mode["payment_order_ok"], method["code"] if method else None,
            )
        )
    return 1 if (errors or wrong) else 0


if __name__ == "__main__":
    sys.exit(run())

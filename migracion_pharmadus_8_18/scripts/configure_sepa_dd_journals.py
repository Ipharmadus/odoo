#!/usr/bin/env python3
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Habilita el adeudo directo SEPA v02 como método de pago de varios diarios.

Añade a cada diario de JOURNAL_NAMES la línea de método de pago entrante
(`account.payment.method.line`) que falta para que acepte el método
`account_banking_sepa_direct_debit.sepa_direct_debit` (v02, pain.008.001.02).
En español ese método se muestra como «Adeudo directo SEPA para clientes»;
no se busca por el nombre porque hay duplicados v03/v04 con el mismo código
`sepa_direct_debit` y porque la traducción española no incluye «v02».

No toca el origen: solo escribe en la base de destino del fichero de
configuración, así que sirve igual para devel (`config.json`) que para
Comunitea (`config.json.comunitea`, PRODUCCIÓN).

Por defecto solo simula. Es idempotente: si el diario ya tiene línea con ese
método no la duplica. Al crear la línea copia la cuenta de pagos pendientes
(`payment_account_id`) de la línea manual entrante del propio diario. Después
relee la base para comprobar que el método queda habilitado y avisa (sin
fallar) de los modos de pago activos que usan este método con un diario fijo
que no lo acepta.

    # simulación
    python3 migracion_pharmadus_8_18/scripts/configure_sepa_dd_journals.py \
      --config migracion_pharmadus_8_18/config.json.comunitea

    # escritura
    python3 migracion_pharmadus_8_18/scripts/configure_sepa_dd_journals.py \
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

METHOD_XMLID = ("account_banking_sepa_direct_debit", "sepa_direct_debit")
METHOD_MODEL = "account.payment.method"
LINE_MODEL = "account.payment.method.line"
MODE_MODEL = "account.payment.mode"
JOURNAL_MODEL = "account.journal"

METHOD_CODE = "sepa_direct_debit"
METHOD_TYPE = "inbound"
PAIN_VERSION = "pain.008.001.02"

JOURNAL_NAMES = (
    "CREDITO ABANCA - 02 0104",
    "CREDITO CAJAMAR - 80 0474",
    "BANKINTER - 03 5816",
    "SANTANDER - 08 9356",
)

METHOD_FIELDS = ["id", "name", "code", "payment_type", "active", "pain_version"]
LINE_FIELDS = [
    "id", "journal_id", "name", "payment_method_id", "payment_type",
    "payment_account_id", "sequence",
]
JOURNAL_FIELDS = [
    "id", "name", "type", "active", "company_id", "bank_account_id",
    "available_payment_method_ids", "inbound_payment_method_line_ids",
]


def log(message):
    print(message, flush=True)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description=(
            "Añade el método de pago SEPA Direct Debit v02 (entrante) a los "
            "diarios indicados en JOURNAL_NAMES."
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
    """Comprueba modelos/campos antes de escribir nada."""
    specs = (
        (
            METHOD_MODEL,
            ["code", "payment_type", "pain_version", "active", "name"],
            "Falta el módulo account_banking_sepa_direct_debit.",
        ),
        (
            LINE_MODEL,
            ["journal_id", "payment_method_id", "payment_type", "payment_account_id"],
            "Falta el módulo account_payment_mode.",
        ),
        (
            MODE_MODEL,
            ["payment_method_id", "payment_type", "active", "bank_account_link",
             "fixed_journal_id", "name"],
            "Falta el módulo account_payment_mode.",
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


def resolve_method(client):
    """Localiza el método por XML ID y, si no, por código/tipo/versión PAIN."""
    data = client.search_read(
        "ir.model.data",
        [
            ("module", "=", METHOD_XMLID[0]),
            ("name", "=", METHOD_XMLID[1]),
            ("model", "=", METHOD_MODEL),
        ],
        ["res_id"],
        limit=1,
    )
    candidates = []
    if data:
        candidates = client.read(METHOD_MODEL, [data[0]["res_id"]], fields=METHOD_FIELDS)
    if not candidates:
        candidates = client.search_read(
            METHOD_MODEL,
            [
                ("code", "=", METHOD_CODE),
                ("payment_type", "=", METHOD_TYPE),
                ("pain_version", "=", PAIN_VERSION),
            ],
            fields=METHOD_FIELDS,
            context={"active_test": False},
        )
    if len(candidates) != 1:
        ids = ", ".join(str(row["id"]) for row in candidates) or "ninguno"
        raise SystemExit(
            "No se pudo identificar unívocamente el método SEPA DD v02 "
            "({}/{}/{}). Candidatos: {}.".format(
                METHOD_CODE, METHOD_TYPE, PAIN_VERSION, ids
            )
        )
    method = candidates[0]
    if method["code"] != METHOD_CODE or method["payment_type"] != METHOD_TYPE:
        raise SystemExit(
            "El método {} no es {}/{}. Es {}/{}.".format(
                method["id"], METHOD_CODE, METHOD_TYPE,
                method["code"], method["payment_type"],
            )
        )
    if method.get("pain_version") != PAIN_VERSION:
        raise SystemExit(
            "El método {} usa la versión PAIN {}, no {}.".format(
                method["id"], method.get("pain_version"), PAIN_VERSION
            )
        )
    if not method["active"]:
        raise SystemExit(
            "El método {} está archivado; actívalo antes de configurarlo.".format(
                method["id"]
            )
        )
    return method


def read_journals(client, method):
    """Lee los diarios por nombre exacto y valida lo necesario antes de crear."""
    journals = []
    errors = []
    for name in JOURNAL_NAMES:
        rows = client.search_read(
            JOURNAL_MODEL,
            [("name", "=", name)],
            fields=JOURNAL_FIELDS,
            context={"active_test": False},
        )
        if not rows:
            errors.append("No existe el diario {!r}.".format(name))
            continue
        if len(rows) > 1:
            detail = ", ".join(
                "{} ({})".format(
                    row["id"],
                    row["company_id"][1] if row.get("company_id") else "sin compañía",
                )
                for row in rows
            )
            errors.append(
                "Hay {} diarios con el nombre {!r}: {}.".format(len(rows), name, detail)
            )
            continue
        journal = rows[0]
        if not journal["active"]:
            errors.append(
                "El diario {} ({}) está archivado.".format(journal["id"], name)
            )
        if journal["type"] not in ("bank", "cash", "credit"):
            errors.append(
                "El diario {} ({}) es de tipo {}; no admite métodos de pago.".format(
                    journal["id"], name, journal["type"]
                )
            )
        if method["id"] not in (journal.get("available_payment_method_ids") or []):
            errors.append(
                "El diario {} ({}) no ofrece el método {} entre los disponibles.".format(
                    journal["id"], name, method["id"]
                )
            )
        journals.append(journal)
    return journals, errors


def read_lines(client, journal_ids):
    """Devuelve las líneas de método de pago agrupadas por diario."""
    result = {journal_id: [] for journal_id in journal_ids}
    if not journal_ids:
        return result
    rows = client.search_read(
        LINE_MODEL,
        [("journal_id", "in", journal_ids)],
        fields=LINE_FIELDS,
        order="sequence, id",
    )
    for row in rows:
        result.setdefault(row["journal_id"][0], []).append(row)
    return result


def read_method_codes(client, method_ids):
    ids = sorted({value for value in method_ids if value})
    if not ids:
        return {}
    rows = client.read(METHOD_MODEL, ids, fields=["code"])
    return {row["id"]: row["code"] for row in rows}


def choose_payment_account(lines, method_codes):
    """Copia la cuenta de cobros pendientes de la línea manual entrante."""
    inbound = [line for line in lines if line.get("payment_type") == METHOD_TYPE]
    for line in inbound:
        method = line.get("payment_method_id")
        if (
            line.get("payment_account_id")
            and method
            and method_codes.get(method[0]) == "manual"
        ):
            return line["payment_account_id"][0]
    for line in inbound:
        if line.get("payment_account_id"):
            return line["payment_account_id"][0]
    return False


def build_plan(journals, lines_by_journal, method, method_codes):
    plan = []
    for journal in journals:
        lines = lines_by_journal.get(journal["id"], [])
        existing = [
            line for line in lines
            if line.get("payment_method_id")
            and line["payment_method_id"][0] == method["id"]
        ]
        if existing:
            plan.append(
                {
                    "journal": journal,
                    "action": "existing",
                    "line": existing[0],
                    "payment_account_id": (
                        existing[0]["payment_account_id"][0]
                        if existing[0].get("payment_account_id")
                        else False
                    ),
                }
            )
            continue
        plan.append(
            {
                "journal": journal,
                "action": "create",
                "line": None,
                "payment_account_id": choose_payment_account(lines, method_codes),
            }
        )
    return plan


def print_plan(method, plan, write):
    log(
        "Método: id {} | {} | {} | {} | PAIN {}".format(
            method["id"],
            method["name"],
            method["code"],
            method["payment_type"],
            method.get("pain_version"),
        )
    )
    log("Diarios que van a aceptar el método:")
    log(
        "  {:>4}  {:<34} {:<10} {:<8} {}".format(
            "id", "diario", "cuenta", "tipo", "acción"
        )
    )
    log("  " + "-" * 78)
    for item in plan:
        journal = item["journal"]
        if item["action"] == "existing":
            action = "ya tiene el método"
        else:
            action = "CREAR LÍNEA" if write else "crearía línea"
        log(
            "  {:>4}  {:<34} {:<10} {:<8} {}".format(
                journal["id"],
                journal["name"][:34],
                item.get("payment_account_id") or "-",
                journal["type"],
                action,
            )
        )


def find_mode_warnings(client, method, assumed_journal_ids):
    """Modos activos con este método cuyo diario fijo no lo aceptará."""
    modes = client.search_read(
        MODE_MODEL,
        [("payment_method_id", "=", method["id"]), ("active", "=", True)],
        fields=[
            "id", "name", "payment_type", "bank_account_link", "fixed_journal_id",
        ],
        order="id",
    )
    fixed_journal_ids = sorted(
        {
            mode["fixed_journal_id"][0]
            for mode in modes
            if mode.get("fixed_journal_id")
        }
    )
    enabled_journals = set()
    if fixed_journal_ids:
        lines = client.search_read(
            LINE_MODEL,
            [
                ("journal_id", "in", fixed_journal_ids),
                ("payment_method_id", "=", method["id"]),
            ],
            fields=["journal_id"],
        )
        enabled_journals = {line["journal_id"][0] for line in lines}
    warnings = []
    for mode in modes:
        if mode.get("bank_account_link") != "fixed":
            continue
        journal = mode.get("fixed_journal_id")
        if not journal:
            warnings.append((mode, None))
            continue
        if journal[0] in assumed_journal_ids or journal[0] in enabled_journals:
            continue
        warnings.append((mode, journal))
    return warnings


def print_mode_warnings(warnings):
    if not warnings:
        log("Modos de pago: todos los modos activos con este método tienen un diario fijo que lo acepta.")
        return
    log("")
    log("AVISO: modos de pago activos con este método en diarios que no lo aceptan:")
    for mode, journal in warnings:
        log(
            "  modo {} {!r} ({} {}) -> diario {}".format(
                mode["id"],
                mode["name"],
                mode["payment_type"],
                mode.get("bank_account_link"),
                "{} {}".format(journal[0], journal[1]) if journal else "sin diario",
            )
        )
    log("  Esos diarios no están en JOURNAL_NAMES; revisa si hay que añadirlos")
    log("  o si esos modos deben cambiar de diario fijo.")


def verify_enabled(client, journals, method):
    """Relee la base y devuelve los diarios que aún no tienen el método."""
    lines = read_lines(client, [journal["id"] for journal in journals])
    missing = []
    for journal in journals:
        found = any(
            line.get("payment_method_id")
            and line["payment_method_id"][0] == method["id"]
            for line in lines.get(journal["id"], [])
        )
        if not found:
            missing.append(journal)
    return missing


def run(argv=None):
    args = parse_args(argv)
    client = make_client(load_config(args.config))
    log("Destino: {}".format(client.url))
    log("Base:    {}".format(client.db))
    log("Modo:    {}".format("ESCRITURA" if args.write else "SIMULACIÓN (sin --write no se escribe nada)"))

    check_fields(client)
    method = resolve_method(client)
    journals, errors = read_journals(client, method)
    if errors:
        log("No se puede continuar:")
        for error in errors:
            log("  - {}".format(error))
        return 1

    journal_ids = [journal["id"] for journal in journals]
    lines_by_journal = read_lines(client, journal_ids)
    method_codes = read_method_codes(
        client,
        [
            line["payment_method_id"][0]
            for lines in lines_by_journal.values()
            for line in lines
            if line.get("payment_method_id")
        ],
    )
    plan = build_plan(journals, lines_by_journal, method, method_codes)
    pending = [item for item in plan if item["action"] == "create"]
    print_plan(method, plan, args.write)
    log("")
    log(
        "{} diarios: {} ya tienen el método, {} por {}.".format(
            len(journals),
            len(journals) - len(pending),
            len(pending),
            "crear" if args.write else "crear (simulación)",
        )
    )

    if pending and args.write:
        log("\nCreando líneas de método de pago...")
        errors = []
        for item in pending:
            journal = item["journal"]
            values = {
                "journal_id": journal["id"],
                "payment_method_id": method["id"],
            }
            if item.get("payment_account_id"):
                values["payment_account_id"] = item["payment_account_id"]
            try:
                line_id = client.execute(LINE_MODEL, "create", values)
            except xmlrpc.client.Fault as exc:
                message = (exc.faultString or "").strip().splitlines()[-1]
                errors.append((journal, message))
                log("  FALLA diario {} ({}): {}".format(
                    journal["id"], journal["name"], message
                ))
            else:
                log("  CREADA línea {} en diario {} ({})".format(
                    line_id, journal["id"], journal["name"]
                ))

        missing = verify_enabled(client, journals, method)
        log("")
        log("Comprobación tras escribir:")
        log("  errores:            {}".format(len(errors)))
        log("  diarios sin método: {}".format(len(missing)))
        for journal in missing:
            log("    diario {} ({})".format(journal["id"], journal["name"]))
        if errors or missing:
            print_mode_warnings(
                find_mode_warnings(client, method, set(journal_ids))
            )
            return 1
    elif pending:
        log("Simulación: repite con --write para crear las líneas.")

    log("")
    print_mode_warnings(find_mode_warnings(client, method, set(journal_ids)))
    return 0


if __name__ == "__main__":
    sys.exit(run())

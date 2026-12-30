#!/usr/bin/env python3
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Pone a 0 el precio de venta de los productos de la sublinea de transporte.

Los productos de la sublinea "PH - Prest - Transporte" son servicios de
transporte (transportistas y recogidas de sede): en Odoo 18 tienen el precio de
venta por defecto (1,00) y deben quedarse a 0.

El script actua solo sobre el Odoo 18 de la seccion `target` del fichero de
configuracion. Busca la sublinea por nombre exacto y escribe
`product.template.list_price = 0.0` en todas las plantillas que la tengan
(activas y archivadas, salvo --active-only). No toca `standard_price` (coste),
que ya esta a 0, ni las tarifas de venta: estas plantillas no tienen reglas
fijas propias.

Es idempotente: omite las plantillas que ya tienen el precio a 0. Simula por
defecto; con --write escribe, guarda la reversion con --revert-out y relee para
comprobar que el precio quedo a 0.

    # simulacion
    python3 migracion_pharmadus_8_18/scripts/set_transport_subline_price_zero.py \
      --config migracion_pharmadus_8_18/config.json

    # escritura, guardando la reversion
    python3 migracion_pharmadus_8_18/scripts/set_transport_subline_price_zero.py \
      --config migracion_pharmadus_8_18/config.json --write \
      --revert-out /home/odoo/revert/transport_price_zero.json
"""

import argparse
import json
import os
import sys
import xmlrpc.client
from datetime import datetime, timezone

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PARENT_DIR = os.path.dirname(CURRENT_DIR)
if PARENT_DIR not in sys.path:
    sys.path.insert(0, PARENT_DIR)

from scripts.odoo_xmlrpc import OdooXmlRpcClient

MODEL = "product.template"
SUBLINE_MODEL = "pharmadus.product.subline"
SUBLINE_FIELD = "pharmadus_subline_id"
SUBLINE_NAME = "PH - Prest - Transporte"
FIELD = "list_price"
PRICE = 0.0
FIELDS = ["id", "name", "default_code", "active", FIELD]
# Registros por escritura: todos llevan el mismo valor, pero se trocea para
# poder aislar el fallo de un bloque concreto.
WRITE_CHUNK = 200


def log(message):
    print(message, flush=True)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description=(
            'Pone a 0 el precio de venta (list_price) de los productos de la '
            'sublinea "{}".'.format(SUBLINE_NAME)
        )
    )
    parser.add_argument(
        "--config",
        required=True,
        help="Fichero de configuracion (solo se usa la seccion target).",
    )
    parser.add_argument(
        "--write",
        action="store_true",
        help="Escribe los cambios. Sin esta opcion solo muestra la simulacion.",
    )
    parser.add_argument(
        "--active-only",
        action="store_true",
        help=(
            "Procesa solo las plantillas activas (por defecto tambien las "
            "archivadas)."
        ),
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="Limita las plantillas a escribir (0 = todas).",
    )
    parser.add_argument(
        "--page-size",
        type=int,
        default=2000,
        help="Plantillas por pagina al leer (por defecto 2000).",
    )
    parser.add_argument(
        "--sample",
        type=int,
        default=20,
        help="Ejemplos a mostrar (por defecto 20).",
    )
    parser.add_argument(
        "--revert-out",
        default="",
        help=(
            "Fichero JSON donde guardar las plantillas cambiadas y su precio "
            "anterior, para poder revertir. Solo se usa con --write."
        ),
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
    """Comprueba que los campos existen y son almacenados antes de escribir."""
    fields = client.execute(MODEL, "fields_get", [SUBLINE_FIELD, FIELD])
    if SUBLINE_FIELD not in fields:
        raise SystemExit(
            "El modelo {} no tiene el campo {}: falta el modulo "
            "pharmadus_base en la base de destino.".format(MODEL, SUBLINE_FIELD)
        )
    if FIELD not in fields:
        raise SystemExit(
            "El modelo {} no tiene el campo {}.".format(MODEL, FIELD)
        )
    if not fields[FIELD].get("store"):
        raise SystemExit(
            "{}.{} no es almacenado: escribir en el no persistiria nada.".format(
                MODEL, FIELD
            )
        )


def find_subline_rows(client):
    try:
        return client.search_read(
            SUBLINE_MODEL,
            [("name", "=", SUBLINE_NAME)],
            fields=["id", "name", "line_id", "company_id"],
            order="id",
            context={"active_test": False},
        )
    except xmlrpc.client.Fault as exc:
        message = (exc.faultString or "").strip().splitlines()[-1]
        raise SystemExit(
            "No se puede leer {} en la base de destino ({}).".format(
                SUBLINE_MODEL, message
            )
        )


def is_zero_price(product):
    value = product.get(FIELD)
    if value is None:
        return False
    try:
        return abs(float(value)) < 1e-9
    except (TypeError, ValueError):
        return False


def read_products(client, subline_ids, page_size, active_only):
    """Plantillas de la sublinea, paginando para no cargar una lista enorme."""
    context = {} if active_only else {"active_test": False}
    rows = []
    offset = 0
    while True:
        page = client.search_read(
            MODEL,
            [(SUBLINE_FIELD, "in", subline_ids)],
            fields=FIELDS,
            limit=page_size,
            offset=offset,
            order="id",
            context=context,
        )
        if not page:
            break
        rows.extend(page)
        offset += len(page)
        if len(page) < page_size:
            break
    return rows


def product_label(product):
    return "[id={}] {} ({})".format(
        product["id"],
        (product.get("name") or "-")[:60],
        product.get("default_code") or "sin referencia",
    )


def write_chunks(client, ids, values):
    """Escribe por bloques y devuelve (ids escritos, [(id, error)])."""
    written, errors = [], []
    for start in range(0, len(ids), WRITE_CHUNK):
        block = ids[start:start + WRITE_CHUNK]
        try:
            client.write(MODEL, block, values)
            written.extend(block)
        except xmlrpc.client.Fault as exc:
            message = (exc.faultString or "").strip().splitlines()[-1]
            if len(block) == 1:
                errors.append((block[0], message))
                continue
            # Un registro problematico no debe tumbar el bloque entero.
            middle = len(block) // 2
            ok_left, ko_left = write_chunks(client, block[:middle], values)
            ok_right, ko_right = write_chunks(client, block[middle:], values)
            written.extend(ok_left + ok_right)
            errors.extend(ko_left + ko_right)
    return written, errors


def save_revert(path, client, products):
    directory = os.path.dirname(os.path.abspath(path))
    if directory:
        os.makedirs(directory, exist_ok=True)
    payload = {
        "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "database": client.db,
        "target_url": client.url,
        "model": MODEL,
        "field": FIELD,
        "subline": SUBLINE_NAME,
        "records": [
            {
                "id": product["id"],
                "name": product.get("name") or "",
                "default_code": product.get("default_code") or "",
                "active": bool(product.get("active")),
                "before": product.get(FIELD),
            }
            for product in products
        ],
    }
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=1)
        handle.write("\n")


def verify_zero(client, ids, active_only):
    """Relee las plantillas escritas: devuelve (no a 0, no encontradas)."""
    context = {} if active_only else {"active_test": False}
    not_zero, not_found = [], []
    for start in range(0, len(ids), WRITE_CHUNK):
        block = ids[start:start + WRITE_CHUNK]
        records = client.search_read(
            MODEL,
            [("id", "in", block)],
            fields=["id", FIELD],
            context=context,
        )
        found = {record["id"]: record for record in records}
        for product_id in block:
            record = found.get(product_id)
            if not record:
                not_found.append(product_id)
            elif not is_zero_price(record):
                not_zero.append(product_id)
    return not_zero, not_found


def run(argv=None):
    args = parse_args(argv)
    client = make_client(load_config(args.config))

    log("Destino: {}".format(client.url))
    log("Base:    {}".format(client.db))
    log(
        "Modo:    {}".format(
            "ESCRITURA" if args.write else "SIMULACION (sin --write no se escribe nada)"
        )
    )
    log('Sublinea: "{}" ({}.{})'.format(SUBLINE_NAME, SUBLINE_MODEL, "name"))
    log(
        "Campo:   {}.{} (precio de venta)".format(MODEL, FIELD)
    )
    log(
        "Alcance: {}".format(
            "solo plantillas activas" if args.active_only else "plantillas activas y archivadas"
        )
    )

    check_fields(client)
    subline_rows = find_subline_rows(client)
    if not subline_rows:
        log("")
        log(
            'ERROR: no existe la sublinea "{}" en la base de destino.'.format(
                SUBLINE_NAME
            )
        )
        return 1

    log("")
    log("Sublineas encontradas: {}".format(len(subline_rows)))
    for subline in subline_rows:
        line = subline.get("line_id")
        company = subline.get("company_id")
        log(
            "  [id={}] {} | linea={} | compania={}".format(
                subline["id"],
                subline.get("name") or "-",
                "{} ({})".format(line[1], line[0]) if line else "(sin linea)",
                "{} ({})".format(company[1], company[0])
                if company
                else "(sin compania)",
            )
        )

    subline_ids = [subline["id"] for subline in subline_rows]
    products = read_products(
        client, subline_ids, args.page_size, args.active_only
    )
    pending = [product for product in products if not is_zero_price(product)]
    already_zero = len(products) - len(pending)
    total_pending = len(pending)
    limited = 0
    if args.limit and len(pending) > args.limit:
        limited = len(pending) - args.limit
        pending = pending[: args.limit]

    archived_pending = len(
        [product for product in pending if not product.get("active")]
    )
    log("")
    log("Plantillas con la sublinea: {}".format(len(products)))
    log("  ya tienen el precio a 0: {}".format(already_zero))
    log("  a poner el precio a 0:   {}".format(total_pending))
    if limited:
        log(
            "  limitadas a {} por --limit: {}".format(
                args.limit, len(pending)
            )
        )
    if pending:
        log("  de las anteriores, archivadas: {}".format(archived_pending))
        log("")
        log("Primeras plantillas a cambiar:")
        for product in pending[: args.sample]:
            log(
                "  {} | activo: {} | {}={} -> {}".format(
                    product_label(product),
                    "si" if product.get("active") else "no",
                    FIELD,
                    product.get(FIELD),
                    PRICE,
                )
            )

    if not products:
        log("")
        log(
            "Nada que hacer: no hay plantillas con la sublinea indicada."
        )
        return 0

    if not pending:
        log("")
        log(
            "Nada que hacer: todas las plantillas de la sublinea ya tienen "
            "{} = {}.".format(FIELD, PRICE)
        )
        return 0

    if not args.write:
        log("")
        log(
            "Simulacion: se pondrian a 0 {} plantillas. Repite con --write "
            "para escribirlas.".format(len(pending))
        )
        return 0

    if args.revert_out:
        save_revert(args.revert_out, client, pending)
        log("")
        log("Reversion guardada en {}".format(args.revert_out))

    log("")
    log(
        "Poniendo {} = {} en {} plantillas...".format(
            FIELD, PRICE, len(pending)
        )
    )
    written, errors = write_chunks(
        client, [product["id"] for product in pending], {FIELD: PRICE}
    )
    log("Escritas: {}".format(len(written)))
    for product_id, message in errors:
        log("  FALLA id {}: {}".format(product_id, message))

    not_zero, not_found = verify_zero(
        client, [product["id"] for product in pending], args.active_only
    )
    log("")
    log("Comprobacion tras escribir:")
    log("  escritas:          {}".format(len(written)))
    log("  errores:           {}".format(len(errors)))
    log("  aun no a 0:        {}".format(len(not_zero)))
    log("  no encontradas:    {}".format(len(not_found)))
    for product_id in (not_zero + not_found)[: args.sample]:
        log("    id {}".format(product_id))
    return 1 if (errors or not_zero or not_found) else 0


if __name__ == "__main__":
    sys.exit(run())

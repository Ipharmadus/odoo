#!/usr/bin/env python3
"""Rellena el nombre de lote sugerido en las recepciones importadas de Odoo 8.

El modulo ``pharmadus_base`` rellena ``stock.move.line.lot_name`` con el
siguiente numero de la secuencia del producto
(``product.template.lot_sequence_id``) cuando se crea una linea de movimiento
en una recepcion (``_pharmadus_get_lot_name_from_sequence``). Las recepciones
que llegan en el volcado de Odoo 8 ya traen sus ``stock.move.line`` creadas y
Odoo 8 no tenia ``lot_name``, asi que esas lineas se quedan sin sugerencia
aunque el producto tenga secuencia. Este script rellena esas lineas para que la
recepcion se comporte igual que las que nacen de un pedido de compra nuevo.

Solo toca:

- albaranes de entrada (``picking_type_id.code = 'incoming'``),
- de tipos de operacion que crean lotes (``picking_type_id.use_create_lots``),
- en estados abiertos (ni ``done`` ni ``cancel``),
- lineas de productos con trazabilidad y secuencia de lote asignada,
- que no tengan ni ``lot_id`` ni ``lot_name``.

Usa el mismo metodo que el modulo: llama a ``ir.sequence.next_by_id()`` de la
secuencia del producto. Eso **consume** el numero de secuencia, igual que lo
haria la creacion de una linea nueva. Por eso la simulacion no consume numeros
y el modo ``--write`` si. La reversion guarda el ``lot_name`` anterior (vacio),
pero no rebobina las secuencias.

Es idempotente: una segunda pasada no encuentra lineas pendientes.
"""

import argparse
import json
import os
import sys
from datetime import datetime

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PARENT_DIR = os.path.dirname(CURRENT_DIR)
if PARENT_DIR not in sys.path:
    sys.path.insert(0, PARENT_DIR)

from scripts.odoo_xmlrpc import OdooXmlRpcClient

PICKING_MODEL = "stock.picking"
LINE_MODEL = "stock.move.line"
PRODUCT_MODEL = "product.product"
SEQUENCE_MODEL = "ir.sequence"

PICKING_FIELDS = [
    "id",
    "name",
    "origin",
    "state",
    "picking_type_id",
    "company_id",
    "scheduled_date",
    "create_date",
]
LINE_FIELDS = [
    "id",
    "picking_id",
    "move_id",
    "product_id",
    "lot_id",
    "lot_name",
    "quantity",
    "state",
]
PRODUCT_FIELDS = [
    "id",
    "default_code",
    "name",
    "tracking",
    "lot_sequence_id",
]
PAGE = 1000
CHUNK = 500


def log(message):
    print(message, flush=True)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description=(
            "Rellena lot_name en las lineas de recepciones abiertas importadas "
            "de Odoo 8, con la secuencia de lote de su producto."
        )
    )
    parser.add_argument(
        "--config",
        required=True,
        help="Ruta al fichero JSON de configuracion; se usa la seccion 'target'.",
    )
    parser.add_argument(
        "--write",
        action="store_true",
        help="Escribe cambios. Sin este parametro, solo simula.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="Limite de lineas candidatas a procesar (pruebas).",
    )
    parser.add_argument(
        "--picking-ids",
        default="",
        help="IDs de stock.picking separados por comas; limita el proceso.",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Escribe una linea por cada nombre de lote asignado.",
    )
    parser.add_argument(
        "--revert-out",
        default="",
        help=(
            "Fichero JSON de reversion (por defecto, "
            "receipt_lot_names_revert_<fecha>.json)."
        ),
    )
    parser.add_argument(
        "--restore-from",
        default="",
        help=(
            "Aplica el JSON de reversion de una pasada anterior y termina. "
            "Requiere --write."
        ),
    )
    return parser.parse_args(argv)


def load_config(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def make_client(config, key):
    values = config[key]
    return OdooXmlRpcClient(**values)


def parse_ids(raw_value):
    return [int(part) for part in raw_value.split(",") if part.strip()]


def chunked(sequence, size):
    for start in range(0, len(sequence), size):
        yield sequence[start : start + size]


def read_all(client, model, domain, fields, order="id"):
    records = []
    offset = 0
    while True:
        rows = client.search_read(
            model,
            domain,
            fields=fields,
            limit=PAGE,
            offset=offset,
            order=order,
        )
        if not rows:
            break
        records.extend(rows)
        if len(rows) < PAGE:
            break
        offset += PAGE
    return records


def read_products(client, ids):
    products = {}
    for block in chunked(sorted(ids), CHUNK):
        for product in client.read(PRODUCT_MODEL, block, fields=PRODUCT_FIELDS):
            products[product["id"]] = product
    return products


def read_pickings(client, args):
    domain = [
        ("picking_type_id.code", "=", "incoming"),
        ("picking_type_id.use_create_lots", "=", True),
        ("state", "not in", ["done", "cancel"]),
    ]
    picking_ids = parse_ids(args.picking_ids)
    if picking_ids:
        domain.append(("id", "in", picking_ids))
    pickings = read_all(client, PICKING_MODEL, domain, PICKING_FIELDS)
    if picking_ids:
        found = {picking["id"] for picking in pickings}
        missing = sorted(set(picking_ids) - found)
        if missing:
            log(
                "AVISO: {} IDs no son recepciones abiertas que crean lotes: {}".format(
                    len(missing), ", ".join(str(value) for value in missing)
                )
            )
    return pickings


def read_pending_lines(client, pickings):
    lines = []
    picking_ids = [picking["id"] for picking in pickings]
    for block in chunked(picking_ids, CHUNK):
        lines.extend(
            read_all(
                client,
                LINE_MODEL,
                [
                    ("picking_id", "in", block),
                    ("lot_id", "=", False),
                    ("lot_name", "=", False),
                ],
                LINE_FIELDS,
                order="picking_id, id",
            )
        )
    lines.sort(
        key=lambda line: (
            line["picking_id"][0] if line.get("picking_id") else 0,
            line["id"],
        )
    )
    return lines


def build_candidates(lines, products):
    counters = {
        "sin_producto": 0,
        "sin_traza": 0,
        "sin_secuencia": 0,
    }
    candidates = []
    for line in lines:
        product = products.get(line.get("product_id") and line["product_id"][0])
        if not product:
            counters["sin_producto"] += 1
            continue
        if product.get("tracking") == "none":
            counters["sin_traza"] += 1
            continue
        if not product.get("lot_sequence_id"):
            counters["sin_secuencia"] += 1
            continue
        candidates.append((line, product))
    return candidates, counters


def restore(client, path, write):
    with open(path, encoding="utf-8") as handle:
        payload = json.load(handle)
    lines = payload.get("lines") or []
    log("Restaurando {} lineas desde {}".format(len(lines), os.path.abspath(path)))
    if not write:
        log("SIMULACION: usa --write para aplicar la restauracion")
        return 0
    restored = 0
    errors = 0
    for row in lines:
        before = row.get("before") or {}
        values = {"lot_name": before.get("lot_name") or False}
        try:
            client.write(LINE_MODEL, [row["id"]], values)
        except Exception as error:  # noqa: BLE001 - un fallo no debe abortar
            errors += 1
            log("  ERROR linea {}: {}".format(row["id"], str(error).splitlines()[0]))
            continue
        restored += 1
    log("Restauradas {} lineas ({} errores)".format(restored, errors))
    return 0 if not errors else 1


def print_candidates(candidates, verbose):
    log("Lineas candidatas: {}".format(len(candidates)))
    if not candidates:
        return
    pickings = {line["picking_id"][0] for line, _product in candidates if line.get("picking_id")}
    products = {line["product_id"][0] for line, _product in candidates if line.get("product_id")}
    sequences = {
        product["lot_sequence_id"][0]
        for _line, product in candidates
        if product.get("lot_sequence_id")
    }
    log("  albaranes afectados: {}".format(len(pickings)))
    log("  productos distintos: {}".format(len(products)))
    log("  secuencias distintas: {}".format(len(sequences)))
    if verbose:
        for line, product in candidates:
            sequence = product.get("lot_sequence_id") or [False, ""]
            log(
                "  {} | {} | linea {} -> secuencia {}".format(
                    line["picking_id"][1] if line.get("picking_id") else "-",
                    line["product_id"][1] if line.get("product_id") else "-",
                    line["id"],
                    sequence[1] or sequence[0],
                )
            )


def run(argv=None):
    args = parse_args(argv)
    config = load_config(args.config)
    target = make_client(config, "target")

    log(
        "Destino: {} db={} usuario={}".format(
            config["target"]["url"],
            config["target"]["db"],
            config["target"]["username"],
        )
    )
    log("Modo: {}".format("ESCRITURA" if args.write else "SIMULACION"))

    if args.restore_from:
        return restore(target, args.restore_from, args.write)

    pickings = read_pickings(target, args)
    log("Albaranes de entrada abiertos que crean lotes: {}".format(len(pickings)))

    lines = read_pending_lines(target, pickings)
    log(
        "Lineas sin lote ni nombre de lote en esos albaranes: {}".format(len(lines))
    )

    product_ids = {
        line["product_id"][0] for line in lines if line.get("product_id")
    }
    products = read_products(target, product_ids)
    candidates, skipped = build_candidates(lines, products)
    if args.limit:
        pending = candidates[: args.limit]
        limitados = len(candidates) - len(pending)
    else:
        pending = candidates
        limitados = 0

    log("Descartadas: {}".format(
        ", ".join("{}={}".format(k, v) for k, v in skipped.items() if v)
        or "ninguna"
    ))
    if limitados:
        log("Limitadas por --limit: {}".format(limitados))
    print_candidates(pending, args.verbose)

    if not args.write:
        log(
            "SIMULACION: se rellenarian {} nombres de lote. Repite con --write para "
            "escribir. Los numeros de secuencia no se consumen en la simulacion.".format(
                len(pending)
            )
        )
        return 0

    log("\nAsignando nombres de lote...")
    written = []
    errors = 0
    for line, product in pending:
        sequence = product.get("lot_sequence_id") or [False, ""]
        sequence_id = sequence[0]
        try:
            next_name = target.execute(SEQUENCE_MODEL, "next_by_id", [sequence_id])
        except Exception as error:  # noqa: BLE001 - un fallo no debe abortar
            errors += 1
            log(
                "  ERROR secuencia {} (linea {}): {}".format(
                    sequence_id, line["id"], str(error).splitlines()[0]
                )
            )
            continue
        if not next_name:
            errors += 1
            log(
                "  ERROR secuencia {} (linea {}): no devolvio nombre".format(
                    sequence_id, line["id"]
                )
            )
            continue
        try:
            target.write(LINE_MODEL, [line["id"]], {"lot_name": next_name})
        except Exception as error:  # noqa: BLE001 - un fallo no debe abortar
            errors += 1
            log(
                "  ERROR linea {} (nombre {} ya consumido): {}".format(
                    line["id"], next_name, str(error).splitlines()[0]
                )
            )
            continue
        written.append(
            {
                "id": line["id"],
                "picking": line["picking_id"][1] if line.get("picking_id") else False,
                "product": product.get("default_code") or product.get("name"),
                "sequence_id": sequence_id,
                "sequence": sequence[1] if len(sequence) > 1 else "",
                "before": {"lot_name": line.get("lot_name") or False},
                "after": {"lot_name": next_name},
            }
        )
        if args.verbose:
            log(
                "  {} | {} | {} -> {}".format(
                    line["picking_id"][1] if line.get("picking_id") else "-",
                    product.get("default_code") or product.get("name"),
                    line["id"],
                    next_name,
                )
            )

    log("\nResumen:")
    log("  nombres de lote escritos: {}".format(len(written)))
    log("  errores: {}".format(errors))
    if pending:
        candidate_ids = [line["id"] for line, _product in pending]
        still_blank = target.execute(
            LINE_MODEL,
            "search_count",
            [("id", "in", candidate_ids), ("lot_name", "=", False)],
        )
        log("  lineas candidatas que siguen sin lot_name: {}".format(still_blank))

    if written:
        path = args.revert_out or "receipt_lot_names_revert_{}.json".format(
            datetime.now().strftime("%Y%m%d-%H%M")
        )
        directory = os.path.dirname(os.path.abspath(path))
        if directory and not os.path.isdir(directory):
            os.makedirs(directory)
        payload = {
            "generated": datetime.now().isoformat(timespec="seconds"),
            "database": config["target"]["db"],
            "target_url": config["target"]["url"],
            "model": LINE_MODEL,
            "lines": written,
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        log(
            "  reversion: {} ({} lineas; no rebobina las secuencias)".format(
                os.path.abspath(path), len(written)
            )
        )
    else:
        log("  sin cambios: no se genera fichero de reversion")

    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(run())

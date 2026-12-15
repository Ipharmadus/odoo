#!/usr/bin/env python3
"""Pasa a la referencia de las LdM del 18 los textos que no son el producto.

En Odoo 8 el nombre de una lista de materiales (``mrp.bom.name``) suele tener
esta forma:

    Lista (1): 8 de Marzo (Canela Regaliz) ECO LTTA 20 pir [Dsd Intermedio-ProtocoloGenerico]

Es decir, el nombre del producto va precedido de ``Lista (N):`` y, a veces,
seguido de una etiqueta entre corchetes. En Odoo 18 la LdM ya no tiene nombre,
solo el campo ``mrp.bom.code`` ("Referencia"), que es donde debe quedar el texto
que no es el producto:

    Lista (1) [Dsd Intermedio-ProtocoloGenerico]

El script empareja las LdM de origen y destino por ``id`` (la migración los
conservó) y comprueba ademas que las dos apuntan a la misma plantilla de
producto. Para cada nombre:

- localiza la parte estructural ``Lista (N):`` y la etiqueta final ``[...]``;
- quita del texto el nombre del producto asociado (plantilla o variante);
- limpia los separadores que quedan (dos puntos, espacios, etc.).

Si el nombre del producto que aparece en la LdM no coincide con el producto al
que esta asociada, el script lo avisa con el detalle de la diferencia. Aun asi
calcula la referencia con lo que queda al quitar el producto (o, si el nombre
del producto no aparece, con la parte estructural), para que un despiste no
deje la referencia vacia. Los avisos se pueden volcar a CSV con
``--report-out``.

Por defecto solo simula. Es idempotente: si la referencia ya es la calculada no
la vuelve a escribir, y si el destino ya tiene otra referencia distinta no la
pisa salvo ``--overwrite``.

    # simulacion sobre devel
    python3 migracion_pharmadus_8_18/scripts/migrate_bom_references.py \
      --config migracion_pharmadus_8_18/config.json

    # escritura, guardando la reversion y el informe de avisos
    python3 migracion_pharmadus_8_18/scripts/migrate_bom_references.py \
      --config migracion_pharmadus_8_18/config.json --write \
      --revert-out /home/odoo/revert/bom_references_devel.json \
      --report-out /home/odoo/revert/bom_references_devel.csv
"""

import argparse
import csv
import datetime
import json
import os
import re
import sys
import unicodedata
import xmlrpc.client

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PARENT_DIR = os.path.dirname(CURRENT_DIR)
if PARENT_DIR not in sys.path:
    sys.path.insert(0, PARENT_DIR)

from scripts.odoo_xmlrpc import OdooXmlRpcClient

MODEL = "mrp.bom"
FIELD = "code"
SOURCE_FIELDS = ["id", "name", "active", "product_tmpl_id", "product_id"]
TARGET_FIELDS = ["id", "code", "active", "product_tmpl_id"]
READ_PAGE = 500
WRITE_CHUNK = 200

# "Lista (0):", "Lista (102):" y tambien "Lista (i):" (informativa).
PREFIX_RE = re.compile(r"^\s*(Lista\s*\(\s*(?:\d+|[iI])\s*\))\s*:\s*", re.IGNORECASE)
SUFFIX_RE = re.compile(r"\s*(\[[^\]]*\])\s*$")
PREFIX_COLON_RE = re.compile(
    r"^(Lista\s*\(\s*(?:\d+|[iI])\s*\))\s*:\s*", re.IGNORECASE
)
# Separadores que pueden quedar pegados al producto al quitarlo del nombre.
TRIM_CHARS = " \t\r\n:;,-_."


def log(message):
    print(message, flush=True)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description=(
            "Pasa a mrp.bom.code (Referencia) del 18 el texto de mrp.bom.name "
            "del 8 que no es el nombre del producto."
        )
    )
    parser.add_argument(
        "--config",
        required=True,
        help="Fichero de configuracion con las secciones source y target.",
    )
    parser.add_argument(
        "--write",
        action="store_true",
        help="Escribe las referencias. Sin esta opcion solo simula.",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help=(
            "Sobrescribe una referencia distinta que ya exista en destino. "
            "Por defecto esas BoM se dejan intactas y se avisa."
        ),
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="Escribe solo las primeras N referencias pendientes (0 = todas).",
    )
    parser.add_argument(
        "--revert-out",
        default="/tmp/bom_references_revert.json",
        help=(
            "JSON con las referencias escritas y su valor anterior, para poder "
            "revertir (solo con --write)."
        ),
    )
    parser.add_argument(
        "--report-out",
        default="",
        help=(
            "CSV con el detalle de todas las BoM revisadas y sus avisos "
            "(opcional; se escribe tambien en simulacion)."
        ),
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help=(
            "Devuelve 2 si hay avisos de nombre de producto distinto, aunque "
            "la escritura haya ido bien."
        ),
    )
    return parser.parse_args(argv)


def load_config(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def make_client(values):
    return OdooXmlRpcClient(
        values["url"],
        values["db"],
        values["username"],
        values["password"],
        verify_ssl=values.get("verify_ssl", True),
    )


def read_all(client, fields, context=None):
    rows = []
    offset = 0
    while True:
        page = client.search_read(
            MODEL,
            [],
            fields=fields,
            limit=READ_PAGE,
            offset=offset,
            order="id",
            context=context or {},
        )
        if not page:
            return rows
        rows.extend(page)
        offset += len(page)


def check_models(source, target):
    # OJO: en Odoo 18, fields_get con el argumento attributes devuelve las
    # descripciones vacias por XML-RPC; sin el si trae string/type/store.
    source_fields = source.execute(MODEL, "fields_get", [])
    for field in ("name", "product_tmpl_id", "product_id"):
        if field not in source_fields:
            raise SystemExit(
                "El modelo {} del origen no tiene el campo {}.".format(MODEL, field)
            )
    target_fields = target.execute(MODEL, "fields_get", [])
    if FIELD not in target_fields:
        raise SystemExit(
            "El modelo {} del destino no tiene el campo {}: falta el modulo "
            "mrp en la base de destino.".format(MODEL, FIELD)
        )
    field = target_fields[FIELD]
    if field.get("type") not in ("char", "text"):
        raise SystemExit(
            "{}.{} es de tipo {} y no de texto.".format(
                MODEL, FIELD, field.get("type")
            )
        )
    if field.get("store") is False:
        raise SystemExit(
            "{}.{} no es almacenado: escribir en el no persistiria nada.".format(
                MODEL, FIELD
            )
        )


def normalize_text(value):
    """Minusculas, sin acentos y con los espacios colapsados."""
    value = unicodedata.normalize("NFKD", value or "")
    value = "".join(char for char in value if not unicodedata.combining(char))
    return re.sub(r"\s+", " ", value.casefold()).strip()


def split_bom_name(name):
    """Devuelve (prefijo, parte del producto, etiqueta final entre corchetes)."""
    prefix, suffix = "", ""
    rest = (name or "").strip()
    match = PREFIX_RE.match(rest)
    if match:
        prefix = re.sub(r"\s+", " ", match.group(1)).strip()
        rest = rest[match.end():]
    match = SUFFIX_RE.search(rest)
    if match:
        suffix = re.sub(r"\s+", " ", match.group(1)).strip()
        rest = rest[: match.start()]
    return prefix, rest.strip(), suffix


def clean_reference(value):
    value = re.sub(r"\s+", " ", value or "").strip()
    # "Lista (1): MEXICO" -> "Lista (1) MEXICO"
    value = PREFIX_COLON_RE.sub(r"\1 ", value)
    value = value.strip(TRIM_CHARS)
    return value.strip()


def bom_product_names(bom):
    names = [(bom["product_tmpl_id"][1] or "").strip()]
    product = bom.get("product_id")
    if product and product[0] != bom["product_tmpl_id"][0]:
        names.append((product[1] or "").strip())
    # El nombre mas largo primero: si la variante incluye el de plantilla,
    # conviene quitar el completo.
    return sorted({name for name in names if name}, key=len, reverse=True)


def analyze_name(name, products):
    """Calcula la referencia y clasifica el nombre frente al producto.

    Devuelve un diccionario con:

    - ``prefix``, ``middle``, ``suffix``: partes del nombre de la LdM.
    - ``reference``: lo que hay que escribir en mrp.bom.code.
    - ``how``: ``product`` si se pudo quitar el nombre del producto del texto,
      ``structural`` si solo se pudieron usar el prefijo y la etiqueta.
    - ``match``: ``exact``, ``soft`` (solo mayusculas/espacios/acentos) o
      ``hard`` (el nombre no coincide con el producto).
    - ``extra``: texto que queda alrededor del producto cuando se encuentra
      dentro del nombre (por ejemplo, ``MEXICO``).
    """
    prefix, middle, suffix = split_bom_name(name)
    match_kind = "hard"
    for product in products:
        if middle == product:
            match_kind = "exact"
            break
    if match_kind != "exact":
        normalized_middle = normalize_text(middle)
        for product in products:
            if normalized_middle == normalize_text(product):
                match_kind = "soft"
                break

    leftover = None
    matched_product = ""
    for product in products:
        index = middle.find(product)
        if index < 0:
            continue
        matched_product = product
        leftover = middle[:index] + " " + middle[index + len(product):]
        leftover = leftover.strip(TRIM_CHARS)
        break

    if leftover is None:
        reference = clean_reference(
            " ".join(value for value in (prefix, suffix) if value)
        )
        how = "structural"
        extra = ""
    else:
        reference = clean_reference(
            " ".join(value for value in (prefix, leftover, suffix) if value)
        )
        how = "product"
        extra = leftover

    return {
        "prefix": prefix,
        "middle": middle,
        "suffix": suffix,
        "reference": reference,
        "how": how,
        "match": match_kind,
        "matched_product": matched_product,
        "extra": extra,
    }


def plan_bom(source_bom, target_bom, analysis, overwrite):
    old_code = (target_bom.get(FIELD) or "").strip()
    new_code = analysis["reference"]
    status = "write"
    if old_code == new_code:
        status = "empty" if not new_code else "already"
    elif old_code and not overwrite:
        status = "conflict"
    return {
        "source": source_bom,
        "target": target_bom,
        "analysis": analysis,
        "old_code": target_bom.get(FIELD) or "",
        "new_code": new_code,
        "status": status,
    }


def write_chunks(client, ids, value):
    """Escribe un mismo valor por bloques y aisla los registros que fallan."""
    errors = []
    written = []
    for start in range(0, len(ids), WRITE_CHUNK):
        block = ids[start:start + WRITE_CHUNK]
        try:
            client.write(MODEL, block, {FIELD: value})
            written.extend(block)
        except xmlrpc.client.Fault as error:
            message = (error.faultString or "").strip().splitlines()[-1]
            if len(block) == 1:
                errors.append((block[0], message))
                continue
            middle = len(block) // 2
            ok_left, ko_left = write_chunks(client, block[:middle], value)
            ok_right, ko_right = write_chunks(client, block[middle:], value)
            written.extend(ok_left + ok_right)
            errors.extend(ko_left + ko_right)
    return written, errors


def save_revert(path, source, target, plans):
    payload = {
        "generated": datetime.datetime.now().isoformat(timespec="seconds"),
        "source_url": source.url,
        "source_db": source.db,
        "target_url": target.url,
        "target_db": target.db,
        "records": [
            {
                "id": plan["target"]["id"],
                "before": plan["old_code"],
                "after": plan["new_code"],
                "bom_name": plan["source"]["name"],
                "product": plan["source"]["product_tmpl_id"][1],
            }
            for plan in plans
        ],
    }
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=1)


def save_report(path, rows):
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def verify_written(client, plans):
    expected = {plan["target"]["id"]: plan["new_code"] for plan in plans}
    ids = sorted(expected)
    found = {}
    for start in range(0, len(ids), WRITE_CHUNK):
        block = ids[start:start + WRITE_CHUNK]
        records = client.search_read(
            MODEL,
            [["id", "in", block]],
            fields=["id", FIELD],
            context={"active_test": False},
        )
        for record in records:
            found[record["id"]] = (record.get(FIELD) or "").strip()
    wrong, missing = [], []
    for record_id in ids:
        if record_id not in found:
            missing.append(record_id)
        elif found[record_id] != expected[record_id]:
            wrong.append(record_id)
    return wrong, missing


def warning_text(analysis):
    if analysis["extra"]:
        return "texto alrededor del producto: {!r}".format(analysis["extra"])
    return "el nombre de la LdM no contiene el nombre del producto"


def build_report_rows(source_rows, target_by_id, plans_by_source,
                      mismatch_ids=None):
    """Una fila por BoM revisada (activa o con correspondencia en destino)."""
    planned = {plan["source"]["id"]: plan for plan in plans_by_source}
    mismatch_ids = mismatch_ids or set()
    rows = []
    for source_bom in source_rows:
        if not source_bom["active"] and source_bom["id"] not in target_by_id:
            continue
        plan = planned.get(source_bom["id"])
        analysis = plan["analysis"] if plan else analyze_name(
            source_bom["name"], bom_product_names(source_bom)
        )
        target_bom = target_by_id.get(source_bom["id"])
        status = plan["status"] if plan else "no_target"
        if source_bom["id"] in mismatch_ids:
            status = "product_mismatch"
        elif plan and plan.get("write_error"):
            status = "error"
        elif plan and plan.get("written"):
            status = "written"
        rows.append(
            {
                "source_id": source_bom["id"],
                "target_id": target_bom["id"] if target_bom else "",
                "source_active": "si" if source_bom["active"] else "no",
                "target_active": (
                    "si" if target_bom and target_bom["active"] else "no"
                ),
                "product": source_bom["product_tmpl_id"][1] or "",
                "bom_name": source_bom["name"] or "",
                "old_code": plan["old_code"] if plan else "",
                "new_code": analysis["reference"],
                "status": status,
                "product_match": analysis["match"],
                "detail": warning_text(analysis)
                if analysis["match"] != "exact"
                else "",
            }
        )
    return rows


def run(argv=None):
    args = parse_args(argv)
    config = load_config(args.config)
    source = make_client(config["source"])
    target = make_client(config["target"])

    log("Origen:  {} / {}".format(source.url, source.db))
    log("Destino: {} / {}".format(target.url, target.db))
    log(
        "Modo:    {}".format(
            "ESCRITURA" if args.write else "SIMULACION (sin --write no se escribe nada)"
        )
    )
    log("")

    check_models(source, target)
    source_rows = read_all(source, SOURCE_FIELDS, context={"active_test": False})
    target_rows = read_all(target, TARGET_FIELDS, context={"active_test": False})
    target_by_id = {row["id"]: row for row in target_rows}
    source_ids = {row["id"] for row in source_rows}

    plans = []
    warnings = []
    product_mismatch = []
    for source_bom in source_rows:
        target_bom = target_by_id.get(source_bom["id"])
        # Los avisos de consola cubren las BoM activas; las archivadas se
        # revisan igualmente y quedan reflejadas en el CSV.
        if source_bom["active"]:
            analysis = analyze_name(
                source_bom["name"], bom_product_names(source_bom)
            )
            if analysis["match"] != "exact":
                warnings.append((source_bom, analysis))
        if not target_bom:
            continue
        analysis = analyze_name(source_bom["name"], bom_product_names(source_bom))
        if source_bom["product_tmpl_id"][0] != target_bom["product_tmpl_id"][0]:
            product_mismatch.append((source_bom, target_bom, analysis))
            continue
        plans.append(plan_bom(source_bom, target_bom, analysis, args.overwrite))

    pending = [plan for plan in plans if plan["status"] == "write"]
    limited = 0
    if args.limit and len(pending) > args.limit:
        limited = len(pending) - args.limit
        for plan in pending[args.limit:]:
            plan["status"] = "limited"
        pending = pending[: args.limit]

    source_only = [row for row in source_rows if row["id"] not in target_by_id]
    active_source_only = [row for row in source_only if row["active"]]
    target_only = [row for row in target_rows if row["id"] not in source_ids]
    hard_warnings = [
        (bom, analysis) for bom, analysis in warnings if analysis["match"] == "hard"
    ]
    soft_warnings = [
        (bom, analysis) for bom, analysis in warnings if analysis["match"] == "soft"
    ]
    archived_review = [
        plan
        for plan in plans
        if not plan["source"]["active"] and plan["analysis"]["match"] != "exact"
    ]

    log("BoM en origen:  {} ({} activas, {} archivadas)".format(
        len(source_rows),
        sum(1 for row in source_rows if row["active"]),
        sum(1 for row in source_rows if not row["active"]),
    ))
    log("BoM en destino: {} ({} activas, {} archivadas)".format(
        len(target_rows),
        sum(1 for row in target_rows if row["active"]),
        sum(1 for row in target_rows if not row["active"]),
    ))
    log("Emparejadas por id: {}".format(len(plans) + len(product_mismatch)))
    log("Activas en origen sin BoM en destino: {}".format(len(active_source_only)))
    log("BoM en destino sin BoM en origen: {}".format(len(target_only)))
    log("")

    if hard_warnings or soft_warnings:
        log(
            "AVISOS DE NOMBRE: {} BoM(s) con el nombre del producto distinto y "
            "{} con solo diferencias de formato".format(
                len(hard_warnings), len(soft_warnings)
            )
        )
        if hard_warnings:
            log("")
            log("  Nombre distinto del producto (revisar):")
            for source_bom, analysis in hard_warnings:
                target_bom = target_by_id.get(source_bom["id"])
                log(
                    "    BoM {} | {} | producto: {!r}".format(
                        source_bom["id"],
                        "activa" if source_bom["active"] else "archivada",
                        source_bom["product_tmpl_id"][1],
                    )
                )
                log("      nombre : {!r}".format(source_bom["name"]))
                log(
                    "      destino: {} | referencia calculada: {!r}".format(
                        "si" if target_bom else "NO EXISTE",
                        analysis["reference"],
                    )
                )
                log("      detalle: {}".format(warning_text(analysis)))
        if soft_warnings:
            log("")
            log("  Solo mayusculas, acentos o espacios (se puede ignorar):")
            for source_bom, analysis in soft_warnings:
                log(
                    "    BoM {} | {!r} | producto: {!r}".format(
                        source_bom["id"],
                        source_bom["name"],
                        source_bom["product_tmpl_id"][1],
                    )
                )
        if archived_review:
            log("")
            log(
                "  Ademas, {} BoM archivadas tienen el nombre distinto "
                "(detalle en --report-out).".format(len(archived_review))
            )
        log("")

    if product_mismatch:
        log(
            "ERROR: {} BoM(s) con el mismo id pero producto distinto en origen y "
            "destino; no se tocan:".format(len(product_mismatch))
        )
        for source_bom, target_bom, _analysis in product_mismatch:
            log(
                "  BoM {} | origen: {!r} | destino: {!r}".format(
                    source_bom["id"],
                    source_bom["product_tmpl_id"][1],
                    target_bom["product_tmpl_id"][1],
                )
            )
        log("")

    if active_source_only:
        log(
            "BoM activas en origen sin correspondencia en destino "
            "(no se pueden migrar):"
        )
        for source_bom in active_source_only:
            log(
                "  BoM {} | {!r} | producto: {!r}".format(
                    source_bom["id"],
                    source_bom["name"],
                    source_bom["product_tmpl_id"][1],
                )
            )
        log("")

    references = {}
    for plan in plans:
        references[plan["new_code"]] = references.get(plan["new_code"], 0) + 1
    log("Referencias calculadas ({} distintas):".format(len(references)))
    for reference, count in sorted(
        references.items(), key=lambda item: (-item[1], item[0])
    ):
        log("  {:>4}  {!r}".format(count, reference))
    log("")

    empty = [plan for plan in plans if plan["status"] == "empty"]
    already = [plan for plan in plans if plan["status"] == "already"]
    conflicts = [plan for plan in plans if plan["status"] == "conflict"]
    log("Resumen")
    log("  ya correctas:                    {}".format(len(already)))
    log("  sin texto extra (referencia vacia): {}".format(len(empty)))
    log("  a escribir:                      {}".format(len(pending) + limited))
    if limited:
        log("  limitadas por --limit:           {}".format(limited))
    log("  con otra referencia en destino:  {}".format(len(conflicts)))
    if conflicts:
        log("  (no se pisan sin --overwrite)")
    log("")

    if not pending:
        log("Nada que escribir.")
    elif not args.write:
        log(
            "Simulacion: se escribirian {} referencias. Repite con --write para "
            "aplicarlas.".format(len(pending))
        )
    else:
        log("Escribiendo {} referencias...".format(len(pending)))
        errors = []
        plans_by_target = {plan["target"]["id"]: plan for plan in pending}
        by_value = {}
        for plan in pending:
            by_value.setdefault(plan["new_code"], []).append(plan["target"]["id"])
        for value, ids in by_value.items():
            written, block_errors = write_chunks(target, ids, value)
            errors.extend(block_errors)
            written_ids = set(written)
            for plan in pending:
                if plan["new_code"] == value and plan["target"]["id"] in written_ids:
                    plan["written"] = True
            for record_id, _message in block_errors:
                plan = plans_by_target.get(record_id)
                if plan:
                    plan["write_error"] = True
        wrong, missing = verify_written(
            target, [plan for plan in pending if plan.get("written")]
        )
        for record_id in wrong + missing:
            plan = plans_by_target.get(record_id)
            if plan:
                plan["write_error"] = True
        log("  escritas:       {}".format(
            sum(1 for plan in pending if plan.get("written"))
        ))
        log("  errores:        {}".format(len(errors)))
        log("  aun distintas:  {}".format(len(wrong)))
        log("  no encontradas: {}".format(len(missing)))
        for record_id, message in errors:
            log("    FALLA id {}: {}".format(record_id, message))
        for record_id in wrong + missing:
            log("    REVISAR id {}".format(record_id))

        written_plans = [plan for plan in pending if plan.get("written")]
        if args.revert_out and written_plans:
            save_revert(args.revert_out, source, target, written_plans)
            log("  reversion:      {}".format(args.revert_out))

        if errors or wrong or missing:
            if args.report_out:
                save_report(
                    args.report_out,
                    build_report_rows(
                        source_rows,
                        target_by_id,
                        plans,
                        {source_bom["id"] for source_bom, _t, _a in product_mismatch},
                    ),
                )
            return 1

    if args.report_out:
        save_report(
            args.report_out,
            build_report_rows(
                source_rows,
                target_by_id,
                plans,
                {source_bom["id"] for source_bom, _t, _a in product_mismatch},
            ),
        )
        log("Informe: {}".format(args.report_out))

    log("")
    if hard_warnings:
        log(
            "Recordatorio: {} BoM(s) tienen el nombre del producto distinto; "
            "revisa la lista de avisos.".format(len(hard_warnings))
        )
    if product_mismatch:
        return 1
    if args.strict and hard_warnings:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(run())

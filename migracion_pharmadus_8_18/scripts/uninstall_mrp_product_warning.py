#!/usr/bin/env python3
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Desinstala mrp_product_warning y los modulos que dependen de el.

El aviso de produccion de Pharmadus ya vive en el campo
``product.template.pharmadus_production_warning`` de ``pharmadus_base``. El
modulo privado ``mrp_product_warning`` (Comunitea/pharmadus) es redundante y,
ademas, declara el antiguo ``production_warning``. Este script garantiza que
quede desinstalado en la base de destino.

Odoo desinstala tambien los modulos que dependen del modulo indicado
(``popup_warning2message`` en este caso). El script calcula esos dependientes
con ``ir.module.module.dependency``, los muestra y los verifica al terminar.

Sin ``--write`` solo simula. Con ``--write`` llama a
``button_immediate_uninstall`` (la misma via que usa el boton de la interfaz),
y comprueba despues que todos los modulos afectados quedan en estado
``uninstalled``. Es idempotente: si ya estan desinstalados no hace nada.

    # simulacion
    python3 migracion_pharmadus_8_18/scripts/uninstall_mrp_product_warning.py \
      --config migracion_pharmadus_8_18/config.json

    # escritura
    python3 migracion_pharmadus_8_18/scripts/uninstall_mrp_product_warning.py \
      --config migracion_pharmadus_8_18/config.json --write \
      --revert-out /home/odoo/revert/migracion_pharmadus/revert/redundant_modules.json
"""

import argparse
import json
import os
import sys
import time
import xmlrpc.client
from datetime import datetime, timezone

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PARENT_DIR = os.path.dirname(CURRENT_DIR)
if PARENT_DIR not in sys.path:
    sys.path.insert(0, PARENT_DIR)

from scripts.odoo_xmlrpc import OdooXmlRpcClient

ROOT_MODULES = ("mrp_product_warning",)
MODULE_FIELDS = ["id", "name", "state", "latest_version"]
UNINSTALL_STATES = ("installed", "to upgrade")


def log(message):
    print(message, flush=True)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description=(
            "Desinstala mrp_product_warning y los modulos que dependen de el "
            "en la base de destino."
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
        help="Desinstala los modulos. Sin esta opcion solo simula.",
    )
    parser.add_argument(
        "--revert-out",
        default="",
        help="Fichero JSON con los modulos desinstalados y su estado previo.",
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


def read_modules(client):
    return client.search_read(
        "ir.module.module",
        [],
        fields=MODULE_FIELDS,
        order="name",
    )


def read_dependencies(client):
    rows = client.search_read(
        "ir.module.module.dependency",
        [],
        fields=["module_id", "name"],
    )
    dependencies = {}
    for row in rows:
        module = row.get("module_id")
        if not module:
            continue
        dependencies.setdefault(module[0], set()).add(row["name"])
    return dependencies


def downstream_names(modules, dependencies):
    modules_by_id = {module["id"]: module["name"] for module in modules}
    names = {name for name in ROOT_MODULES if name in set(modules_by_id.values())}
    changed = True
    while changed:
        changed = False
        for module in modules:
            if module["name"] in names:
                continue
            deps = dependencies.get(module["id"], set())
            if deps & names:
                names.add(module["name"])
                changed = True
    return names


def print_modules(modules):
    log("  {:>5}  {:<32} {:<12} {}".format("id", "modulo", "estado", "version"))
    log("  " + "-" * 78)
    for module in modules:
        log(
            "  {:>5}  {:<32} {:<12} {}".format(
                module["id"],
                module["name"],
                module["state"] or "",
                module.get("latest_version") or "",
            )
        )


def write_revert(path, payload):
    directory = os.path.dirname(os.path.abspath(path))
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def run(argv=None):
    args = parse_args(argv)
    client = make_client(load_config(args.config))

    modules = read_modules(client)
    dependencies = read_dependencies(client)
    target_names = downstream_names(modules, dependencies)
    targets = [module for module in modules if module["name"] in target_names]
    active = [
        module
        for module in targets
        if module["state"] in UNINSTALL_STATES
    ]
    pending = [
        module
        for module in targets
        if module["state"] == "to install"
    ]

    log("Destino: {}".format(client.url))
    log("Base:    {}".format(client.db))
    log(
        "Modo:    {}".format(
            "ESCRITURA"
            if args.write
            else "SIMULACION (sin --write no se desinstala nada)"
        )
    )
    log("")
    log(
        "Modulos redundantes (mrp_product_warning y dependientes): {}".format(
            len(targets)
        )
    )
    print_modules(targets)
    log("")

    if not active:
        if pending:
            log(
                "Hay modulos pendientes de instalar ({}); revisa su estado "
                "antes de continuar.".format(
                    ", ".join(module["name"] for module in pending)
                )
            )
            return 1
        log(
            "mrp_product_warning y sus dependientes ya estan desinstalados. "
            "No hay nada que hacer."
        )
        return 0

    log(
        "Se desinstalaran: {}".format(
            ", ".join(module["name"] for module in active)
        )
    )
    log("")
    if not args.write:
        log("Simulacion: repite con --write para desinstalarlos.")
        return 0

    ids = [module["id"] for module in active]
    try:
        client.execute(
            "ir.module.module",
            "button_immediate_uninstall",
            ids,
        )
    except xmlrpc.client.Fault as exc:
        message = (exc.faultString or "").strip().splitlines()[-1]
        log("ERROR al desinstalar: {}".format(message))
        return 1
    except (OSError, xmlrpc.client.ProtocolError) as exc:
        # La desinstalacion recarga el registro y puede cortar la conexion.
        log("Aviso durante la desinstalacion: {}".format(exc))

    # El boton inmediato recarga el registro; se comprueba el estado real.
    time.sleep(2)
    after = read_modules(client)
    remaining = [
        module
        for module in after
        if module["name"] in target_names and module["state"] != "uninstalled"
    ]

    log("")
    log("Comprobacion tras desinstalar:")
    for module in after:
        if module["name"] in target_names:
            log(
                "  {}: {}".format(
                    module["name"],
                    module["state"],
                )
            )
    if remaining:
        log("ERROR: siguen sin estar desinstalados: {}".format(", ".join(
            module["name"] for module in remaining
        )))
        return 1

    if args.revert_out:
        write_revert(
            args.revert_out,
            {
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "target": {"url": client.url, "db": client.db},
                "root_modules": list(ROOT_MODULES),
                "uninstalled_modules": [
                    {
                        "name": module["name"],
                        "previous_state": module["state"],
                    }
                    for module in active
                ],
                "note": (
                    "Los modulos se pueden reinstalar con odoo -i, pero sus "
                    "propios datos no se recuperan con este JSON."
                ),
            },
        )
        log("Reversion guardada en: {}".format(args.revert_out))

    log("")
    log("OK: mrp_product_warning y sus dependientes quedan desinstalados.")
    return 0


if __name__ == "__main__":
    sys.exit(run())

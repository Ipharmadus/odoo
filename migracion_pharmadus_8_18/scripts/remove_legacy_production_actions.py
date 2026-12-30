#!/usr/bin/env python3
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Retira las acciones de servidor heredadas del menu de producciones.

En Odoo 8 la orden de fabricacion tenia acciones de servidor que avanzaban su
flujo antiguo (Ready, Realizada, Released, Final qty set, In production,
Esperando Materias Primas, Nuevo y Recomprobar disponibilidad). Al migrar,
esas acciones quedan como ``ir.actions.server`` enlazadas a ``mrp.production``
(``binding_model_id`` con ``binding_type = 'action'``), por lo que siguen
saliendo en el menu de acciones del formulario de produccion. Su codigo usa
``object``, ``cr`` y ``model.run([...])``, que no existen en Odoo 18: si se
pulsan, fallan.

Este script las retira por nombre normalizado (sin acentos, mayusculas ni
espacios sobrantes) y comprobando que pertenecen a ``mrp.production``. No toca
otras acciones de servidor del modelo. Antes de borrar una accion comprueba que
no la use ningun cron, automatizacion ni otra accion; si esta referenciada, la
omite y lo informa.

Con ``--write`` borra las acciones (``unlink``) y guarda su contenido completo
en un JSON de reversion para poder recrearlas. Sin ``--write`` solo simula. Es
idempotente: una segunda pasada no encuentra acciones que retirar. Solo escribe
en la base de destino del fichero de configuracion, por lo que sirve igual para
devel (``config.json``) que para Comunitea (``config.json.comunitea``).

    # simulacion
    python3 migracion_pharmadus_8_18/scripts/remove_legacy_production_actions.py \
      --config migracion_pharmadus_8_18/config.json

    # escritura, guardando la reversion
    python3 migracion_pharmadus_8_18/scripts/remove_legacy_production_actions.py \
      --config migracion_pharmadus_8_18/config.json --write \
      --revert-out /home/odoo/revert/legacy_production_actions.json
"""

import argparse
import json
import os
import sys
import unicodedata
import xmlrpc.client
from datetime import datetime, timezone

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PARENT_DIR = os.path.dirname(CURRENT_DIR)
if PARENT_DIR not in sys.path:
    sys.path.insert(0, PARENT_DIR)

from scripts.odoo_xmlrpc import OdooXmlRpcClient

MODEL = "ir.actions.server"
PRODUCTION_MODEL = "mrp.production"
ACTION_FIELDS = [
    "id",
    "name",
    "state",
    "usage",
    "code",
    "model_id",
    "binding_model_id",
    "binding_type",
    "binding_view_types",
    "child_ids",
    "base_automation_id",
    "groups_id",
    "sequence",
    "help",
]

# Nombres exactos de las acciones heredadas que aparecen en el menu de
# produccion. Se comparan normalizados para no depender de mayusculas, acentos
# ni espacios repetidos.
LEGACY_ACTION_NAMES = (
    '@ 2 - Avanzar flujo producción a "Ready"',
    '@ 6 - Avanzar flujo producción a "Realizada" (usar si devuelve y no avanza error min() arg )',
    '@ 5 - Avanzar flujo producción a "Released" (usar si no consume pero libera)',
    '@ 4 - Avanzar flujo producción a "Final qty set"',
    '@ 3 - Avanzar flujo producción a "In production"',
    '@ Avanzar flujo producción a "Esperando Materias Primas"',
    '@ Avanzar flujo producción a "Nuevo"',
    '@ 1 - Recomprobar disponibilidad',
)


def normalize(value):
    text = unicodedata.normalize("NFKD", value or "")
    text = "".join(char for char in text if not unicodedata.combining(char))
    return " ".join(text.lower().split())


LEGACY_ACTION_KEYS = {normalize(name) for name in LEGACY_ACTION_NAMES}


def log(message):
    print(message, flush=True)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description=(
            "Retira las acciones de servidor heredadas del menu de "
            "producciones."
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
        help="Borra las acciones. Sin esta opcion solo muestra la simulacion.",
    )
    parser.add_argument(
        "--action-ids",
        default="",
        help=(
            "Limita la pasada a estos ids de ir.actions.server, separados por "
            "comas."
        ),
    )
    parser.add_argument(
        "--revert-out",
        default="",
        help="Fichero JSON donde guardar las acciones borradas.",
    )
    return parser.parse_args(argv)


def parse_ids(raw_value):
    if not raw_value:
        return []
    return [int(item.strip()) for item in raw_value.split(",") if item.strip()]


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


def read_actions(client, action_ids):
    domain = [("model_id.model", "=", PRODUCTION_MODEL)]
    if action_ids:
        domain.append(("id", "in", action_ids))
    return client.search_read(
        MODEL,
        domain,
        fields=ACTION_FIELDS,
        order="id",
    )


def find_legacy_actions(actions):
    return [
        action
        for action in actions
        if normalize(action.get("name")) in LEGACY_ACTION_KEYS
    ]


def action_references(client, action):
    """Referencias que impedirian borrar la accion sin romper algo."""
    references = []
    if action.get("base_automation_id"):
        references.append(
            "automatizacion {}".format(action["base_automation_id"][1])
        )
    checks = (
        ("ir.cron", "ir_actions_server_id", "cron"),
        ("base.automation", "action_server_ids", "automatizacion"),
        ("ir.actions.server", "child_ids", "accion padre"),
    )
    for model, field, label in checks:
        count = client.execute(
            model,
            "search_count",
            [(field, "in", [action["id"]])],
        )
        if count:
            references.append("{} {}".format(label, count))
    return references


def print_actions(actions):
    log("  {:>5}  {:<32} {:<12} {}".format("id", "accion", "estado", "enlazada a"))
    log("  " + "-" * 100)
    for action in actions:
        binding = action.get("binding_model_id")
        binding_label = (
            "{} ({})".format(binding[1], binding[0]) if binding else "(sin enlazar)"
        )
        log(
            "  {:>5}  {:<32} {:<12} {}".format(
                action["id"],
                (action.get("name") or "")[:32],
                action.get("state") or "",
                binding_label,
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
    action_ids = parse_ids(args.action_ids)

    log("Destino: {}".format(client.url))
    log("Base:    {}".format(client.db))
    log(
        "Modo:    {}".format(
            "ESCRITURA" if args.write else "SIMULACION (sin --write no se borra nada)"
        )
    )

    actions = read_actions(client, action_ids)
    targets = find_legacy_actions(actions)
    log("")
    log(
        "Acciones de servidor en {}: {}".format(PRODUCTION_MODEL, len(actions))
    )
    if not targets:
        log(
            "No hay acciones heredadas del flujo de produccion: ya no quedan "
            "por retirar."
        )
        return 0

    log("")
    log(
        "Acciones heredadas del flujo de produccion en el menu: {}".format(
            len(targets)
        )
    )
    print_actions(targets)
    log("")

    if not args.write:
        log("Simulacion: repite con --write para borrarlas.")
        return 0

    deleted, skipped = [], []
    errors = 0
    for action in targets:
        references = action_references(client, action)
        if references:
            skipped.append((action, references))
            log(
                "  OMITIDA id {} ({}) porque la referencia: {}".format(
                    action["id"],
                    action.get("name"),
                    ", ".join(references),
                )
            )
            continue
        try:
            client.execute(MODEL, "unlink", [action["id"]])
        except xmlrpc.client.Fault as exc:
            errors += 1
            message = (exc.faultString or "").strip().splitlines()[-1]
            log("  FALLA id {}: {}".format(action["id"], message))
            continue
        deleted.append(action)

    if args.revert_out and deleted:
        write_revert(
            args.revert_out,
            {
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "target": {"url": client.url, "db": client.db},
                "model": MODEL,
                "production_model": PRODUCTION_MODEL,
                "deleted_actions": deleted,
            },
        )
        log("Reversion guardada en: {}".format(args.revert_out))

    # Comprobacion con el mismo menu que pide el cliente web.
    bindings = client.execute(
        "ir.actions.actions", "get_bindings", PRODUCTION_MODEL
    )
    action_menu = bindings.get("action", [])
    target_ids = {action["id"] for action in targets}
    remaining = [
        action for action in action_menu if action.get("id") in target_ids
    ]
    log("")
    log("Comprobacion tras borrar:")
    log("  borradas:           {}".format(len(deleted)))
    log("  omitidas por uso:   {}".format(len(skipped)))
    log("  errores:            {}".format(errors))
    log("  seleccionadas que siguen en el menu Action:  {}".format(len(remaining)))
    for action in remaining:
        log("    id {} ({})".format(action["id"], action["name"]))
    return 1 if (skipped or errors or remaining) else 0


if __name__ == "__main__":
    sys.exit(run())

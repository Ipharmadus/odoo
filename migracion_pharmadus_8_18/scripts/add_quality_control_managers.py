#!/usr/bin/env python3
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Anade a Sandra Garcia y Javier de Castro al grupo Control de calidad/Responsable.

El grupo es ``quality_control_oca.group_quality_control_manager`` («Quality
control / Manager»; en espanol, «Control de calidad / Responsable»). Con el
cambio de la vista de albaranes, ese grupo es el unico que puede validar una
transferencia interna cuya ubicacion de origen sea CY01/Control de calidad o
una sububicacion suya.

Solo escribe en la base de destino del fichero de configuracion (no lee el
origen): sirve igual para devel (``config.json``) que para Comunitea
(``config.json.comunitea``, PRODUCCION).

Por defecto simula. Es idempotente: solo escribe en los usuarios que aun no
tienen el grupo y, al final, relee ``groups_id`` y comprueba ``has_group``.

    # simulacion
    python3 migracion_pharmadus_8_18/scripts/add_quality_control_managers.py \
      --config migracion_pharmadus_8_18/config.json.comunitea

    # escritura contra Comunitea
    python3 migracion_pharmadus_8_18/scripts/add_quality_control_managers.py \
      --config migracion_pharmadus_8_18/config.json.comunitea --write \
      --revert-out /home/odoo/revert/quality_control_managers_20261219.json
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

GROUP_XMLID = "quality_control_oca.group_quality_control_manager"
GROUP_LABEL = "Control de calidad / Responsable"
USUARIOS = (
    "sandra.garcia@pharmadus.com",
    "javier.decastro@pharmadus.com",
)


def log(message):
    print(message, flush=True)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description=(
            "Anade a Sandra Garcia y Javier de Castro al grupo "
            "Control de calidad/Responsable (quality_control_oca.group_quality_control_manager)."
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
        "--revert-out",
        default="quality_control_managers_revert.json",
        help="Fichero JSON donde guardar los ids de los usuarios anadidos.",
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


def resolve_group(client):
    rows = client.search_read(
        "ir.model.data",
        [
            ("module", "=", "quality_control_oca"),
            ("name", "=", "group_quality_control_manager"),
        ],
        fields=["res_id"],
        limit=1,
    )
    if not rows:
        raise SystemExit(
            "No existe el grupo {}: falta el modulo quality_control_oca en la "
            "base de destino.".format(GROUP_XMLID)
        )
    group_id = rows[0]["res_id"]
    group = client.read("res.groups", [group_id], ["name", "full_name"])[0]
    return group_id, group.get("full_name") or group["name"]


def read_users(client):
    rows = client.search_read(
        "res.users",
        [("login", "in", list(USUARIOS))],
        fields=["id", "name", "login", "active", "groups_id"],
        context={"active_test": False},
        order="id",
    )
    by_login = {row["login"]: row for row in rows}
    missing = [login for login in USUARIOS if login not in by_login]
    if missing:
        raise SystemExit("No existen los usuarios: {}".format(", ".join(missing)))
    return [by_login[login] for login in USUARIOS]


def is_member(user, group_id):
    return group_id in (user.get("groups_id") or [])


def run(argv=None):
    args = parse_args(argv)
    client = make_client(load_config(args.config))
    group_id, group_name = resolve_group(client)
    users = read_users(client)

    log("Destino: {}".format(client.url))
    log("Base:    {}".format(client.db))
    log(
        "Modo:    {}".format(
            "ESCRITURA" if args.write else "SIMULACION (sin --write no se escribe nada)"
        )
    )
    log(
        "Grupo:   {} (id {}) -> {} / {}".format(
            GROUP_XMLID, group_id, GROUP_LABEL, group_name
        )
    )
    log("")
    pending = []
    for user in users:
        member = is_member(user, group_id)
        if not member:
            pending.append(user)
        log(
            "  {:<32} id {:>4}  {:<24}  {}".format(
                user["login"],
                user["id"],
                (user.get("name") or "")[:24],
                "YA ESTA" if member else ("ANADIR" if args.write else "ANADIRIA"),
            )
        )
        if not user.get("active"):
            log("    AVISO: el usuario esta archivado")

    log("")
    log(
        "{} usuarios: {} ya estan en el grupo, {} por anadir".format(
            len(users), len(users) - len(pending), len(pending)
        )
    )
    if not pending:
        log("Nada que hacer: los dos usuarios ya tienen el grupo.")
        return 0
    if not args.write:
        log("Simulacion: repite con --write para anadirlos al grupo.")
        return 0

    log("\nAnadiendo al grupo...")
    added = []
    errors = []
    for user in pending:
        try:
            client.write(
                "res.users",
                [user["id"]],
                {"groups_id": [(4, group_id)]},
            )
        except Exception as error:  # noqa: BLE001 - un fallo no debe ocultar el resto
            errors.append((user, str(error).splitlines()[0] or str(error)))
            log("  FALLA {}: {}".format(user["login"], errors[-1][1]))
            continue
        added.append(user)
        log("  ANADIDO {} (id {})".format(user["login"], user["id"]))

    after = {row["id"]: row for row in read_users(client)}
    log("\nComprobacion tras escribir:")
    failures = 0
    for user in users:
        row = after[user["id"]]
        direct = is_member(row, group_id)
        effective = bool(
            client.execute("res.users", "has_group", [user["id"]], GROUP_XMLID)
        )
        ok = direct and effective
        if not ok:
            failures += 1
        log(
            "  {:<32} id {:>4}  groups_id={}  has_group={}  {}".format(
                user["login"],
                user["id"],
                direct,
                effective,
                "OK" if ok else "FALLA",
            )
        )
    log("")
    log("  anadidos: {}".format(len(added)))
    log("  errores:  {}".format(len(errors)))
    log("  fallos de comprobacion: {}".format(failures))

    if added:
        path = os.path.abspath(args.revert_out)
        payload = {
            "generated": datetime.now().isoformat(timespec="seconds"),
            "database": client.db,
            "url": client.url,
            "group": {"id": group_id, "xmlid": GROUP_XMLID, "name": group_name},
            "users": [
                {"id": user["id"], "login": user["login"], "name": user.get("name")}
                for user in added
            ],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        log("  reversion (para quitar el grupo): {}".format(path))

    return 1 if (errors or failures) else 0


if __name__ == "__main__":
    sys.exit(run())

#!/usr/bin/env python3
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Configura una sola vez los grupos de los menus Almacen > Informes.

Objetivo:
- Almacen > Informes (stock.menu_warehouse_report) y su hijo Inventario
  (stock.menu_valuation) deben ser visibles tambien para el grupo
  stock.group_stock_user (Almacen / Usuario), sin dar de alta a nadie en
  stock.group_stock_manager (Almacen / Responsable).
- El resto de hijos de Almacen > Informes (Stock, Movimientos de producto,
  Movimientos de existencias y Valoracion del inventario) solo se muestran a
  stock.group_stock_manager, para que a los usuarios normales del almacen solo
  les aparezca el menu Inventario.

Es una configuracion de datos (ir.ui.menu.groups_id), no un cambio de modulo.
Solo escribe en la base de destino del fichero de configuracion. Simula por
defecto, es idempotente y guarda la reversion en JSON.

    python3 migracion_pharmadus_8_18/scripts/configure_stock_report_menus.py \
      --config migracion_pharmadus_8_18/config.json.comunitea

    python3 migracion_pharmadus_8_18/scripts/configure_stock_report_menus.py \
      --config migracion_pharmadus_8_18/config.json.comunitea --write \
      --revert-out /home/odoo/revert/stock_report_menu_groups_20261219.json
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

USER_GROUP_XMLID = "stock.group_stock_user"
MANAGER_GROUP_XMLID = "stock.group_stock_manager"

# Menus que se abren tambien a los usuarios del almacen (se anade su grupo).
USER_GROUP_MENUS = (
    ("stock.menu_warehouse_report", "Almacén > Informes"),
    ("stock.menu_valuation", "Almacén > Informes > Inventario"),
)

# Resto de informes: solo para Almacén / Responsable.
MANAGER_ONLY_MENUS = (
    ("stock.menu_product_stock", "Almacén > Informes > Stock"),
    ("stock.stock_move_line_menu", "Almacén > Informes > Movimientos de producto"),
    ("stock.stock_move_menu", "Almacén > Informes > Movimientos de existencias"),
    (
        "stock_account.menu_valuation",
        "Almacén > Informes > Valoración del inventario",
    ),
)


def log(message):
    print(message, flush=True)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description=(
            "Configura los grupos de los menus Almacén > Informes para que los "
            "usuarios del almacén vean solo Inventario."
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
        default="stock_report_menu_groups_revert.json",
        help="Fichero JSON donde guardar los grupos anteriores de los menus cambiados.",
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


def resolve_xmlid(client, model, xmlid):
    module, name = xmlid.split(".", 1)
    rows = client.search_read(
        "ir.model.data",
        [("module", "=", module), ("name", "=", name), ("model", "=", model)],
        fields=["res_id"],
        limit=1,
    )
    if not rows:
        raise SystemExit("No existe {} en la base de destino.".format(xmlid))
    return rows[0]["res_id"]


def read_groups(client, group_ids):
    """Devuelve {id: nombre} para poder mostrar los grupos legibles."""
    if not group_ids:
        return {}
    rows = client.read("res.groups", sorted(group_ids), ["full_name"])
    return {row["id"]: row.get("full_name") or str(row["id"]) for row in rows}


def main(argv=None):
    args = parse_args(argv)
    config = load_config(args.config)
    client = make_client(config)

    user_group_id = resolve_xmlid(client, "res.groups", USER_GROUP_XMLID)
    manager_group_id = resolve_xmlid(client, "res.groups", MANAGER_GROUP_XMLID)

    menus = []
    for xmlid, label in USER_GROUP_MENUS + MANAGER_ONLY_MENUS:
        menu_id = resolve_xmlid(client, "ir.ui.menu", xmlid)
        current = set(
            client.read("ir.ui.menu", [menu_id], ["groups_id"])[0]["groups_id"]
        )
        if any(xmlid == item[0] for item in USER_GROUP_MENUS):
            desired = current | {user_group_id}
            action = "anadir Almacén/Usuario"
        else:
            desired = {manager_group_id}
            action = "dejar solo Almacén/Responsable"
        menus.append(
            {
                "id": menu_id,
                "xmlid": xmlid,
                "label": label,
                "before": sorted(current),
                "after": sorted(desired),
                "changed": current != desired,
                "action": action,
            }
        )

    group_names = read_groups(
        client, {user_group_id, manager_group_id}.union(
            *(set(menu["before"]) | set(menu["after"]) for menu in menus)
        )
    )
    log("Destino: {}".format(client.url))
    log("Base:    {}".format(client.db))
    log(
        "Modo:    {}".format(
            "ESCRITURA" if args.write else "SIMULACION (sin --write no se escribe nada)"
        )
    )
    log(
        "Grupos:  {} (id {}), {} (id {})".format(
            USER_GROUP_XMLID, user_group_id, MANAGER_GROUP_XMLID, manager_group_id
        )
    )
    log("")
    pending = [menu for menu in menus if menu["changed"]]
    for menu in menus:
        status = "CAMBIAR" if menu["changed"] else "YA ESTA"
        if args.write and menu["changed"]:
            status = "ESCRIBIR"
        log(
            "  {:<8} [{:>4}] {:<50} {} -> {}  {}".format(
                status,
                menu["id"],
                menu["label"],
                menu["before"],
                menu["after"],
                menu["action"],
            )
        )
        if menu["changed"]:
            log(
                "           {} => {}".format(
                    [group_names.get(gid, gid) for gid in menu["before"]],
                    [group_names.get(gid, gid) for gid in menu["after"]],
                )
            )

    log("")
    log(
        "{} menus: {} ya estan correctos, {} por cambiar".format(
            len(menus), len(menus) - len(pending), len(pending)
        )
    )
    if not pending:
        log("Nada que hacer.")
        return 0
    if not args.write:
        log("Simulacion: repite con --write para aplicar los cambios.")
        return 0

    errors = []
    written = []
    for menu in pending:
        try:
            client.write(
                "ir.ui.menu",
                [menu["id"]],
                {"groups_id": [(6, 0, menu["after"])]},
            )
        except Exception as error:  # noqa: BLE001 - sigue con el resto
            errors.append((menu["xmlid"], str(error).splitlines()[0] or str(error)))
            log("  FALLA {}: {}".format(menu["xmlid"], errors[-1][1]))
            continue
        written.append(menu)

    log("")
    log("Comprobacion tras escribir:")
    failures = 0
    for menu in menus:
        current = set(
            client.read("ir.ui.menu", [menu["id"]], ["groups_id"])[0]["groups_id"]
        )
        ok = sorted(current) == menu["after"]
        if not ok:
            failures += 1
        log(
            "  {:<50} id={:<4} groups_id={} {}".format(
                menu["label"], menu["id"], sorted(current), "OK" if ok else "FALLA"
            )
        )
    log("")
    log("  menus cambiados: {}".format(len(written)))
    log("  errores:         {}".format(len(errors)))
    log("  fallos:          {}".format(failures))

    if written:
        path = os.path.abspath(args.revert_out)
        payload = {
            "generated": datetime.now().isoformat(timespec="seconds"),
            "database": client.db,
            "url": client.url,
            "groups": {
                USER_GROUP_XMLID: user_group_id,
                MANAGER_GROUP_XMLID: manager_group_id,
            },
            "menus": [
                {
                    "id": menu["id"],
                    "xmlid": menu["xmlid"],
                    "label": menu["label"],
                    "before": menu["before"],
                    "after": menu["after"],
                }
                for menu in written
            ],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        log("  reversion: {}".format(path))

    return 1 if (errors or failures) else 0


if __name__ == "__main__":
    sys.exit(main())

# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Crea los marcadores de la web (modulo `bookmark`) y filtros que usa almacen.

No migra nada de otra base: los marcadores estan definidos aqui, con sus chips
de busqueda, y se crean tal cual en la base que se indique (por defecto
produccion). Asi no depende de que devel tenga esos marcadores ni de que sus
ids coincidan.

  - Quants: stock.quant, accion stock.dashboard_open_quants, con filtro por
    ubicacion (control de calidad, devoluciones y rechazado) y agrupado por
    ubicacion. Para sandra.garcia y javier.decastro.
  - Movimientos pendientes: stock.move.line, accion stock.stock_move_line_action,
    menu stock.menu_stock_root, con filtro "Pendiente", agrupado por ubicacion y
    el mismo filtro de ubicaciones sobre la ubicacion de origen. Para
    sandra.garcia y javier.decastro.
  - Expediciones pendientes: stock.picking, accion
    stock.action_picking_tree_outgoing (Operaciones de almacen > Entregas), con
    un unico chip de tipo "favorite" que aplica el filtro (ir.filters)
    "Expediciones pendientes": salidas que no estan hechas ni canceladas. Para
    montse.garcia, diego.garcia y soraya.moreno.
  - Hoja Transportista: stock.picking, accion
    pharmadus_stock_shipping.action_pharmadus_expeditions (Operaciones de
    almacen > Expediciones), con los chips "No enviadas", agrupado por "Dia"
    (dateGroupBy date_done) y por "Transportista" (carrier_id). Para
    montse.garcia, diego.garcia y soraya.moreno.
  - Filtro por defecto "Por defecto" del Resumen de inventario
    (/odoo/inventory, accion stock.stock_picking_type_action): deja solo las
    tarjetas "Consumo para uso interno", "Devoluciones de Material" y
    "Descuadres de Inventario". Para montse.garcia, diego.garcia y
    soraya.moreno.
  - Filtro por defecto "Entregas" del listado de Entregas (/odoo/deliveries,
    accion stock.action_picking_tree_outgoing): salidas confirmadas, en espera
    o asignadas. Para montse.garcia, diego.garcia y soraya.moreno.
  - Filtros de stock.quant para la accion stock.dashboard_open_quants
    ("Update Quantity", /odoo/action-2540): "Quants" (por defecto; las mismas
    tres ubicaciones que el marcador del mismo nombre) y "Ubicaciones internas"
    (todos los quants de ubicaciones internas), agrupados por ubicacion. Para
    sandra.garcia y javier.decastro.
  - Filtro guardado "Movimientos pendientes" de stock.move.line para la accion
    stock.stock_move_line_action ("Moves History", /odoo/action-2338): el
    mismo filtro de ubicaciones sobre picking_location_id y los estados que no
    sean done, draft ni cancel; agrupado por location_id y ordenado por id
    descendente. Para sandra.garcia y javier.decastro.

Las ubicaciones se buscan por nombre completo en la base de destino, porque sus
ids no tienen por que coincidir entre bases (en produccion CY01/Rechazado
Calidad es 263 y en desarrollo 260).

Los chips de `search.history` se crean con el usuario destinatario: la regla de
registro del modulo solo los muestra a los de su lista, y sin eso el marcador se
abriria sin filtros. Igual pasa con el filtro por defecto: `ir.filters` es
privado de cada usuario (`user_id`) y el chip "favorite" apunta a ese registro
por `favorite_id`, asi que cada usuario necesita el suyo.

Es idempotente: si el usuario ya tiene el marcador (mismo nombre y accion) se
salta y solo completa lo que falte (chips sin enlazar); si el filtro por defecto
ya existe y coincide no se toca, y si no coincide se corrige.

    python3 migracion_pharmadus_8_18/scripts/create_bookmarks.py
    python3 migracion_pharmadus_8_18/scripts/create_bookmarks.py --write
    python3 migracion_pharmadus_8_18/scripts/create_bookmarks.py \\
        --user diego.garcia@pharmadus.com --write
"""

import argparse
import json
import os
import sys

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PARENT_DIR = os.path.dirname(CURRENT_DIR)
if PARENT_DIR not in sys.path:
    sys.path.insert(0, PARENT_DIR)

from scripts.odoo_xmlrpc import OdooXmlRpcClient

USUARIO_SANDRA = "sandra.garcia@pharmadus.com"
USUARIO_JAVIER = "javier.decastro@pharmadus.com"
USUARIO_MONTSE = "montse.garcia@pharmadus.com"
USUARIO_DIEGO = "diego.garcia@pharmadus.com"
USUARIO_SORAYA = "soraya.moreno@pharmadus.com"

UBICACION_CALIDAD = "CY01/Control de calidad"
UBICACION_DEVOLUCIONES = "CY01/Devoluciones de Material"
UBICACION_RECHAZADO = "CY01/Rechazado Calidad"

# Dominio de las chips "custom", tal y como lo guarda el modulo, con las
# ubicaciones por nombre: se resuelven al crear.
PLANTILLA_DOMINIO = (
    '["|", ("%s", "=", {calidad}), ("%s", "in", [{devoluciones}, {rechazado}])]'
)

# Filtro (ir.filters) del marcador "Expediciones pendientes". Se copia tal
# cual del que crea la interfaz en Operaciones de almacen > Entregas con
# "guardar busqueda actual": dominio, contexto y orden van como los guarda
# Odoo, no como los escribe el usuario. No es el filtro por defecto de
# Entregas: ese es FILTRO_ENTREGAS; este queda para el chip "favorite".
FILTRO_EXPEDICIONES = {
    "name": "Expediciones pendientes",
    "domain": (
        '["&", ("picking_type_code", "=", "outgoing"),'
        ' ("state", "not in", ["done", "cancel"])]'
    ),
    "context": "{'group_by': []}",
    "sort": '["name"]',
    "is_default": False,
}

# Filtro por defecto del Resumen de inventario (/odoo/inventory, accion
# stock.stock_picking_type_action). Se copia del "Por defecto" de
# montse.garcia sin la tarjeta Recepciones: deja solo esas tres tarjetas de
# tipos de operacion.
FILTRO_INVENTARIO = {
    "name": "Por defecto",
    "model": "stock.picking.type",
    "action": "stock.stock_picking_type_action",
    "domain": (
        '["|", "|", ("name", "=", "Consumo para uso interno"),'
        ' ("name", "=", "Devoluciones de Material"),'
        ' ("name", "=", "Descuadres de Inventario")]'
    ),
    "context": "{'group_by': []}",
    "sort": "[]",
    "is_default": True,
}

# Filtro por defecto de Entregas (/odoo/deliveries, accion
# stock.action_picking_tree_outgoing). Se copia del "Entregas" de
# montse.garcia: salidas confirmadas, en espera o asignadas.
FILTRO_ENTREGAS = {
    "name": "Entregas",
    "model": "stock.picking",
    "action": "stock.action_picking_tree_outgoing",
    "domain": (
        '["&", ("picking_type_code", "=", "outgoing"), "|",'
        ' ("state", "in", ("confirmed", "waiting")),'
        ' ("state", "=", "assigned")]'
    ),
    "context": "{'group_by': []}",
    "sort": '["name"]',
    "is_default": True,
}

# Filtros de stock.quant para la accion stock.dashboard_open_quants
# ("Update Quantity", /odoo/action-2540), creados por Sandra el 2026-12-19.
# "Quants" es el filtro por defecto y usa las mismas tres ubicaciones que el
# marcador del mismo nombre; los ids se resuelven por complete_name.
FILTRO_QUANTS = {
    "name": "Quants",
    "model": "stock.quant",
    "action": "stock.dashboard_open_quants",
    "context": "{'group_by': ['location_id']}",
    "sort": "[]",
    "is_default": True,
}

FILTRO_UBICACIONES_INTERNAS = {
    "name": "Ubicaciones internas",
    "model": "stock.quant",
    "action": "stock.dashboard_open_quants",
    "domain": '[("location_id.usage", "=", "internal")]',
    "context": "{'group_by': ['location_id']}",
    "sort": "[]",
    "is_default": False,
}

# Filtro guardado "Movimientos pendientes" de stock.move.line para la accion
# stock.stock_move_line_action ("Moves History", /odoo/action-2338). Lo creo
# Sandra el 2026-12-19. Es el filtro por defecto de esa accion.
FILTRO_MOVIMIENTOS_PENDIENTES = {
    "name": "Movimientos pendientes",
    "model": "stock.move.line",
    "action": "stock.stock_move_line_action",
    "context": "{'group_by': ['location_id']}",
    "sort": '["id desc"]',
    "is_default": True,
}

# Filtros (ir.filters) que no dependen de un chip de un marcador: se aplican
# al abrir la accion o se guardan en la busqueda. `ir.filters` es privado de
# cada usuario, asi que se crea uno por persona.
FILTROS_DEFECTO = [
    {
        "users": [USUARIO_MONTSE, USUARIO_DIEGO, USUARIO_SORAYA],
        "filter": FILTRO_INVENTARIO,
    },
    {
        "users": [USUARIO_MONTSE, USUARIO_DIEGO, USUARIO_SORAYA],
        "filter": FILTRO_ENTREGAS,
    },
    {
        "users": [USUARIO_SANDRA, USUARIO_JAVIER],
        "filter": FILTRO_QUANTS,
        "domain_builder": "quants",
    },
    {
        "users": [USUARIO_SANDRA, USUARIO_JAVIER],
        "filter": FILTRO_UBICACIONES_INTERNAS,
    },
    {
        "users": [USUARIO_SANDRA, USUARIO_JAVIER],
        "filter": FILTRO_MOVIMIENTOS_PENDIENTES,
        "domain_builder": "movimientos_pendientes",
    },
]

# Cada marcador lleva su propia vista de busqueda: `stock.picking` tiene dos
# acciones distintas (Entregas y Expediciones) y cada una usa la suya.
MARCARDORES = [
    {
        "name": "Quants",
        "users": [USUARIO_SANDRA, USUARIO_JAVIER],
        "model": "stock.quant",
        "view_type": "list",
        "action": "stock.dashboard_open_quants",
        "search_view": "stock.quant_search_view",
        "menu": False,
        "chips": [
            {
                "type": "filter",
                "name": False,
                "custom": True,
                "description": (
                    "Ubicación ➔ Ubicación padre = CY01/Control de calidad o "
                    "Ubicación está en ( CY01/Devoluciones de Material , "
                    "CY01/Rechazado Calidad )"
                ),
                "campo_padre": "location_id.location_id",
                "campo": "location_id",
            },
            {
                "type": "groupBy",
                "name": "location_id",
                "custom": False,
                "description": "Ubicación",
            },
        ],
    },
    {
        "name": "Movimientos pendientes",
        "users": [USUARIO_SANDRA, USUARIO_JAVIER],
        "model": "stock.move.line",
        "view_type": "list",
        "action": "stock.stock_move_line_action",
        "search_view": "stock.stock_move_line_view_search",
        "menu": "stock.menu_stock_root",
        "chips": [
            {
                "type": "filter",
                "name": "todo",
                "custom": False,
                "description": "Pendiente",
            },
            {
                "type": "groupBy",
                "name": "location_id",
                "custom": False,
                "description": "Ubicación",
            },
            {
                "type": "filter",
                "name": False,
                "custom": True,
                "description": (
                    "Ubicación de origen ➔ Ubicación padre = CY01/Control de "
                    "calidad o Ubicación de origen está en ( CY01/Devoluciones "
                    "de Material , CY01/Rechazado Calidad )"
                ),
                "campo_padre": "picking_location_id.location_id",
                "campo": "picking_location_id",
            },
        ],
    },
    {
        "name": "Expediciones pendientes",
        "users": [USUARIO_MONTSE, USUARIO_DIEGO, USUARIO_SORAYA],
        "model": "stock.picking",
        "view_type": "list",
        "action": "stock.action_picking_tree_outgoing",
        "search_view": "stock.view_picking_internal_search",
        "menu": "stock.menu_stock_root",
        "chips": [
            {
                "type": "favorite",
                "filter": FILTRO_EXPEDICIONES,
            },
        ],
    },
    {
        "name": "Hoja Transportista",
        "users": [USUARIO_MONTSE, USUARIO_DIEGO, USUARIO_SORAYA],
        "model": "stock.picking",
        "view_type": "list",
        "action": "pharmadus_stock_shipping.action_pharmadus_expeditions",
        "search_view": "pharmadus_stock_shipping.view_pharmadus_expeditions_search",
        "menu": "pharmadus_stock_shipping.menu_pharmadus_expeditions",
        "chips": [
            {
                "type": "filter",
                "name": "filter_not_sent",
                "custom": False,
                "description": "No enviadas",
            },
            {
                "type": "dateGroupBy",
                "name": "date_done",
                "custom": False,
                "description": "Día",
                "value": {"intervalId": "day"},
            },
            {
                "type": "groupBy",
                "name": "carrier_id",
                "custom": False,
                "description": "Transportista",
            },
        ],
    },
]


def log(message):
    print(message, flush=True)


def empty_created():
    return {"bookmarks": [], "filters": [], "chips": []}


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description=(
            "Crea los marcadores de almacen (Quants, Movimientos, Expediciones "
            "pendientes y Hoja Transportista)."
        )
    )
    parser.add_argument(
        "--target",
        default=os.path.join(PARENT_DIR, "config.json.comunitea"),
        help="Configuracion de la base donde se crean (por defecto, produccion).",
    )
    parser.add_argument(
        "--user",
        action="append",
        default=[],
        help=(
            "Login al que limitar la pasada; se puede repetir. Sin esta opcion se "
            "crean todos los marcadores para los usuarios fijados en el script."
        ),
    )
    parser.add_argument("--write", action="store_true", help="Escribe los marcadores.")
    parser.add_argument(
        "--revert-out",
        default="",
        help="Fichero JSON con los ids creados, para poder borrarlos.",
    )
    return parser.parse_args(argv)


def load_config(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def m2o_id(value):
    return value[0] if isinstance(value, (list, tuple)) and value else False


def chip_description(chip):
    """Descripcion del chip: los favoritos la toman de su filtro."""
    if chip["type"] == "favorite":
        return chip["filter"]["name"]
    return chip["description"]


def find_user(client, login):
    users = client.search_read("res.users", [("login", "=", login)], fields=["login"])
    if not users:
        raise SystemExit("No existe el usuario {}".format(login))
    return users[0]


def resolve_xmlid(client, xmlid):
    if not xmlid:
        return False
    module, name = xmlid.split(".", 1)
    rows = client.search_read(
        "ir.model.data",
        [("module", "=", module), ("name", "=", name)],
        fields=["res_id"],
        limit=1,
    )
    return rows[0]["res_id"] if rows else False


def find_location(client, complete_name):
    rows = client.search_read(
        "stock.location", [("complete_name", "=", complete_name)], fields=["id"]
    )
    if not rows:
        raise SystemExit("No existe la ubicación {}".format(complete_name))
    return rows[0]["id"]


def build_domain(client, campo_padre, campo):
    ubicaciones = {
        "calidad": find_location(client, UBICACION_CALIDAD),
        "devoluciones": find_location(client, UBICACION_DEVOLUCIONES),
        "rechazado": find_location(client, UBICACION_RECHAZADO),
    }
    dominio = (PLANTILLA_DOMINIO % (campo_padre, campo)).format(**ubicaciones)
    return json.dumps({"domain": dominio}, ensure_ascii=False)


def quants_filter_domain(client):
    """Dominio de "Quants" para stock.quant con las ubicaciones por nombre."""
    return (
        '["|", ("location_id.location_id", "=", {calidad}),'
        ' ("location_id", "in", [{devoluciones}, {rechazado}])]'
    ).format(
        calidad=find_location(client, UBICACION_CALIDAD),
        devoluciones=find_location(client, UBICACION_DEVOLUCIONES),
        rechazado=find_location(client, UBICACION_RECHAZADO),
    )


def movimientos_pendientes_filter_domain(client):
    """Dominio de "Movimientos pendientes" con las tres ubicaciones por nombre."""
    return (
        '["&", "|", ("picking_location_id.location_id", "=", {calidad}),'
        ' ("picking_location_id", "in", [{devoluciones}, {rechazado}]),'
        ' ("state", "not in", ["done", "draft", "cancel"])]'
    ).format(
        calidad=find_location(client, UBICACION_CALIDAD),
        devoluciones=find_location(client, UBICACION_DEVOLUCIONES),
        rechazado=find_location(client, UBICACION_RECHAZADO),
    )


def chip_value(client, chip):
    """Valor con el que el modulo guarda el chip (`search.history.value`)."""
    if chip.get("campo"):
        return build_domain(client, chip["campo_padre"], chip["campo"])
    if "value" in chip:
        # Los dateGroupBy guardan el intervalo, p. ej. {"intervalId": "day"}.
        return json.dumps(chip["value"])
    return "{}"


def favorite_domain(user, marcador, favorito, action_id):
    return [
        ("name", "=", favorito["name"]),
        ("model_id", "=", marcador["model"]),
        ("user_id", "=", user["id"]),
        ("action_id", "=", action_id),
    ]


def find_favorite(client, user, marcador, favorito, action_id):
    rows = client.search_read(
        "ir.filters",
        favorite_domain(user, marcador, favorito, action_id),
        fields=["id", "domain", "context", "sort", "is_default"],
        limit=1,
    )
    return rows[0] if rows else False


def disable_other_defaults(client, vals, exclude_id=False):
    """Deja un solo filtro por defecto por usuario, modelo y accion.

    Es lo que hace `ir.filters.create_or_replace` al marcar "filtro por
    defecto" en la interfaz: el nuevo apaga los anteriores del mismo usuario.
    """
    if not vals.get("is_default"):
        return
    domain = [
        ("model_id", "=", vals["model_id"]),
        ("user_id", "=", vals["user_id"]),
        ("action_id", "=", vals["action_id"]),
        ("is_default", "=", True),
    ]
    if exclude_id:
        domain.append(("id", "!=", exclude_id))
    otros = client.search("ir.filters", domain)
    if otros:
        client.write("ir.filters", otros, {"is_default": False})
        log("  APAGADO  filtro por defecto anterior en ir.filters {}".format(otros))


def ensure_favorite(client, user, marcador, favorito, action_id, write, created):
    """Crea o corrige el filtro por defecto (ir.filters) del usuario."""
    vals = {
        "name": favorito["name"],
        "model_id": marcador["model"],
        "user_id": user["id"],
        "action_id": action_id,
        "domain": favorito["domain"],
        "context": favorito["context"],
        "sort": favorito["sort"],
        "is_default": bool(favorito.get("is_default")),
    }
    actual = find_favorite(client, user, marcador, favorito, action_id)
    if actual:
        iguales = all(
            actual[campo] == vals[campo]
            for campo in ("domain", "context", "sort", "is_default")
        )
        if iguales:
            log(
                "  YA ESTA  filtro {!r} (id {})".format(
                    vals["name"], actual["id"]
                )
            )
            return actual["id"]
        log(
            "  {:<9} filtro {!r} (id {})".format(
                "ACTUALIZAR" if write else "ACTUALIZARIA", vals["name"], actual["id"]
            )
        )
        if not write:
            return actual["id"]
        disable_other_defaults(client, vals, exclude_id=actual["id"])
        client.write(
            "ir.filters",
            [actual["id"]],
            {campo: vals[campo] for campo in ("domain", "context", "sort", "is_default")},
        )
        created["filters"].append(actual["id"])
        return actual["id"]

    log(
        "  {:<9} filtro {!r} (modelo {}, accion {})".format(
            "ESCRIBIR" if write else "ESCRIBIRIA",
            vals["name"],
            vals["model_id"],
            action_id,
        )
    )
    if not write:
        return False
    disable_other_defaults(client, vals)
    filter_id = client.execute("ir.filters", "create", vals)
    created["filters"].append(filter_id)
    return filter_id


def ensure_user_default_filters(client, user, write, created):
    """Crea los filtros que no dependen de un chip de marcador."""
    login = user["login"]
    for entry in FILTROS_DEFECTO:
        if login not in entry["users"]:
            continue
        filtro = entry["filter"]
        if entry.get("domain_builder") == "quants":
            filtro = dict(filtro)
            filtro["domain"] = quants_filter_domain(client)
        elif entry.get("domain_builder") == "movimientos_pendientes":
            filtro = dict(filtro)
            filtro["domain"] = movimientos_pendientes_filter_domain(client)
        model = client.search_read(
            "ir.model", [("model", "=", filtro["model"])], fields=["id"], limit=1
        )
        if not model:
            log(
                "  OMITIDO filtro {!r}: no existe el modelo {}".format(
                    filtro["name"], filtro["model"]
                )
            )
            continue
        action_id = resolve_xmlid(client, filtro["action"])
        if not action_id:
            log(
                "  OMITIDO filtro {!r}: no existe la accion {}".format(
                    filtro["name"], filtro["action"]
                )
            )
            continue
        ensure_favorite(
            client,
            user,
            {"model": filtro["model"]},
            filtro,
            action_id,
            write,
            created,
        )


def chip_values(client, user, marcador, chip, model_id, search_view_id, favorite_id=False):
    """Valores con los que el modulo guarda un chip de `search.history`."""
    if chip["type"] == "favorite":
        favorito = chip["filter"]
        return {
            "model": marcador["model"],
            "model_id": model_id,
            "search_view_id": search_view_id,
            "type": "favorite",
            "name": False,
            "favorite_id": favorite_id,
            "description": favorito["name"],
            "custom": False,
            "value": "{}",
            # El modulo guarda json.dumps(None), o sea la cadena "null".
            "options_params": "null",
            "use_in_bookmark": True,
            "active": True,
            "user_ids": [(6, 0, [user["id"]])],
        }
    return {
        "model": marcador["model"],
        "model_id": model_id,
        "search_view_id": search_view_id,
        "type": chip["type"],
        "name": chip["name"] or False,
        "description": chip["description"],
        "custom": chip["custom"],
        "value": chip_value(client, chip),
        "options_params": "null",
        "use_in_bookmark": True,
        "active": True,
        "user_ids": [(6, 0, [user["id"]])],
    }


def find_chip(client, user, marcador, chip, search_view_id, values, favorite_id=False):
    domain = [
        ("model", "=", marcador["model"]),
        ("search_view_id", "=", search_view_id),
        ("type", "=", chip["type"]),
        ("value", "=", values["value"]),
        # El chip es de cada usuario: el mismo filtro puede tener uno por
        # persona (cada uno con su `user_ids`), y no se comparten.
        ("user_ids", "in", [user["id"]]),
    ]
    if chip["type"] == "favorite":
        domain.append(("favorite_id", "=", favorite_id))
    else:
        domain.append(("name", "=", chip.get("name") or False))
    rows = client.search_read(
        "search.history",
        domain,
        fields=["id", "user_ids", "active"],
        limit=1,
    )
    return rows[0] if rows else False


def ensure_chip_user(client, chip_row, user, write):
    """Completa el chip para el usuario, sin tocar `use_in_bookmark`.

    `use_in_bookmark` no decide si el chip se aplica al abrir el marcador (eso
    lo hace `suggest_ids`): el modulo lo usa para saber si el chip es exclusivo
    de un marcador y puede borrarse con el. Los chips compartidos por dos
    marcadores (como los de Montse) van a False, y forzarlo a True haria que
    borrar uno se llevase los chips del otro.
    """
    valores = {}
    if user["id"] not in chip_row["user_ids"]:
        valores["user_ids"] = [(4, user["id"])]
    if not chip_row["active"]:
        valores["active"] = True
    if not valores:
        return
    log(
        "  {:<9} chip id {} al usuario {}".format(
            "COMPLETAR" if write else "COMPLETARIA", chip_row["id"], user["login"]
        )
    )
    if write:
        client.write("search.history", [chip_row["id"]], valores)


def ensure_existing_bookmark(
    client, user, marcador, action_id, search_view_id, model_id, bookmark, write
):
    """Marcador ya creado: solo completa chips que falten por enlazar."""
    for chip in marcador["chips"]:
        favorite_id = False
        if chip["type"] == "favorite":
            actual = find_favorite(client, user, marcador, chip["filter"], action_id)
            if not actual:
                log(
                    "  FALTA    filtro por defecto {!r}; el marcador existe, "
                    "no se crea (revisar a mano)".format(chip["filter"]["name"])
                )
                continue
            favorite_id = actual["id"]
        values = chip_values(
            client, user, marcador, chip, model_id, search_view_id, favorite_id
        )
        row = find_chip(client, user, marcador, chip, search_view_id, values, favorite_id)
        if not row:
            log(
                "  FALTA    chip {!r}; el marcador existe, no se crea "
                "(revisar a mano)".format(chip_description(chip))
            )
            continue
        ensure_chip_user(client, row, user, write)
        if row["id"] in bookmark["suggest_ids"]:
            continue
        log(
            "  {:<9} enlazar chip id {} a {!r}".format(
                "ENLAZAR" if write else "ENLAZARIA", row["id"], marcador["name"]
            )
        )
        if write:
            client.write(
                "res.bookmark", [bookmark["id"]], {"suggest_ids": [(4, row["id"])]}
            )
            bookmark["suggest_ids"].append(row["id"])


def create_new_bookmark(
    client, user, marcador, action_id, search_view_id, model_id, write, created
):
    chip_ids = []
    for chip in marcador["chips"]:
        favorite_id = False
        if chip["type"] == "favorite":
            favorite_id = ensure_favorite(
                client, user, marcador, chip["filter"], action_id, write, created
            )
            if write and not favorite_id:
                raise RuntimeError(
                    "No se pudo crear el filtro por defecto {!r}".format(
                        chip["filter"]["name"]
                    )
                )
        values = chip_values(
            client, user, marcador, chip, model_id, search_view_id, favorite_id
        )
        row = (
            find_chip(client, user, marcador, chip, search_view_id, values, favorite_id)
            if not (chip["type"] == "favorite" and not favorite_id)
            else False
        )
        if row:
            ensure_chip_user(client, row, user, write)
            chip_ids.append(row["id"])
            continue
        log(
            "  {:<9} chip {!r} ({})".format(
                "ESCRIBIR" if write else "ESCRIBIRIA",
                chip_description(chip),
                chip["type"],
            )
        )
        if not write:
            continue
        chip_ids.append(client.execute("search.history", "create", values))
        created["chips"].append(chip_ids[-1])

    log(
        "  {:<9} {!r} | {} | {} | {} chips".format(
            "ESCRIBIR" if write else "ESCRIBIRIA",
            marcador["name"],
            marcador["model"],
            marcador["action"],
            len(marcador["chips"]),
        )
    )
    if not write:
        return
    if len(chip_ids) != len(marcador["chips"]):
        log("  OMITIDO {!r}: no se pudieron preparar todos los chips".format(marcador["name"]))
        return
    bookmark_id = client.execute(
        "res.bookmark",
        "create",
        {
            "name": marcador["name"],
            "model": marcador["model"],
            "view_type": marcador["view_type"],
            "action_id": action_id,
            "menu_id": resolve_xmlid(client, marcador["menu"]) or False,
            "user_ids": [(6, 0, [user["id"]])],
            "suggest_ids": [(6, 0, chip_ids)],
        },
    )
    created["bookmarks"].append(bookmark_id)
    log("  CREADO   {!r} (id {})".format(marcador["name"], bookmark_id))


def create_bookmarks(client, login, write, created):
    user = find_user(client, login)
    marcadores = [m for m in MARCARDORES if login in m["users"]]
    log("\n{} (id {})".format(login, user["id"]))
    if not marcadores:
        log("  nada definido para este usuario")

    existentes = client.search_read(
        "res.bookmark",
        [("user_ids", "in", [user["id"]])],
        fields=["id", "name", "action_id", "suggest_ids"],
    )
    ya_estan = {(row["name"], m2o_id(row["action_id"])): row for row in existentes}

    for marcador in marcadores:
        action_id = resolve_xmlid(client, marcador["action"])
        if not action_id:
            log("  OMITIDO {!r}: no existe la accion {}".format(marcador["name"], marcador["action"]))
            continue
        model = client.search_read("ir.model", [("model", "=", marcador["model"])], fields=["id"])
        if not model:
            log("  OMITIDO {!r}: no existe el modelo {}".format(marcador["name"], marcador["model"]))
            continue
        search_view_id = resolve_xmlid(client, marcador["search_view"])
        if not search_view_id:
            log(
                "  OMITIDO {!r}: no existe la vista de busqueda {}".format(
                    marcador["name"], marcador["search_view"]
                )
            )
            continue

        bookmark = ya_estan.get((marcador["name"], action_id))
        if bookmark:
            log("  YA ESTA  {!r} (id {})".format(marcador["name"], bookmark["id"]))
            ensure_existing_bookmark(
                client, user, marcador, action_id, search_view_id, model[0]["id"], bookmark, write
            )
            continue
        create_new_bookmark(
            client, user, marcador, action_id, search_view_id, model[0]["id"], write, created
        )
    ensure_user_default_filters(client, user, write, created)
    return created


def run(argv=None):
    args = parse_args(argv)
    config = load_config(args.target)
    client = OdooXmlRpcClient(**config["target"])

    log("Destino: {}".format(client.url))
    log("Modo:    {}".format("ESCRITURA" if args.write else "SIMULACION"))

    logins = args.user or sorted({login for m in MARCARDORES for login in m["users"]})
    creados = {}
    for login in logins:
        created = empty_created()
        create_bookmarks(client, login, args.write, created)
        if any(created.values()):
            creados[login] = created

    log("\nResumen")
    log("  usuarios: {}".format(", ".join(logins)))
    log(
        "  creado: {} marcadores, {} filtros, {} chips".format(
            sum(len(v["bookmarks"]) for v in creados.values()),
            sum(len(v["filters"]) for v in creados.values()),
            sum(len(v["chips"]) for v in creados.values()),
        )
    )

    if creados and args.write:
        path = args.revert_out or "bookmarks_revert.json"
        with open(path, "w", encoding="utf-8") as handle:
            json.dump({"database": client.db, "url": client.url, "ids": creados}, handle, indent=1)
            handle.write("\n")
        log("  reversion (ids para borrar): {}".format(os.path.abspath(path)))
    elif not args.write:
        log("  simulacion: usa --write para crearlos")
    return 0


if __name__ == "__main__":
    sys.exit(run())

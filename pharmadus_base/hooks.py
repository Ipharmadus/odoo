# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import logging

_logger = logging.getLogger(__name__)


def _column_exists(cr, table_name, column_name):
    cr.execute(
        """
        SELECT 1
          FROM information_schema.columns
         WHERE table_schema = current_schema()
           AND table_name = %s
           AND column_name = %s
        """,
        (table_name, column_name),
    )
    return bool(cr.fetchone())


def _legacy_warning_field_in_use(cr):
    cr.execute(
        "SELECT state FROM ir_module_module WHERE name = %s",
        ("mrp_product_warning",),
    )
    row = cr.fetchone()
    return bool(row and row[0] in ("installed", "to upgrade", "to install"))


def pre_init_hook(env):
    """Conserva los avisos de producción al instalar el módulo.

    Si la base viene de Odoo 8 y ya tiene la columna production_warning, se
    reutiliza su contenido antes de que el ORM cree el campo nuevo.
    """
    cr = env.cr
    table = "product_template"
    legacy_column = "production_warning"
    new_column = "pharmadus_production_warning"

    if not _column_exists(cr, table, legacy_column):
        return

    new_exists = _column_exists(cr, table, new_column)
    if not new_exists:
        if _legacy_warning_field_in_use(cr):
            # mrp_product_warning sigue declarando production_warning: se
            # conserva su columna y se crea la nueva con el mismo contenido.
            cr.execute(
                """
                ALTER TABLE product_template
                ADD COLUMN pharmadus_production_warning text
                """
            )
        else:
            cr.execute(
                """
                ALTER TABLE product_template
                RENAME COLUMN production_warning
                TO pharmadus_production_warning
                """
            )
            _logger.info(
                "pharmadus_base: columna production_warning renombrada a "
                "pharmadus_production_warning"
            )
            return

    cr.execute(
        """
        UPDATE product_template
           SET pharmadus_production_warning = production_warning
         WHERE production_warning IS NOT NULL
           AND production_warning <> ''
           AND (
               pharmadus_production_warning IS NULL
               OR pharmadus_production_warning = ''
           )
        """
    )
    _logger.info(
        "pharmadus_base: copiados %s avisos de produccion de "
        "production_warning a pharmadus_production_warning",
        cr.rowcount,
    )

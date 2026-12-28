import logging

_logger = logging.getLogger(__name__)

TABLE = "product_template"
LEGACY_COLUMN = "production_warning"
NEW_COLUMN = "pharmadus_production_warning"
API_TEMP_COLUMN = "x_pharmadus_production_warning"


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


def migrate(cr, version):
    if not version:
        return

    legacy_exists = _column_exists(cr, TABLE, LEGACY_COLUMN)
    new_exists = _column_exists(cr, TABLE, NEW_COLUMN)
    temp_exists = _column_exists(cr, TABLE, API_TEMP_COLUMN)

    if not legacy_exists and not new_exists and not temp_exists:
        return

    if not new_exists:
        if legacy_exists and not _legacy_warning_field_in_use(cr):
            # Sin mrp_product_warning la columna antigua solo pertenece a este
            # campo: se renombra para no dejar una columna huerfana ni duplicar datos.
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
            legacy_exists = False
        else:
            # mrp_product_warning sigue declarando production_warning o no hay
            # columna antigua: se crea la columna nueva.
            cr.execute(
                """
                ALTER TABLE product_template
                ADD COLUMN pharmadus_production_warning text
                """
            )
            _logger.info(
                "pharmadus_base: columna pharmadus_production_warning creada"
            )
        new_exists = True

    if legacy_exists and new_exists:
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

    if temp_exists and new_exists:
        # La vía API temporal pudo recibir cambios después de la copia inicial:
        # sus valores no vacíos mandan sobre la columna antigua de Odoo 8.
        cr.execute(
            """
            UPDATE product_template
               SET pharmadus_production_warning = x_pharmadus_production_warning
             WHERE x_pharmadus_production_warning IS NOT NULL
               AND btrim(x_pharmadus_production_warning::text) <> ''
            """
        )
        _logger.info(
            "pharmadus_base: traspasados %s avisos de produccion del campo "
            "temporal x_pharmadus_production_warning",
            cr.rowcount,
        )

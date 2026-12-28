import logging

from odoo import api, SUPERUSER_ID

_logger = logging.getLogger(__name__)

TEMP_VIEW_NAME = (
    "product.template.form.pharmadus.specifications.production.warning.api"
)
TEMP_FIELD_NAME = "x_pharmadus_production_warning"


def migrate(cr, version):
    if not version:
        return

    env = api.Environment(cr, SUPERUSER_ID, {})

    views = env["ir.ui.view"].search(
        [
            ("name", "=", TEMP_VIEW_NAME),
            ("model", "=", "product.template"),
        ]
    )
    if views:
        count = len(views)
        views.unlink()
        _logger.info(
            "pharmadus_base: retirada la vista temporal del aviso de produccion (%s)",
            count,
        )

    fields = env["ir.model.fields"].search(
        [
            ("model", "=", "product.template"),
            ("name", "=", TEMP_FIELD_NAME),
            ("state", "=", "manual"),
        ]
    )
    if fields:
        count = len(fields)
        fields.unlink()
        _logger.info(
            "pharmadus_base: retirado el campo manual temporal del aviso de "
            "produccion (%s)",
            count,
        )

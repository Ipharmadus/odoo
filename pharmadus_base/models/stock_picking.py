# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.tools import float_round


QUALITY_ROOT_LOCATION_XMLID = "__export__.stock_location_95"
QUALITY_MANAGER_GROUP_XMLID = "quality_control_oca.group_quality_control_manager"


class StockPicking(models.Model):
    _inherit = "stock.picking"

    pharmadus_quality_validation_hidden = fields.Boolean(
        string="Validar oculto por calidad",
        compute="_compute_pharmadus_quality_validation_hidden",
        help=(
            "Verdadero si el botón Validar debe ocultarse al usuario actual: "
            "transferencia interna desde CY01/Control de calidad o una "
            "sububicación suya y usuario sin el grupo Control de calidad/Responsable."
        ),
    )

    @api.depends(
        "picking_type_code",
        "location_id",
        "location_id.parent_path",
        "company_id",
    )
    @api.depends_context("uid")
    def _compute_pharmadus_quality_validation_hidden(self):
        # La ubicación de calidad es de la compañía 1 (Pharmadus Botanicals).
        # Usuarios de otras compañías no pueden leerla por la regla
        # multi-compañía de stock.location: la lectura debe hacerse en sudo.
        quality_root = self.env.ref(
            QUALITY_ROOT_LOCATION_XMLID, raise_if_not_found=False
        ).sudo()
        is_quality_manager = self.env.user.has_group(QUALITY_MANAGER_GROUP_XMLID)
        for picking in self:
            is_quality_source = bool(
                quality_root
                and picking.company_id == quality_root.company_id
                and picking.location_id
                and picking.location_id._child_of(quality_root)
            )
            picking.pharmadus_quality_validation_hidden = bool(
                picking.picking_type_code == "internal"
                and is_quality_source
                and not is_quality_manager
            )

    def action_pharmadus_open_receipt(self):
        """Abre el albarán desde la lista de recepciones de la ficha del lote.

        Al pulsar una fila de un campo x2many incrustado en un formulario Odoo
        abre un diálogo, así que la lista de albaranes lleva un botón por fila
        que devuelve esta acción: navega al albarán de verdad (miga de pan
        incluida) en lugar de abrirlo en una ventana modal.
        """
        self.ensure_one()
        return self.get_formview_action()

    @api.model
    def _pharmadus_format_qty(self, value, precision=6):
        """Devuelve una cantidad sin ceros sobrantes: 150 y no 150,000000.

        El informe estándar pinta los flotantes con la precisión completa de la
        unidad de medida (seis decimales) y en almacén se lee mal. Se redondea y
        se quitan los ceros del final conservando el separador de decimales del
        idioma con el que se está imprimiendo.
        """
        if not value:
            return ""
        value = float_round(
            value, precision_digits=precision, rounding_method="HALF-UP"
        )
        lang = self.env["res.lang"]._lang_get(self.env.lang or "en_US")
        if lang:
            formatted = lang.format(f"%.{precision}f", value, grouping=True)
            decimal_separator = lang.decimal_point or "."
        else:
            formatted = f"%.{precision}f" % value
            decimal_separator = "."
        if decimal_separator in formatted:
            formatted = formatted.rstrip("0").rstrip(decimal_separator)
        return formatted

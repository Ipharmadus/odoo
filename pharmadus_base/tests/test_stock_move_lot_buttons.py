# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from lxml import etree

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStockMoveLotButtons(TransactionCase):
    def test_lot_buttons_hidden_for_incoming_move_operations(self):
        """Los botones estándar de lotes no se ofrecen en las entradas."""
        view = self.env["stock.move"].get_view(
            self.env.ref("stock.view_stock_move_operations").id, "form"
        )
        arch = etree.fromstring(view["arch"])
        for widget_name, display_field in (
            ("generate_serials", "display_assign_serial"),
            ("import_lots", "display_import_lot"),
        ):
            widgets = arch.xpath("//widget[@name='%s']" % widget_name)
            self.assertEqual(len(widgets), 1, widget_name)
            invisible = widgets[0].get("invisible") or ""
            self.assertIn("picking_code == 'incoming'", invisible)
            self.assertIn(display_field, invisible)

    def test_internal_move_line_lot_column_is_visible_and_readonly(self):
        """El lote de una transferencia interna se puede abrir desde las listas."""
        cases = (
            (
                "stock.view_stock_move_line_operation_tree",
                "parent.picking_code != 'internal'",
                "picking_code != 'incoming'",
            ),
            (
                "stock.view_stock_move_line_detailed_operation_tree",
                "'internal'",
                "context.get('picking_code') == 'internal'",
            ),
        )
        for xmlid, column_expr, readonly_expr in cases:
            view = self.env["stock.move.line"].get_view(
                self.env.ref(xmlid).id, "list"
            )
            arch = etree.fromstring(view["arch"])
            lot_fields = arch.xpath("//field[@name='lot_id']")
            self.assertEqual(len(lot_fields), 1, xmlid)
            self.assertIn(
                column_expr, lot_fields[0].get("column_invisible") or "", xmlid
            )
            self.assertIn(
                readonly_expr, lot_fields[0].get("readonly") or "", xmlid
            )

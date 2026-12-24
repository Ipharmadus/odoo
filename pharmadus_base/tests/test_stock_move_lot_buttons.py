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

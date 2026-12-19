# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestStockLotMovementType(TransactionCase):
    """Etiqueta DEVOLUCIÓN en los movimientos de rechazado a proveedor."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.rejected = cls.env.ref("lot_states.stock_location_rejected")
        cls.rejected_quality = cls.env.ref(
            "__export__.stock_location_166", raise_if_not_found=False
        )
        cls.vendor = cls.env.ref("stock.stock_location_suppliers")
        cls.stock = cls.env.ref("stock.stock_location_stock")

    def _movement_type(self, origin, destination):
        line = self.env["stock.move.line"].new({
            "location_id": origin.id,
            "location_dest_id": destination.id,
        })
        return line.pharmadus_lot_movement_type

    def test_rejected_to_vendor_is_return(self):
        origins = [self.rejected]
        if self.rejected_quality:
            origins.append(self.rejected_quality)
        for origin in origins:
            self.assertEqual(
                self._movement_type(origin, self.vendor),
                "return",
                "Debe ser DEVOLUCIÓN desde %s" % origin.complete_name,
            )

    def test_other_origin_to_vendor_is_not_return(self):
        self.assertNotEqual(
            self._movement_type(self.stock, self.vendor),
            "return",
        )

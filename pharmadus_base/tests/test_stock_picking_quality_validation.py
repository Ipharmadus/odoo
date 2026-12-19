# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestStockPickingQualityValidation(TransactionCase):
    """Validar solo lo ve Calidad/Responsable si el origen es de Calidad."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.quality_root = cls.env.ref(
            "__export__.stock_location_95", raise_if_not_found=False
        )
        if not cls.quality_root:
            cls.skipTest("No existe la ubicación CY01/Control de calidad")
        cls.quality_child = cls.env["stock.location"].create({
            "name": "Sububicación de calidad para prueba",
            "location_id": cls.quality_root.id,
            "usage": "internal",
        })
        cls.internal_type = cls.env["stock.picking.type"].search(
            [("code", "=", "internal")], limit=1
        )
        cls.stock_location = cls.env.ref("stock.stock_location_stock")
        cls.user = new_test_user(
            cls.env,
            login="pharmadus_quality_val_user",
            groups="base.group_user,stock.group_stock_user",
        )
        cls.manager = new_test_user(
            cls.env,
            login="pharmadus_quality_val_manager",
            groups=(
                "base.group_user,stock.group_stock_user,"
                "quality_control_oca.group_quality_control_manager"
            ),
        )

    def _picking(self, location, picking_type=None):
        return self.env["stock.picking"].create({
            "picking_type_id": (picking_type or self.internal_type).id,
            "location_id": location.id,
            "location_dest_id": self.stock_location.id,
        })

    def test_internal_from_quality_is_hidden_for_non_manager(self):
        for location in (self.quality_root, self.quality_child):
            picking = self._picking(location)
            self.assertTrue(
                picking.with_user(self.user).pharmadus_quality_validation_hidden,
                "Debe ocultarse para %s" % location.complete_name,
            )
            self.assertFalse(
                picking.with_user(self.manager).pharmadus_quality_validation_hidden
            )

    def test_other_pickings_keep_validation(self):
        picking = self._picking(self.stock_location)
        self.assertFalse(
            picking.with_user(self.user).pharmadus_quality_validation_hidden
        )
        incoming_type = self.env["stock.picking.type"].search(
            [("code", "=", "incoming")], limit=1
        )
        incoming = self._picking(self.quality_child, picking_type=incoming_type)
        self.assertFalse(
            incoming.with_user(self.user).pharmadus_quality_validation_hidden
        )

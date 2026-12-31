# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import Form, TransactionCase, tagged
from odoo.tools.sql import table_exists

from ..hooks import post_init_hook


@tagged("post_install", "-at_install")
class TestPaymentDocument(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create({"name": "Payment Doc Partner"})

    def _create_invoice(self):
        return self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": self.partner.id,
                "invoice_line_ids": [
                    (0, 0, {"name": "Line", "quantity": 1, "price_unit": 100})
                ],
            }
        )

    def test_onchange_sets_and_clears_date(self):
        invoice = self._create_invoice()
        with Form(invoice) as form:
            form.payment_document_delivered = True
            self.assertTrue(form.payment_document_date)
            form.payment_document_delivered = False
            self.assertFalse(form.payment_document_date)

    def test_payment_date_planned_is_editable(self):
        invoice = self._create_invoice()
        invoice.write({"payment_date_planned": "2025-02-15"})
        self.assertEqual(str(invoice.payment_date_planned), "2025-02-15")

    def test_not_copied(self):
        invoice = self._create_invoice()
        invoice.write(
            {
                "payment_document_delivered": True,
                "payment_document_date": "2025-01-01 10:00:00",
                "payment_date_planned": "2025-02-15",
            }
        )
        copy = invoice.copy()
        self.assertFalse(copy.payment_document_delivered)
        self.assertFalse(copy.payment_document_date)
        self.assertFalse(copy.payment_date_planned)

    def test_hook_migrates_legacy_values(self):
        invoice = self._create_invoice()
        cr = self.env.cr
        if table_exists(cr, "account_invoice"):
            # Real migrated database: reuse a legacy row (rolled back).
            cr.execute("SELECT id FROM account_invoice ORDER BY id LIMIT 1")
            legacy_id = cr.fetchone()[0]
            cr.execute(
                "UPDATE account_move SET old_invoice_id = NULL"
                " WHERE old_invoice_id = %s",
                (legacy_id,),
            )
            cr.execute(
                """
                UPDATE account_invoice
                   SET payment_document_delivered = true,
                       payment_document_date = '2024-03-05 08:30:00',
                       payment_date_planned = '2024-04-10'
                 WHERE id = %s
                """,
                (legacy_id,),
            )
        else:
            cr.execute(
                """
                CREATE TABLE account_invoice (
                    id serial PRIMARY KEY,
                    payment_document_delivered boolean,
                    payment_document_date timestamp,
                    payment_date_planned date
                )
                """
            )
            cr.execute(
                """
                INSERT INTO account_invoice
                    (payment_document_delivered, payment_document_date,
                     payment_date_planned)
                VALUES (true, '2024-03-05 08:30:00', '2024-04-10')
                RETURNING id
                """
            )
            legacy_id = cr.fetchone()[0]
        cr.execute(
            "ALTER TABLE account_move ADD COLUMN IF NOT EXISTS old_invoice_id integer"
        )
        cr.execute(
            "UPDATE account_move SET old_invoice_id = %s WHERE id = %s",
            (legacy_id, invoice.id),
        )
        post_init_hook(self.env)
        invoice.invalidate_recordset()
        self.assertTrue(invoice.payment_document_delivered)
        self.assertEqual(str(invoice.payment_document_date), "2024-03-05 08:30:00")
        self.assertEqual(str(invoice.payment_date_planned), "2024-04-10")

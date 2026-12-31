# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models


class AccountMove(models.Model):
    _inherit = "account.move"

    payment_document_delivered = fields.Boolean(
        copy=False,
        tracking=True,
    )
    payment_document_date = fields.Datetime(
        string="Payment Document Delivery Date",
        copy=False,
        tracking=True,
    )
    payment_date_planned = fields.Date(
        string="Payment Date Planned",
        copy=False,
        tracking=True,
    )

    @api.onchange("payment_document_delivered")
    def _onchange_payment_document_delivered(self):
        for move in self:
            if not move.payment_document_delivered:
                move.payment_document_date = False
            elif not move.payment_document_date:
                move.payment_document_date = fields.Datetime.now()

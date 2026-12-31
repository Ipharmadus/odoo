# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import logging

from odoo.tools.sql import column_exists, table_exists

_logger = logging.getLogger(__name__)


def post_init_hook(env):
    """Recover the values stored in the legacy ``account_invoice`` table."""
    cr = env.cr
    legacy_columns = (
        "payment_document_delivered",
        "payment_document_date",
        "payment_date_planned",
    )
    if not (
        table_exists(cr, "account_invoice")
        and column_exists(cr, "account_move", "old_invoice_id")
        and all(
            column_exists(cr, "account_invoice", column)
            for column in legacy_columns
        )
    ):
        _logger.info("No legacy payment document data to migrate.")
        return
    cr.execute(
        """
        UPDATE account_move am
           SET payment_document_delivered = COALESCE(
                   ai.payment_document_delivered, FALSE
               ),
               payment_document_date = ai.payment_document_date,
               payment_date_planned = ai.payment_date_planned
          FROM account_invoice ai
         WHERE am.old_invoice_id = ai.id
           AND (ai.payment_document_delivered
                OR ai.payment_document_date IS NOT NULL
                OR ai.payment_date_planned IS NOT NULL)
        """
    )
    _logger.info("Migrated payment document data to %s invoices.", cr.rowcount)

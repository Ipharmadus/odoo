# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

{
    "name": "Pharmadus Payment Document (Extended)",
    "summary": "Payment document delivered and planned payment date on invoices",
    "version": "18.0.1.0.0",
    "category": "Accounting",
    "website": "https://github.com/Ipharmadus/odoo",
    "author": "Pharmadus Botanicals",
    "license": "AGPL-3",
    "depends": ["account"],
    "data": ["views/account_move_views.xml"],
    "post_init_hook": "post_init_hook",
    "installable": True,
    "application": False,
}

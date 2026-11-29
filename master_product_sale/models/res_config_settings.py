# Copyright 2026 - Today Softteknik (<https://www.softteknik.com>)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    group_master_sale_edit_order_date = fields.Boolean(
        string="Edit Order Date of Confirmed Orders",
        implied_group="master_product_sale.group_master_sale_edit_order_date",
        help="Allow internal users to change the order date of a confirmed "
        "sales order.",
    )

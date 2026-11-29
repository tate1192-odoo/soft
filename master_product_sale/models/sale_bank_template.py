# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import fields, models


class SaleBankTemplate(models.Model):
    _name = "sale.bank.template"
    _description = "Sale Bank Template"

    name = fields.Char(string="Bank Name", required=True)
    bank = fields.Html(string="Bank Content", required=True)
    priority = fields.Selection(
        [("0", "Low"), ("1", "High")],
        default="0",
        index=True,
        string="Priority",
    )

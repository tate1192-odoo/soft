from odoo import models, fields


class Bank(models.Model):
    _inherit = 'res.partner.bank'

    branch_name = fields.Char('Branch Name')

    # acc_number_tl = fields.Char('Account Number TL')
    # acc_number_usd = fields.Char('Account Number USD')
    # acc_number_eur = fields.Char('Account Number EUR')

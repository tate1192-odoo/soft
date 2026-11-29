from odoo import api, fields, models


class Company(models.Model):
    _inherit = 'res.company'

    pdf_signature = fields.Binary(string="Signature")

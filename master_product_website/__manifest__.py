# Copyright 2022 - Today Softteknik (<https://www.softteknik.com>)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

{
    'name': 'Master Product Website Apps',
    'summary': 'Display master product features and capacity information on the website product page',
    'category': 'Website/Website',
    'author': 'Softteknik Bilişim',
    'website': 'https://softteknik.com',
    'license': 'AGPL-3',
    'version': '19.0.1.2.0',
    'depends': [
        'product',
        'website',
        'website_sale',
        'master_product',
    ],
    'data': [
        'views/snippets.xml',
        'template/website_sale_product.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'master_product_website/static/src/scss/master_product_website.scss',
        ],
    },
    'application': False,
    'installable': True,
    'auto_install': False,
}

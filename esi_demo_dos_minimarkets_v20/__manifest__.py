{
    'name': 'ESI DEMO - Dos Minimarkets (pollo solo sucursal 2)',
    'version': '20.0.2.0.0',
    'summary': 'Dos minimarkets, 50 productos compartidos + 10 de pollo, empaques, POS y reportes contables de asientos reales',
    'category': 'Sales/Point of Sale',
    'author': 'ESI Bolivia',
    'license': 'LGPL-3',
    'depends': ['base', 'product', 'stock', 'sale_management', 'purchase', 'account', 'point_of_sale', 'pos_stock'],
    'data': ['security/ir.model.access.csv', 'views/setup_views.xml', 'views/report_views.xml', 'report/report_action.xml'],
    'post_init_hook': 'post_init_hook',
    'installable': True,
    'application': True,
}

{
 'name': 'ESI - Limpieza avanzada de base de pruebas',
 'version': '20.0.3.3.2',
 'category': 'Administration',
 'summary': 'Limpieza selectiva y reinicio de datos de pruebas por sucursal',
 'author': 'ESI', 'license': 'LGPL-3',
 'depends': ['base_setup', 'web', 'stock', 'esi_sucursales_v20'],
 'data': ['security/ir.access.csv', 'views/cleanup_views.xml', 'views/uom_reset.xml'],
 'installable': True, 'application': False, 'auto_install': False,
}

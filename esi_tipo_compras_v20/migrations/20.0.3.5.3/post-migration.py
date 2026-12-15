import re
from odoo import api, SUPERUSER_ID


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    sequence = env.ref('esi_tipo_compras_v20.seq_internal_request')
    requests = env['esi.purchase.request'].search([], order='id')
    maximum = max((int(r.name[3:]) for r in requests if r.name and re.fullmatch(r'SIC[0-9]+', r.name)), default=0)
    sequence.write({'number_next': max(sequence.number_next_actual, maximum + 1)})
    for request in requests.filtered(lambda r: not r.name or r.name in ('Nuevo', 'New', '/')):
        old_name = request.name
        request.write({'name': request._next_sic_name()})
        orders = request.order_ids.filtered(lambda o: o.origin == old_name)
        if orders:
            orders.write({'origin': request.name})

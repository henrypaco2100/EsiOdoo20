from odoo import api, models
from odoo.fields import Domain


class StockLocation(models.Model):
    _inherit = 'stock.location'

    @api.model
    def name_search(self, name='', domain=None, operator='ilike', limit=100):
        if not self.env.context.get('esi_internal_locations_first'):
            return super().name_search(name=name, domain=domain, operator=operator, limit=limit)
        scope = Domain(domain or [])
        internal = super().name_search(name=name,
            domain=scope & Domain('usage', '=', 'internal'), operator=operator, limit=limit)
        if limit and len(internal) >= limit:
            return internal
        remaining = limit - len(internal) if limit else limit
        other = super().name_search(name=name,
            domain=scope & Domain('usage', '!=', 'internal'), operator=operator, limit=remaining)
        return internal + other

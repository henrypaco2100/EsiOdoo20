from odoo import api, fields, models, _
from odoo.exceptions import UserError


class InternalRequest(models.Model):
    _inherit = 'esi.purchase.request'

    esi_material_production_id = fields.Many2one(
        'mrp.production', string='Orden de fabricación', check_company=True,
        readonly=True, copy=False, index=True, ondelete='restrict')

    def write(self, vals):
        if 'esi_material_production_id' in vals and any(r.state != 'draft' for r in self):
            raise UserError(_('No se puede cambiar el origen de una solicitud procesada.'))
        return super().write(vals)

    def _prepare_purchase_line_values(self, line, order):
        vals = super()._prepare_purchase_line_values(line, order)
        if self.esi_material_production_id:
            vals['esi_material_production_id'] = self.esi_material_production_id.id
        return vals


class Production(models.Model):
    _inherit = 'mrp.production'

    esi_internal_request_ids = fields.One2many(
        'esi.purchase.request', 'esi_material_production_id', string='Solicitudes internas')
    esi_internal_request_count = fields.Integer(compute='_compute_internal_request_count')

    @api.depends('esi_internal_request_ids')
    def _compute_internal_request_count(self):
        for production in self:
            production.esi_internal_request_count = len(production.esi_internal_request_ids)

    def action_esi_internal_requests(self):
        self.ensure_one()
        self.check_access('read')
        return {'type': 'ir.actions.act_window', 'name': _('Solicitudes internas'),
                'res_model': 'esi.purchase.request', 'view_mode': 'list,form',
                'domain': [('esi_material_production_id', '=', self.id)],
                'context': {'create': False}}

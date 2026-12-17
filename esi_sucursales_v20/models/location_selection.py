from odoo import api, fields, models, _
from odoo.exceptions import UserError


class Picking(models.Model):
    _inherit = 'stock.picking'

    esi_visible_destination_id = fields.Many2one(
        'stock.location', string='Ubicación de destino', check_company=False,
        compute='_compute_visible_destination', inverse='_inverse_visible_destination',
        readonly=False, help='Ubicación final. En otra sucursal se generan salida y recepción vinculadas.')

    @api.depends('location_dest_id', 'esi_transfer_location_id', 'esi_transfer_company_id')
    def _compute_visible_destination(self):
        for picking in self:
            picking.esi_visible_destination_id = (
                picking.esi_transfer_location_id if picking.esi_transfer_company_id else picking.location_dest_id)

    def _esi_apply_visible_destination(self, location):
        self.ensure_one()
        if not location:
            return
        location.check_access('read')
        active = self.env.companies & self.env.user.company_ids
        if location.company_id and location.company_id not in active:
            raise UserError(_('Active y autorice la sucursal de la ubicación seleccionada.'))
        if location.company_id and location.company_id != self.company_id:
            if location.usage != 'internal':
                raise UserError(_('Para recibir en otra sucursal seleccione una ubicación interna de esa sucursal.'))
            self.esi_transfer_company_id = location.company_id
            self.esi_transfer_location_id = location
            self.location_dest_id = self.env.ref('stock.stock_location_customers')
        else:
            self.esi_transfer_company_id = False
            self.esi_transfer_location_id = False
            self.location_dest_id = location

    @api.onchange('esi_visible_destination_id')
    def _onchange_visible_destination(self):
        if self.picking_type_code == 'internal' and not self.esi_transfer_source_id:
            self._esi_apply_visible_destination(self.esi_visible_destination_id)

    def _inverse_visible_destination(self):
        for picking in self:
            if picking.picking_type_code == 'internal' and not picking.esi_transfer_source_id:
                expected = picking.esi_transfer_location_id if picking.esi_transfer_company_id else picking.location_dest_id
                if picking.esi_visible_destination_id != expected:
                    if picking.state != 'draft':
                        raise UserError(_('Cambie la ubicación final antes de confirmar el traslado.'))
                    picking._esi_apply_visible_destination(picking.esi_visible_destination_id)

    @api.onchange('location_id')
    def _onchange_esi_source_company(self):
        for picking in self:
            if picking.picking_type_code != 'internal' or picking.esi_transfer_source_id:
                continue
            location = picking.location_id
            target = location.company_id
            if not target or target == picking.company_id:
                continue
            active = self.env.companies & self.env.user.company_ids
            if target not in active:
                raise UserError(_('Active y autorice la sucursal de origen.'))
            if picking.state != 'draft' or picking.move_ids:
                raise UserError(_('Cambie la sucursal de origen en un traslado en borrador sin productos.'))
            warehouse = location.warehouse_id
            operation = warehouse.int_type_id if warehouse else self.env['stock.picking.type'].search([
                ('company_id', '=', target.id), ('code', '=', 'internal')], limit=1)
            if not operation or operation.company_id != target:
                raise UserError(_('Configure el tipo de operación de traslados internos en la sucursal de origen.'))
            final = picking.esi_visible_destination_id
            picking.esi_transfer_company_id = False
            picking.esi_transfer_location_id = False
            picking.picking_type_id = operation
            picking.company_id = target
            picking.location_id = location
            picking.location_dest_id = operation.default_location_dest_id
            if final:
                picking._esi_apply_visible_destination(final)

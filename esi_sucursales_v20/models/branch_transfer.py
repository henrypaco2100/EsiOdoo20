from odoo import api, fields, models, Command, _
from odoo.exceptions import UserError, ValidationError


class Picking(models.Model):
    _inherit = 'stock.picking'

    esi_transfer_company_id = fields.Many2one('res.company', string='Sucursal destino', copy=True,
        domain="[('id', 'in', context.get('allowed_company_ids', [])), ('id', '!=', company_id)]")
    esi_transfer_location_id = fields.Many2one('stock.location', string='Existencias de destino', copy=True,
        check_company=False, domain="[('usage', '=', 'internal'), ('company_id', '=', esi_transfer_company_id)]")
    esi_transfer_source_id = fields.Many2one('stock.picking', string='Traslado de origen', copy=False, readonly=True, check_company=False)
    esi_transfer_receipt_ids = fields.One2many('stock.picking', 'esi_transfer_source_id', string='Recepciones de sucursal')
    esi_transfer_receipt_count = fields.Integer(compute='_compute_esi_transfer_receipt_count')

    @api.depends('esi_transfer_receipt_ids')
    def _compute_esi_transfer_receipt_count(self):
        for picking in self:
            picking.esi_transfer_receipt_count = len(picking.esi_transfer_receipt_ids)

    def _esi_check_transfer_scope(self):
        self.ensure_one()
        active = self.env.companies & self.env.user.company_ids
        if self.company_id not in active or self.esi_transfer_company_id not in active:
            raise UserError(_('Active y autorice las sucursales de origen y destino.'))
        if self.company_id.currency_id != self.esi_transfer_company_id.currency_id:
            raise UserError(_('Este traslado requiere que ambas sucursales utilicen la misma moneda.'))
        if self.company_id == self.esi_transfer_company_id:
            raise UserError(_('Elija una sucursal de destino diferente.'))
        if not self.esi_transfer_location_id or self.esi_transfer_location_id.usage != 'internal' or self.esi_transfer_location_id.company_id != self.esi_transfer_company_id:
            raise UserError(_('Seleccione una ubicación interna de la sucursal destino.'))
        if self.picking_type_id.code != 'internal' or self.picking_type_id.company_id != self.company_id:
            raise UserError(_('Use el tipo Traslados internos de la sucursal de origen.'))
        if self.location_id.usage != 'internal' or self.location_id.company_id != self.company_id:
            raise UserError(_('El origen debe ser una ubicación interna de la sucursal de origen.'))
        self.esi_transfer_location_id.check_access('read')
        return True

    @api.onchange('esi_transfer_company_id')
    def _onchange_esi_transfer_company(self):
        if self.esi_transfer_location_id and self.esi_transfer_location_id.company_id == self.esi_transfer_company_id:
            return
        self.esi_transfer_location_id = False
        if self.esi_transfer_company_id:
            warehouse = self.env['stock.warehouse'].search([('company_id', '=', self.esi_transfer_company_id.id)], limit=1)
            self.esi_transfer_location_id = warehouse.lot_stock_id

    @api.onchange('esi_transfer_company_id', 'esi_transfer_location_id')
    def _onchange_esi_transfer_destination(self):
        if self.esi_transfer_company_id:
            # A branch is a separate stock-owning company. Two native movements
            # change ownership without cross-company locations/lots on one move.
            self.location_dest_id = self.env.ref('stock.stock_location_customers')
        elif not self.esi_transfer_source_id:
            self.location_dest_id = self.picking_type_id.default_location_dest_id

    @api.constrains('esi_transfer_company_id', 'esi_transfer_location_id', 'company_id', 'location_id', 'location_dest_id', 'picking_type_id')
    def _check_esi_transfer_configuration(self):
        for picking in self.filtered('esi_transfer_company_id'):
            if picking.company_id == picking.esi_transfer_company_id:
                raise ValidationError(_('El destino debe ser otra sucursal.'))
            if not picking.esi_transfer_location_id or picking.esi_transfer_location_id.company_id != picking.esi_transfer_company_id or picking.esi_transfer_location_id.usage != 'internal':
                raise ValidationError(_('La ubicación final no corresponde a la sucursal destino.'))
            if picking.location_dest_id != self.env.ref('stock.stock_location_customers'):
                raise ValidationError(_('El tramo de salida entre sucursales debe conservar su ubicación externa técnica.'))

    def write(self, values):
        protected = {'esi_transfer_company_id', 'esi_transfer_location_id'}
        if protected.intersection(values) and self.filtered(lambda p: p.state != 'draft'):
            raise UserError(_('Defina la sucursal destino en borrador. No puede cambiarse después de confirmar.'))
        return super().write(values)

    def action_confirm(self):
        for picking in self.filtered('esi_transfer_company_id'):
            picking._esi_check_transfer_scope()
            if picking.move_ids.product_id.filtered(lambda p: p.company_id and p.company_id != picking.esi_transfer_company_id):
                raise UserError(_('Para trasladar entre sucursales, los productos deben estar compartidos entre ellas.'))
        return super().action_confirm()

    def button_validate(self):
        for picking in self.filtered('esi_transfer_company_id'):
            picking._esi_check_transfer_scope()
        # Receiving is a separate explicit validation, not an automatic stock entry.
        for receipt in self.filtered('esi_transfer_source_id'):
            if receipt.company_id not in self.env.companies:
                raise UserError(_('Active la sucursal receptora para validar.'))
            if receipt.esi_transfer_source_id.sudo().state != 'done':
                raise UserError(_('Primero debe finalizarse el tramo de salida.'))
        result = super().button_validate()
        for picking in self.filtered(lambda p: p.esi_transfer_company_id and p.state == 'done'):
            picking._esi_create_transfer_receipt()
        return result

    def _esi_create_transfer_receipt(self):
        self.ensure_one()
        self._esi_check_transfer_scope()
        self.check_access('write')
        self.env.cr.execute('SELECT id FROM stock_picking WHERE id = %s FOR UPDATE', [self.id])
        self.invalidate_recordset(['esi_transfer_receipt_ids'])
        if self.esi_transfer_receipt_ids:
            return self.esi_transfer_receipt_ids
        if self.state != 'done':
            raise UserError(_('La salida debe estar finalizada antes de generar su recepción.'))
        env = self.with_company(self.esi_transfer_company_id).env
        warehouse = self.esi_transfer_location_id.warehouse_id
        operation = warehouse.in_type_id if warehouse else env['stock.picking.type'].search([
            ('company_id', '=', self.esi_transfer_company_id.id), ('code', '=', 'incoming')], limit=1)
        if not operation or operation.company_id != self.esi_transfer_company_id:
            raise UserError(_('Configure una operación de recepción para la sucursal destino.'))
        supplier = self.env.ref('stock.stock_location_suppliers')
        receipt = env['stock.picking'].create({
            'picking_type_id': operation.id, 'company_id': self.esi_transfer_company_id.id,
            'location_id': supplier.id, 'location_dest_id': self.esi_transfer_location_id.id,
            'origin': self.name, 'esi_transfer_source_id': self.id,
        })
        for move in self.move_ids.filtered(lambda m: m.state == 'done' and m.quantity > 0):
            lines = move.move_line_ids.filtered(lambda ml: ml.quantity > 0)
            if lines.filtered('owner_id'):
                raise UserError(_('Los productos en consignación requieren revisar su propietario antes del traslado.'))
            if lines.filtered('package_id') or lines.filtered('result_package_id'):
                raise UserError(_('Desempaque el traslado entre sucursales antes de validar.'))
            incoming = env['stock.move'].create({
                'product_id': move.product_id.id, 'uom_id': move.uom_id.id,
                'product_uom_qty': move.quantity, 'picking_id': receipt.id,
                'company_id': receipt.company_id.id, 'location_id': supplier.id,
                'location_dest_id': receipt.location_dest_id.id,
                'price_unit': move.uom_id._compute_price(abs(move.value) / move.quantity, move.product_id.uom_id) if move.quantity else 0,
                'move_orig_ids': [Command.link(move.id)],
            })
            for line in lines:
                lot = env['stock.lot']
                if line.lot_id:
                    lot = env['stock.lot'].search([('product_id', '=', move.product_id.id),
                        ('name', '=', line.lot_id.name), ('company_id', 'in', [False, receipt.company_id.id])], limit=1)
                    if not lot:
                        lot = env['stock.lot'].create({'name': line.lot_id.name, 'product_id': move.product_id.id,
                            'company_id': receipt.company_id.id})
                env['stock.move.line'].create({'move_id': incoming.id, 'picking_id': receipt.id,
                    'product_id': move.product_id.id, 'uom_id': line.uom_id.id,
                    'quantity': line.quantity, 'lot_id': lot.id,
                    'location_id': supplier.id, 'location_dest_id': receipt.location_dest_id.id})
        receipt.move_ids._action_confirm(merge=False)
        # Quantities and lots are prepared, but only the receiver validates stock entry.
        receipt.message_post(body=_('Recepción entre sucursales procedente de %s. Revise las cantidades recibidas y valide.') % self.name)
        self.message_post(body=_('Se creó la recepción de sucursal %s.') % receipt.name)
        return receipt

    def action_esi_transfer_receipts(self):
        self.ensure_one()
        receipts = self.esi_transfer_receipt_ids
        return {'type': 'ir.actions.act_window', 'name': _('Recepciones de sucursal'),
            'res_model': 'stock.picking', 'view_mode': 'list,form',
            'domain': [('id', 'in', receipts.ids)], 'context': {'create': False}}

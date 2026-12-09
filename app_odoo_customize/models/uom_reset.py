from odoo import api, fields, models, _
from odoo.exceptions import UserError


REFERENCE_MODELS = (
    ('stock.move', 'Movimientos de inventario'),
    ('stock.move.line', 'Detalle de movimientos'),
    ('sale.order.line', 'Líneas de venta'),
    ('purchase.order.line', 'Líneas de compra'),
    ('account.move.line', 'Apuntes contables'),
    ('pos.order.line', 'Líneas de punto de venta'),
    ('mrp.production', 'Órdenes de fabricación'),
    ('product.value', 'Registros de valoración'),
)


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    def action_esi_correct_uom(self):
        self.ensure_one()
        if not self.env.user.has_group('base.group_system'):
            raise UserError(_('Solo un administrador de Ajustes puede corregir unidades tras un reinicio.'))
        self.check_access('write')
        return {'type': 'ir.actions.act_window', 'name': _('Corregir unidad tras reinicio'),
                'res_model': 'esi.cleanup.uom', 'view_mode': 'form', 'target': 'new',
                'context': dict(self.env.context, default_product_tmpl_ids=[(6, 0, self.ids)])}


class CleanupProfile(models.Model):
    _inherit = 'esi.cleanup.profile'

    def action_correct_uom(self):
        self.ensure_one()
        self._ensure_admin()
        return {'type': 'ir.actions.act_window', 'name': _('Corregir unidades tras reinicio'),
                'res_model': 'esi.cleanup.uom', 'view_mode': 'form', 'target': 'new',
                'context': dict(self.env.context, default_product_tmpl_ids=[(6, 0, self.product_ids.ids)])}


class CleanupUom(models.TransientModel):
    _name = 'esi.cleanup.uom'
    _description = 'Corregir unidad de productos sin historial'

    product_tmpl_ids = fields.Many2many('product.template', string='Productos a corregir', required=True)
    target_uom_id = fields.Many2one('uom.uom', string='Unidad correcta', required=True)
    diagnosis = fields.Text(string='Referencias que quedan', readonly=True)

    def _check_admin(self):
        self.ensure_one()
        if not self.env.user.has_group('base.group_system'):
            raise UserError(_('Solo un administrador de Ajustes puede usar esta herramienta.'))
        self.check_access('write')
        self.product_tmpl_ids.check_access('write')
        allowed = self.env.user.company_ids
        if self.product_tmpl_ids.filtered(lambda p: p.company_id and p.company_id not in allowed):
            raise UserError(_('Hay productos de una sucursal no autorizada.'))

    def _remaining_references(self, template):
        # All variants and all companies matter: changing a shared product affects
        # them all, even if a branch filter hides historical transactions.
        variants = self.env['product.product'].sudo().with_context(active_test=False).search([
            ('product_tmpl_id', '=', template.id)])
        result = []
        for name, label in REFERENCE_MODELS:
            if name not in self.env or 'product_id' not in self.env[name]._fields:
                continue
            count = self.env[name].sudo().with_context(active_test=False).search_count([
                ('product_id', 'in', variants.ids)])
            if count:
                result.append((label, count))
        if 'stock.quant' in self.env:
            count = self.env['stock.quant'].sudo().search_count([
                ('product_id', 'in', variants.ids), '|', '|',
                ('quantity', '!=', 0), ('reserved_quantity', '!=', 0), ('inventory_quantity', '!=', 0)])
            if count:
                result.append((_('Existencias, reservas o conteos pendientes'), count))
        if 'mrp.production' in self.env and 'mrp.bom' in self.env:
            boms, lines = self._recipe_references(template)
            related_boms = boms | lines.bom_id
            count = self.env['mrp.production'].sudo().with_context(active_test=False).search_count([
                ('bom_id', 'in', related_boms.ids)])
            if count:
                result.append((_('Órdenes que utilizan las recetas relacionadas'), count))
        return result

    def _recipe_references(self, template):
        boms = self.env['mrp.bom'].with_context(active_test=False).search([
            ('product_tmpl_id', '=', template.id)])
        variants = self.env['product.product'].sudo().with_context(active_test=False).search([
            ('product_tmpl_id', '=', template.id)])
        lines = self.env['mrp.bom.line'].with_context(active_test=False).search([
            ('product_id', 'in', variants.ids)])
        return boms, lines

    def _check_recipe_correction(self, template):
        if 'mrp.bom' not in self.env:
            return
        boms, lines = self._recipe_references(template)
        # Do not modify invisible recipes in another company.
        all_boms = self.env['mrp.bom'].sudo().with_context(active_test=False).search([
            ('product_tmpl_id', '=', template.id)])
        all_lines = self.env['mrp.bom.line'].sudo().with_context(active_test=False).search([
            ('product_id.product_tmpl_id', '=', template.id)])
        if set(boms.ids) != set(all_boms.ids) or set(lines.ids) != set(all_lines.ids):
            raise UserError(_('Active las sucursales de todas las recetas del producto antes de corregir su unidad.'))
        boms.check_access('write')
        lines.check_access('write')
        allowed = self.env.user.company_ids
        if (boms | lines.bom_id).filtered(lambda b: b.company_id and b.company_id not in allowed):
            raise UserError(_('Hay recetas de una sucursal no autorizada.'))
        for record in list(boms) + list(lines):
            if record.uom_id not in (template.uom_id, self.target_uom_id):
                raise UserError(_('Una receta utiliza una tercera unidad (%s). Revise su equivalencia antes de corregir.') % record.uom_id.display_name)

    def _prepare_recipe_correction(self, template):
        if 'mrp.bom' not in self.env:
            return
        boms, lines = self._recipe_references(template)
        # The operator is correcting an erroneous unit label, keeping the
        # numerical recipe quantities. Normalize to the old template unit solely
        # for the native _update_uom checks, then Odoo propagates the target unit.
        # This is inside the same transaction; no historical moves are bypassed.
        for records in (boms, lines):
            records.filtered(lambda row: row.uom_id != template.uom_id).write({'uom_id': template.uom_id.id})

    def action_review(self):
        self._check_admin()
        lines = [_('Revisión de todas las sucursales y variantes, incluidos borradores y cancelados.')]
        for template in self.product_tmpl_ids:
            references = self._remaining_references(template)
            if 'mrp.bom' in self.env:
                boms, recipe_lines = self._recipe_references(template)
                lines.append(_('%(product)s: se conservarán %(boms)s recetas y %(lines)s líneas; sus cantidades numéricas no cambian.', product=template.display_name, boms=len(boms), lines=len(recipe_lines)))
            lines.append(template.display_name + ': ' + (', '.join('%s: %s' % r for r in references)
                if references else _('Sin historial: se puede corregir la unidad.')))
        self.diagnosis = '\n'.join(lines)
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id,
                'view_mode': 'form', 'target': 'new'}

    def action_apply(self):
        self._check_admin()
        if not self.product_tmpl_ids or not self.target_uom_id:
            raise UserError(_('Seleccione los productos y la unidad correcta.'))
        self.target_uom_id.check_access('read')
        changed = self.product_tmpl_ids.filtered(lambda p: p.uom_id != self.target_uom_id)
        # Check the complete batch before changing any template.
        for template in changed:
            references = self._remaining_references(template)
            if references:
                raise UserError(_('No se cambió ninguna unidad. %(product)s conserva referencias: %(references)s. '
                                  'Complete la limpieza de pruebas en las sucursales correspondientes y vuelva a revisar.',
                    product=template.display_name, references=', '.join('%s: %s' % r for r in references)))
            self._check_recipe_correction(template)
        for template in changed:
            self._prepare_recipe_correction(template)
            template.write({'uom_id': self.target_uom_id.id})
        return {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': {
            'title': _('Unidades corregidas'), 'message': _('Productos actualizados: %s') % len(changed),
            'type': 'success', 'sticky': False,
            'next': {'type': 'ir.actions.act_window_close'}}}

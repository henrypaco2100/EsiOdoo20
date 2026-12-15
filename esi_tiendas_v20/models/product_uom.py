from odoo import models


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    def _get_available_uoms(self):
        """Offer the whole conversion family, keeping explicit native options."""
        available = super()._get_available_uoms()
        if not self or not self.env['res.groups']._is_feature_enabled('uom.group_uom'):
            return available
        self.ensure_one()
        root = self.uom_id
        if not root:
            return available
        while root.relative_uom_id:
            root = root.relative_uom_id
        return available | self.env['uom.uom'].search([('id', 'child_of', root.id)])

from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestProductUom(TransactionCase):
    def test_conversion_family_in_commercial_lines(self):
        self.env['res.config.settings'].create({'group_uom': True}).execute()
        unit = self.env['uom.uom'].create({'name': 'Test base'})
        pair = self.env['uom.uom'].create({
            'name': 'Test pair', 'relative_uom_id': unit.id, 'relative_factor': 2,
        })
        dozen = self.env['uom.uom'].create({
            'name': 'Test dozen', 'relative_uom_id': unit.id, 'relative_factor': 12,
        })
        unrelated = self.env['uom.uom'].create({'name': 'Test unrelated'})
        product = self.env['product.product'].create({'name': 'Test unit product', 'uom_id': unit.id})
        for model in ('sale.order.line', 'purchase.order.line'):
            line = self.env[model].new({'product_id': product.id})
            self.assertTrue((unit | pair | dozen) <= line.allowed_uom_ids)
            self.assertNotIn(unrelated, line.allowed_uom_ids)
        self.assertEqual(dozen._compute_quantity(2, unit), 24)
        product.uom_id = pair
        self.assertTrue((unit | pair | dozen) <= product._get_available_uoms())

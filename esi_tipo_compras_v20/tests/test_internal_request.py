from odoo import Command, fields
from odoo.tests import TransactionCase, tagged
from odoo.exceptions import UserError


@tagged('post_install', '-at_install')
class TestInternalRequest(TransactionCase):
    def test_grouping_drafts_and_repeat_confirmation(self):
        vendors = self.env['res.partner'].create([{'name': 'SIC Vendor %s' % i} for i in range(3)])
        product = self.env['product.product'].create({'name': 'SIC product', 'purchase_ok': True})
        operation = self.env['stock.picking.type'].search([('company_id', '=', self.env.company.id), ('code', '=', 'incoming')], limit=1)
        if not operation:
            self.skipTest('Requires an incoming operation in the test company')
        commands = []
        for vendor, count in zip(vendors, [3, 4, 10]):
            for index in range(count):
                commands.append(Command.create({'product_id': product.id, 'description': 'Producto %s' % index, 'vendor_id': vendor.id, 'quantity': 2, 'uom_id': product.uom_id.id, 'price_unit': 5}))
        request = self.env['esi.purchase.request'].create({'area': 'ALMACÉN', 'picking_type_id': operation.id, 'line_ids': commands})
        request.action_confirm()
        self.assertEqual(request.state, 'confirmed')
        self.assertEqual(len(request.order_ids), 3)
        self.assertEqual(sorted(len(o.order_line) for o in request.order_ids), [3, 4, 10])
        self.assertEqual(set(request.order_ids.mapped('state')), {'draft'})
        self.assertFalse(request.order_ids.invoice_ids)
        self.assertFalse(request.order_ids.picking_ids)
        request.action_confirm()
        self.assertEqual(len(request.order_ids), 3)
        with self.assertRaises(UserError):
            request.line_ids[0].write({'quantity': 9})

    def test_incomplete_vendor_keeps_request_in_draft(self):
        product = self.env['product.product'].create({'name': 'SIC incomplete'})
        request = self.env['esi.purchase.request'].create({'area': 'ALMACÉN', 'line_ids': [Command.create({'product_id': product.id, 'description': 'Sin proveedor', 'quantity': 1, 'uom_id': product.uom_id.id})]})
        with self.assertRaises(UserError):
            request.action_confirm()
        self.assertEqual(request.state, 'draft')
        self.assertFalse(request.order_ids)

    def test_internal_request_report_renders_html(self):
        request = self.env['esi.purchase.request'].create({'area': 'ALMACÉN'})
        html, _ = self.env['ir.actions.report']._render_qweb_html(
            'esi_tipo_compras_v20.action_internal_request_pdf', [request.id])
        text = html.decode() if isinstance(html, bytes) else html
        self.assertIn('SOLICITUD INTERNA DE COMPRA', text)
        self.assertIn(request.name, text)

    def test_sic_numbering(self):
        requests = self.env['esi.purchase.request'].create([
            {'area': 'ALMACÉN'}, {'area': 'PRODUCCIÓN', 'name': 'Nuevo'},
        ])
        for request in requests:
            self.assertRegex(request.name, r'^SIC[0-9]{5,}$')
        self.assertNotEqual(requests[0].name, requests[1].name)

    def test_excel_attachment_has_content(self):
        request = self.env['esi.purchase.request'].create({'area': 'ALMACÉN'})
        request.action_excel()
        attachment = self.env['ir.attachment'].search([
            ('res_model', '=', request._name), ('res_id', '=', request.id),
            ('mimetype', '=', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
        ], order='id desc', limit=1)
        self.assertTrue(attachment)
        self.assertGreater(attachment.file_size, 1000)
        self.assertTrue(attachment.raw)

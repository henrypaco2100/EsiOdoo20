from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestAccountLabel(TransactionCase):
    def test_formatted_selector_uses_compact_native_label(self):
        account = self.env['account.account'].create({
            'code': '987654321', 'name': 'Cuenta de prueba',
            'account_type': 'asset_current',
            'description': 'Detalle que no debe alargar el selector',
        })
        compact = account.with_context(formatted_display_name=False).display_name
        formatted = account.with_context(formatted_display_name=True).display_name
        self.assertEqual(formatted, compact)
        self.assertIn('Cuenta de prueba', formatted)
        self.assertNotIn('Detalle que no debe alargar el selector', formatted)
        self.assertEqual(account.name, 'Cuenta de prueba')

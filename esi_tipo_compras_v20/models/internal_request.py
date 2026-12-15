import base64
import io
import logging
from collections import defaultdict

from odoo import api, fields, models, _
from odoo.exceptions import UserError


_logger = logging.getLogger(__name__)


class InternalRequest(models.Model):
    _name = 'esi.purchase.request'
    _description = 'Solicitud interna de compra'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _check_company_auto = True
    _order = 'date_request desc, id desc'

    name = fields.Char(default='Nuevo', readonly=True, copy=False, index=True, string='Folio')
    state = fields.Selection([('draft', 'Borrador'), ('confirmed', 'Confirmada'), ('cancel', 'Cancelada')], default='draft', required=True, tracking=True, copy=False, string='Estado')
    company_id = fields.Many2one('res.company', required=True, default=lambda s: s.env.company, index=True, string='Sucursal')
    currency_id = fields.Many2one(related='company_id.currency_id', string='Moneda')
    requester_id = fields.Many2one('res.users', required=True, default=lambda s: s.env.user, string='Solicitante')
    date_request = fields.Date(required=True, default=fields.Date.context_today, string='Fecha de solicitud')
    date_required = fields.Datetime(required=True, default=fields.Datetime.now, string='Fecha requerida')
    area = fields.Char(string='Área solicitante', required=True)
    requirement = fields.Char(string='Tipo de requerimiento', default='REQUERIMIENTO GENERAL', required=True)
    charge_to = fields.Selection([('raw', 'Materia prima'), ('machinery', 'Maquinarias y repuestos'), ('other', 'Otros')], string='Con cargo a', default='raw')
    project = fields.Char(string='Nombre del proyecto')
    project_number = fields.Char(string='N.º de proyecto')
    bank_account = fields.Char(string='Cuenta bancaria')
    account_name = fields.Char(string='Nombre de cuenta')
    previous_number = fields.Char(string='Previo n.º')
    notes = fields.Text(string='Observaciones')
    picking_type_id = fields.Many2one('stock.picking.type', string='Recepción en', check_company=True, required=True, domain="[('code', '=', 'incoming'), ('company_id', '=', company_id)]", default=lambda s: s.env['stock.picking.type'].search([('code', '=', 'incoming'), ('company_id', '=', s.env.company.id)], limit=1))
    purchase_type_id = fields.Many2one('esi.purchase.type', string='Tipo de compra', check_company=True, domain="[('company_id', '=', company_id)]")
    line_ids = fields.One2many('esi.purchase.request.line', 'request_id', string='Productos', copy=True)
    order_ids = fields.One2many('purchase.order', 'esi_internal_request_id', string='Compras generadas')
    order_count = fields.Integer(compute='_compute_order_count', string='Compras generadas')
    amount_total = fields.Monetary(compute='_compute_total', string='Total estimado')

    @api.depends('order_ids')
    def _compute_order_count(self):
        for rec in self:
            rec.order_count = len(rec.order_ids)

    @api.depends('line_ids.subtotal')
    def _compute_total(self):
        for rec in self:
            rec.amount_total = sum(rec.line_ids.mapped('subtotal'))

    @api.onchange('company_id')
    def _onchange_company(self):
        self.purchase_type_id = False
        self.picking_type_id = self.env['stock.picking.type'].search([('code', '=', 'incoming'), ('company_id', '=', self.company_id.id)], limit=1)

    @api.model
    def _next_sic_name(self):
        sequence = self.env.ref('esi_tipo_compras_v20.seq_internal_request', raise_if_not_found=False)
        if not sequence or not sequence.active:
            raise UserError(_('No está disponible la secuencia de solicitudes internas. Actualice el módulo Tipo de Compras.'))
        return sequence.next_by_id()

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('state', 'draft') != 'draft':
                raise UserError(_('Las solicitudes nuevas deben crearse en borrador.'))
            if not vals.get('name') or vals.get('name') in ('Nuevo', 'New', '/'):
                vals['name'] = self._next_sic_name()
        return super().create(vals_list)

    def write(self, vals):
        protected = {'company_id', 'requester_id', 'date_request', 'date_required', 'area', 'requirement', 'charge_to', 'project', 'project_number', 'bank_account', 'account_name', 'previous_number', 'notes', 'picking_type_id', 'purchase_type_id', 'line_ids'}
        if protected.intersection(vals) and any(r.state != 'draft' for r in self):
            raise UserError(_('Solo se pueden modificar solicitudes en borrador.'))
        if 'state' in vals:
            raise UserError(_('Use los botones de la solicitud para cambiar su estado.'))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_draft(self):
        if any(r.state != 'draft' for r in self):
            raise UserError(_('Solo se pueden eliminar solicitudes en borrador.'))

    def action_confirm(self):
        self.check_access('write')
        for rec in self:
            self.env.cr.execute('SELECT id FROM esi_purchase_request WHERE id = %s FOR UPDATE', [rec.id])
            rec.invalidate_recordset(['state', 'order_ids'])
            if rec.state == 'confirmed':
                continue
            if rec.state != 'draft' or rec.order_ids:
                raise UserError(_('La solicitud ya fue procesada o está cancelada.'))
            rec._check_company()
            if rec.company_id not in self.env.companies:
                raise UserError(_('Active la sucursal solicitante.'))
            if not rec.line_ids:
                raise UserError(_('Agregue al menos un producto.'))
            groups = defaultdict(list)
            for line in rec.line_ids:
                if not line.product_id or line.quantity <= 0:
                    raise UserError(_('Cada línea necesita producto y cantidad mayor que cero.'))
                if line.price_unit < 0:
                    raise UserError(_('El precio estimado no puede ser negativo.'))
                if line.product_id.company_id and line.product_id.company_id != rec.company_id:
                    raise UserError(_('Un producto pertenece a otra sucursal.'))
                if not line.uom_id._has_common_reference(line.product_id.uom_id):
                    raise UserError(_('La unidad debe compartir la referencia de conversión del producto.'))
                if line.vendor_id:
                    groups[line.vendor_id.id].append(line)
            for vendor_id, lines in groups.items():
                order = self.env['purchase.order'].with_company(rec.company_id).create({
                    'partner_id': vendor_id, 'company_id': rec.company_id.id,
                    'currency_id': rec.currency_id.id, 'origin': rec.name,
                    'picking_type_id': rec.picking_type_id.id,
                    'esi_purchase_type_id': rec.purchase_type_id.id,
                    'esi_internal_request_id': rec.id,
                })
                for line in lines:
                    self.env['purchase.order.line'].with_company(rec.company_id).create(rec._prepare_purchase_line_values(line, order))
            super(InternalRequest, rec).write({'state': 'confirmed'})
            rec.message_post(body=_('Solicitud confirmada. Solo se generaron compras para las líneas con proveedor; las líneas sin proveedor se conservaron sin generar compra.'))
        return True

    def _prepare_purchase_line_values(self, line, order):
        self.ensure_one()
        return {
            'order_id': order.id, 'product_id': line.product_id.id,
            'name': line.description or line.product_id.display_name,
            'product_qty': line.quantity, 'uom_id': line.uom_id.id,
            'price_unit': line.price_unit, 'date_planned': self.date_required,
        }

    def action_cancel(self):
        self.check_access('write')
        if any(r.state != 'draft' or r.order_ids for r in self):
            raise UserError(_('Solo puede cancelar una solicitud en borrador sin compras generadas.'))
        return super().write({'state': 'cancel'})

    def action_orders(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'name': _('Compras generadas'), 'res_model': 'purchase.order', 'view_mode': 'list,form', 'domain': [('esi_internal_request_id', '=', self.id)]}

    def action_pdf(self):
        self.ensure_one()
        self.check_access('read')
        return self.env.ref('esi_tipo_compras_v20.action_internal_request_pdf').report_action(self)

    def _report_company(self):
        self.ensure_one()
        # Use the parent branding when a branch has no own logo.
        company = self.company_id
        while company.parent_id:
            company = company.parent_id
        return company

    def _excel_logo(self):
        """Return a normalized PNG and dimensions; branding must not block export."""
        self.ensure_one()
        source = self._report_company().logo
        if not source:
            return False
        try:
            from PIL import Image
            # Odoo 20 BinaryValue contains original bytes, not Base64.
            if hasattr(source, 'content'):
                raw = source.content
            elif isinstance(source, str):
                raw = base64.b64decode(source.split(',', 1)[-1])
            else:
                raw = bytes(source)
                # Compatibility with older integrations returning Base64 bytes.
                if raw.startswith((b'iVBOR', b'/9j/', b'UklGR', b'R0lG', b'PHN2Z', b'PD94b')):
                    raw = base64.b64decode(raw)
            if b'<svg' in raw[:4096].lower():
                try:
                    import cairosvg
                except ImportError:
                    _logger.warning('Excel logo omitted: SVG conversion requires cairosvg')
                    return False
                raw = cairosvg.svg2png(bytestring=raw, output_width=300, output_height=180)
            with Image.open(io.BytesIO(raw)) as picture:
                picture.load()
                png = io.BytesIO()
                picture.convert('RGBA').save(png, format='PNG')
                return png.getvalue(), picture.width, picture.height
        except Exception as error:
            _logger.warning('Excel logo omitted: unsupported or invalid image (%s)', type(error).__name__)
            return False

    def action_excel(self):
        self.ensure_one()
        self.check_access('read')
        import xlsxwriter
        stream = io.BytesIO()
        book = xlsxwriter.Workbook(stream, {'in_memory': True, 'strings_to_formulas': False, 'strings_to_urls': False})
        sheet = book.add_worksheet('Solicitud interna')
        title = book.add_format({'bold': True, 'align': 'center', 'font_size': 14})
        label = book.add_format({'bold': True, 'text_wrap': True, 'border': 1, 'bg_color': '#E7E6E6', 'align': 'center', 'valign': 'vcenter'})
        cell = book.add_format({'border': 1, 'text_wrap': True, 'valign': 'vcenter'})
        number = book.add_format({'border': 1, 'num_format': '#,##0.00', 'valign': 'vcenter'})
        sheet.set_column('A:A', 5); sheet.set_column('B:B', 12); sheet.set_column('C:C', 43)
        sheet.set_column('D:E', 17); sheet.set_column('F:G', 14); sheet.set_column('H:H', 29)
        branding = self._report_company()
        logo = self._excel_logo()
        if logo:
            data, width, height = logo
            scale = min(100 / width, 65 / height)
            sheet.insert_image('A1', 'logo.png', {'image_data': io.BytesIO(data), 'x_scale': scale, 'y_scale': scale, 'object_position': 1})
        sheet.merge_range('C1:H1', 'Matriz: ' + branding.name, title)
        sheet.merge_range('C2:H2', 'BIENES Y SUMINISTROS', title)
        sheet.merge_range('C3:H3', 'SOLICITUD INTERNA DE COMPRA', title)
        sheet.merge_range('A5:D5', 'ÁREA SOLICITANTE: ' + (self.area or ''), cell)
        sheet.merge_range('E5:H5', 'FOLIO: ' + self.name, cell)
        sheet.merge_range('A6:D6', 'SUCURSAL: ' + self.company_id.name, cell)
        sheet.merge_range('E6:H6', 'FECHA: ' + str(self.date_request), cell)
        sheet.merge_range('A7:H7', 'TIPO DE REQUERIMIENTO: ' + (self.requirement or ''), cell)
        sheet.merge_range('A8:H8', 'Existencias actuales de la sucursal; unidad de inventario indicada en cada línea.', cell)
        headers = ['N.º', 'Cantidad', 'Descripción de los bienes e insumos requeridos', 'Unidad solicitada', 'Existencias / Ud. inventario', 'Precio por unidad', 'Importe', 'Proveedor']
        sheet.set_row(9, 38)
        for col, value in enumerate(headers): sheet.write(9, col, value, label)
        row = 10
        for index, line in enumerate(self.line_ids.sorted('sequence'), 1):
            sheet.set_row(row, 42)
            values = [index, line.quantity, line.description or line.product_id.display_name, line.uom_id.display_name, '%s %s' % (line.stock_qty, line.product_id.uom_id.display_name), line.price_unit, line.subtotal, line.vendor_id.display_name or 'Por definir']
            for col, value in enumerate(values): sheet.write(row, col, value, number if col in (1, 5, 6) else cell)
            row += 1
        sheet.merge_range(row, 0, row, 5, 'TOTAL ESTIMADO (' + self.currency_id.name + ')', label)
        sheet.write(row, 6, self.amount_total, number); sheet.write(row, 7, '', cell)
        row += 2
        for text in ['CON CARGO A: ' + dict(self._fields['charge_to'].selection).get(self.charge_to, ''), 'PROYECTO: %s  /  N.º: %s' % (self.project or '', self.project_number or ''), 'OBSERVACIONES: ' + (self.notes or ''), 'ESPACIO PARA EL ÁREA DE ECONOMÍA', 'NOMBRE DE CUENTA: %s   CUENTA BANCARIA: %s   PREVIO N.º: %s' % (self.account_name or '', self.bank_account or '', self.previous_number or '')]:
            sheet.merge_range(row, 0, row, 7, text, cell); sheet.set_row(row, 30); row += 1
        row += 3
        sheet.merge_range(row, 0, row, 2, 'FIRMA DEL SOLICITANTE', label)
        sheet.merge_range(row, 3, row, 4, 'ADMINISTRADOR', label)
        sheet.merge_range(row, 5, row, 7, 'GERENTE GENERAL', label)
        sheet.freeze_panes(10, 0); sheet.repeat_rows(9)
        sheet.set_paper(9); sheet.set_landscape(); sheet.fit_to_pages(1, 0)
        sheet.print_area(0, 0, row, 7)
        book.close()
        payload = stream.getvalue()
        if not payload:
            raise UserError(_('No se pudo generar el contenido del Excel.'))
        attachment = self.env['ir.attachment'].create({'name': self.name.replace('/', '-') + '.xlsx', 'type': 'binary', 'raw': payload, 'res_model': self._name, 'res_id': self.id, 'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'})
        return {'type': 'ir.actions.act_url', 'url': '/web/content/%s?download=true' % attachment.id, 'target': 'self'}


class InternalRequestLine(models.Model):
    _name = 'esi.purchase.request.line'
    _description = 'Producto solicitado internamente'
    _order = 'sequence, id'
    _check_company_auto = True

    request_id = fields.Many2one('esi.purchase.request', required=True, ondelete='cascade', string='Solicitud interna')
    company_id = fields.Many2one(related='request_id.company_id', store=True, index=True, string='Sucursal')
    currency_id = fields.Many2one(related='request_id.currency_id', string='Moneda')
    sequence = fields.Integer(default=10, string='Secuencia')
    product_id = fields.Many2one('product.product', string='Producto', required=True, check_company=True, domain="[('purchase_ok', '=', True)]")
    description = fields.Char(string='Descripción', required=True)
    vendor_id = fields.Many2one('res.partner', string='Proveedor', check_company=True)
    quantity = fields.Float(string='Cantidad', default=1, required=True, digits='Product Unit')
    allowed_uom_ids = fields.Many2many('uom.uom', compute='_compute_allowed_uoms', string='Unidades disponibles')
    uom_id = fields.Many2one('uom.uom', string='Unidad', required=True, domain="[('id', 'in', allowed_uom_ids)]")
    price_unit = fields.Float(string='Precio estimado', digits='Product Price')
    subtotal = fields.Monetary(string='Importe', compute='_compute_subtotal')
    stock_qty = fields.Float(string='Existencias en sucursal', compute='_compute_stock', digits='Product Unit')
    stock_uom_id = fields.Many2one(related='product_id.uom_id', string='Ud. inventario')

    @api.depends('product_id', 'product_id.uom_id')
    def _compute_allowed_uoms(self):
        for line in self:
            root = line.product_id.uom_id
            while root.relative_uom_id:
                root = root.relative_uom_id
            line.allowed_uom_ids = self.env['uom.uom'].search([('id', 'child_of', root.id)]) if root else self.env['uom.uom']

    @api.depends('quantity', 'price_unit')
    def _compute_subtotal(self):
        for line in self:
            line.subtotal = line.quantity * line.price_unit

    @api.depends('product_id', 'company_id')
    def _compute_stock(self):
        for line in self:
            if not line.product_id or not line.company_id:
                line.stock_qty = 0
                continue
            # Explicit company and internal location scope, without sudo.
            quants = self.env['stock.quant'].search([('product_id', '=', line.product_id.id), ('company_id', '=', line.company_id.id), ('location_id.usage', '=', 'internal')])
            line.stock_qty = sum(quants.mapped('quantity'))

    @api.onchange('product_id')
    def _onchange_product(self):
        for line in self:
            line.description = line.product_id.display_name
            line.uom_id = line.product_id.uom_id

    @api.model_create_multi
    def create(self, vals_list):
        requests = self.env['esi.purchase.request'].browse([v['request_id'] for v in vals_list if v.get('request_id')])
        requests.check_access('write')
        if any(r.state != 'draft' for r in requests):
            raise UserError(_('La solicitud ya no está en borrador.'))
        return super().create(vals_list)

    def write(self, vals):
        self.request_id.check_access('write')
        if any(r.state != 'draft' for r in self.request_id):
            raise UserError(_('La solicitud ya no está en borrador.'))
        if 'request_id' in vals:
            target = self.env['esi.purchase.request'].browse(vals['request_id'])
            target.check_access('write')
            if target.state != 'draft':
                raise UserError(_('La solicitud destino ya no está en borrador.'))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_draft(self):
        self.request_id.check_access('write')
        if any(r.state != 'draft' for r in self.request_id):
            raise UserError(_('La solicitud ya no está en borrador.'))


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    esi_internal_request_id = fields.Many2one('esi.purchase.request', string='Solicitud interna', readonly=True, copy=False, check_company=True, index=True)

import csv
import logging
from pathlib import Path
from odoo import api, fields, models, _
from odoo.exceptions import UserError
from odoo.tools.binary import BinaryBytes

_logger = logging.getLogger(__name__)

class EsiRetailDemoSetup(models.Model):
    _name = 'esi.retail.demo.setup'
    _description = 'ESI: Estado de configuración DEMO'
    _rec_name = 'name'

    name = fields.Char(default='Dos minimarkets / pollo en sucursal 2', required=True)
    setup_log = fields.Text(readonly=True)
    minimarket_company_id = fields.Many2one('res.company', readonly=True)
    sucursal_2_company_id = fields.Many2one('res.company', readonly=True)
    product_count = fields.Integer(readonly=True)
    pos_count = fields.Integer(readonly=True)

    @api.model
    def _log(self, message):
        rec = self.search([], limit=1)
        if rec:
            rec.sudo().write({'setup_log': (rec.setup_log or '') + message + '\n'})
        _logger.info('ESI RETAIL DEMO: %s', message)

    def action_reconfigure(self):
        self.ensure_one()
        self._ensure_demo()
        return {'type': 'ir.actions.client', 'tag': 'reload'}

    def action_open_pos(self):
        return {'type': 'ir.actions.act_window', 'name': 'Puntos de venta ESI',
                'res_model': 'pos.config', 'view_mode': 'list,form',
                'domain': [('name','ilike','ESI ')], 'target': 'current'}

    def action_open_products(self):
        return {'type': 'ir.actions.act_window','name':'Productos ESI DEMO',
                'res_model':'product.template','view_mode':'list,form',
                'domain':[('default_code','=like','ESI-%')], 'target':'current'}

    @api.model
    def _ensure_demo(self):
        record = self.search([], limit=1)
        if not record:
            record = self.create({'name':'ESI DEMO | Dos Minimarkets + Pollo en Sucursal 2'})
        lines = []
        def note(s):
            lines.append(s)
            _logger.info('ESI DEMO: %s',s)
        # This deployment is intended for an isolated demo database.
        company_model = self.env['res.company'].sudo()
        bob = self.env['res.currency'].sudo().search([('name','=','BOB')],limit=1)
        comps={}
        for tag,name in [('mm','ESI DEMO - Minimarket Sucursal 1'),('pl','ESI DEMO - Minimarket Sucursal 2 (Pollo por kg)')]:
            c=company_model.search([('name','=',name)],limit=1)
            if not c:
                values={'name':name}
                if bob: values['currency_id']=bob.id
                if 'parent_id' in company_model._fields: values['parent_id']=False
                c=company_model.create(values)
                note('Compañía creada: %s' % name)
            comps[tag]=c
        user=self.env.user.sudo()
        user.write({'company_ids': [(4,c.id) for c in comps.values()]})
        # 50 products shared by both operational companies; 10 chicken products exclusive to company 2.
        # Each company has its own warehouse, POS and accounting.
        # This is a DEMO operational separation; do not assume distinct tax IDs or NITs.
        category_model=self.env['product.category'].sudo()
        cats={}
        for cat in sorted({r['category'] for r in self._catalog()}):
            full='ESI DEMO / '+cat
            c=category_model.search([('name','=',full)],limit=1)
            if not c:
                vals={'name':full}
                if 'property_cost_method' in category_model._fields:
                    vals['property_cost_method']='average'
                c=category_model.create(vals)
            if 'property_cost_method' in c._fields and c.property_cost_method != 'average':
                # Do not change categories with historic stock valuations.
                if not self.env['stock.move'].sudo().search_count([('product_id.categ_id','=',c.id),('state','=','done')]):
                    c.write({'property_cost_method':'average'})
            cats[cat]=c
        poscat_model=self.env['pos.category'].sudo()
        pcats={}
        for cat in cats:
            name='ESI '+cat
            c=poscat_model.search([('name','=',name)],limit=1)
            if not c: c=poscat_model.create({'name':name})
            pcats[cat]=c
        product_model=self.env['product.template'].sudo()
        uom_unit=self.env.ref('uom.product_uom_unit',raise_if_not_found=False)
        uom_kg=self.env.ref('uom.product_uom_kgm',raise_if_not_found=False)
        if not uom_unit or not uom_kg:
            raise UserError(_('Unidades Unidad o kg no disponibles. Active las unidades de medida en Inventario.'))
        root=Path(__file__).resolve().parents[1]
        created=0
        for row in self._catalog():
            old=product_model.search([('default_code','=',row['code'])],limit=1)
            if old:
                continue
            unit=uom_kg if row['branch']=='polleria' else uom_unit
            vals={'name':row['name'],'default_code':row['code'], 'categ_id':cats[row['category']].id,
                  'list_price':float(row['price_bs']),
                  'sale_ok':True,'purchase_ok':True}
            if 'uom_id' in product_model._fields: vals['uom_id']=unit.id
            if 'uom_po_id' in product_model._fields: vals['uom_po_id']=unit.id
            if 'company_id' in product_model._fields: vals['company_id']=comps['pl'].id if row['branch']=='polleria' else False
            if 'detailed_type' in product_model._fields:
                vals['detailed_type']='product'
            elif 'type' in product_model._fields:
                vals['type']='consu'
            if 'is_storable' in product_model._fields: vals['is_storable']=True
            if 'available_in_pos' in product_model._fields: vals['available_in_pos']=True
            if 'pos_categ_ids' in product_model._fields: vals['pos_categ_ids']=[(6,0,[pcats[row['category']].id])]
            if 'pos_categ_id' in product_model._fields: vals['pos_categ_id']=pcats[row['category']].id
            image_file=root/'static'/'img'/(('mm_' if row['branch']=='minimarket' else 'pl_')+row['code'][-3:]+'.png')
            if image_file.exists(): vals['image_1920'] = BinaryBytes(image_file.read_bytes(), filename=image_file.name)
            product=product_model.create(vals)
            # Cost is set as illustrative purchase reference. AVCO comes from actual receipts.
            try:
                product.with_company(comps['mm']).write({'standard_price':float(row['cost_demo_bs'])})
                if row['branch']=='minimarket':
                    product.with_company(comps['pl']).write({'standard_price':float(row['cost_demo_bs'])})
            except Exception:
                note('Costo de referencia pendiente en '+row['code'])
            if row['branch']=='minimarket':
                pk_model=self.env['product.packaging'].sudo()
                pvals={'name':f"{row['purchase_pack']} x {row['pack_qty']} - {row['name']}",
                       'product_id':product.product_variant_id.id,'qty':int(row['pack_qty'])}
                if 'company_id' in pk_model._fields: pvals['company_id']=False
                try:
                    with self.env.cr.savepoint(): pk_model.create(pvals)
                except Exception as ex:
                    note('Empaque pendiente para %s: %s'%(row['code'],str(ex)[:150]))
            created+=1
        note('Productos nuevos creados: %s (50 compartidos en ambos minimarkets y 10 de pollo solo sucursal 2).' % created)
        pos_count=0
        for key,comp in comps.items():
            try:
                with self.env.cr.savepoint():
                    self._ensure_branch(comp,key,note)
            except Exception as ex:
                note('PENDIENTE POS/diarios para %s: %s. Revise configuración de plan contable en compañía.'%(comp.name,str(ex)[:300]))
            if self.env['pos.config'].sudo().search([('name','=',('ESI Minimarket - Sucursal 1' if key=='mm' else 'ESI Minimarket - Sucursal 2')),('company_id','=',comp.id)],limit=1):
                pos_count+=1
        record.write({'minimarket_company_id':comps['mm'].id,
                      'sucursal_2_company_id':comps['pl'].id,'pos_count':pos_count,
                      'product_count':self.env['product.template'].sudo().search_count([('default_code','=like','ESI-%')]),
                      'setup_log': '\n'.join(lines)})
        return record

    @api.model
    def _catalog(self):
        path=Path(__file__).resolve().parents[1]/'data'/'catalogo.csv'
        with path.open('r',encoding='utf-8') as f: return list(csv.DictReader(f))

    @api.model
    def _ensure_branch(self, company, key, note):
        env=self.env.sudo().with_company(company).with_context(allowed_company_ids=[company.id])
        warehouse_model=env['stock.warehouse']
        warehouse=warehouse_model.search([('company_id','=',company.id)],limit=1)
        if not warehouse:
            warehouse=warehouse_model.create({'name':'Almacén '+company.name,
                        'code':'MM1' if key=='mm' else 'MM2','company_id':company.id})
        # Odoo accounting must be configured with a valid chart of accounts.
        journal_model=env['account.journal']
        sales_j=journal_model.search([('company_id','=',company.id),('type','=','sale')],limit=1)
        if not sales_j:
            sales_j=journal_model.create({'name':'Ventas '+company.name,'code':'VMM' if key=='mm' else 'VPL',
                                          'type':'sale','company_id':company.id})
        purchase_j=journal_model.search([('company_id','=',company.id),('type','=','purchase')],limit=1)
        if not purchase_j:
            journal_model.create({'name':'Compras '+company.name,'code':'CMM' if key=='mm' else 'CPL',
                                  'type':'purchase','company_id':company.id})
        gen_j=journal_model.search([('company_id','=',company.id),('type','=','general'),('name','ilike','ESI')],limit=1)
        if not gen_j:
            gen_j=journal_model.create({'name':'ESI Diario '+('Minimarket 1' if key=='mm' else 'Minimarket 2'),
                                        'code':'DMM' if key=='mm' else 'DPL','type':'general','company_id':company.id})
        # Cash payments for POS, no bank integration required for demo.
        cash_j=journal_model.search([('company_id','=',company.id),('type','=','cash')],limit=1)
        if not cash_j:
            cash_j=journal_model.create({'name':'Caja '+company.name,'code':'KMM' if key=='mm' else 'KPL',
                                         'type':'cash','company_id':company.id})
        payment_model=env['pos.payment.method']
        cash_method=payment_model.search([('name','=','ESI Efectivo '+key.upper())],limit=1)
        if not cash_method:
            v={'name':'ESI Efectivo '+key.upper()}
            if 'journal_id' in payment_model._fields: v['journal_id']=cash_j.id
            if 'company_id' in payment_model._fields: v['company_id']=company.id
            cash_method=payment_model.create(v)
        pos_model=env['pos.config']
        name='ESI Minimarket - Sucursal 1' if key=='mm' else 'ESI Minimarket - Sucursal 2'
        pc=pos_model.search([('name','=',name),('company_id','=',company.id)],limit=1)
        if not pc:
            pvals={'name':name,'company_id':company.id}
            if 'picking_type_id' in pos_model._fields:
                typ=env['stock.picking.type'].search([('warehouse_id','=',warehouse.id),('code','=','outgoing')],limit=1)
                if not typ: raise UserError(_('Almacén sin tipo de operación de entrega.'))
                pvals['picking_type_id']=typ.id
            if 'journal_id' in pos_model._fields: pvals['journal_id']=sales_j.id
            if 'payment_method_ids' in pos_model._fields: pvals['payment_method_ids']=[(6,0,[cash_method.id])]
            if 'iface_available_categ_ids' in pos_model._fields:
                sel=['ESI '+r['category'] for r in self._catalog() if r['branch']=='minimarket' or key=='pl']
                cats=env['pos.category'].search([('name','in',list(set(sel)))])
                pvals['iface_available_categ_ids']=[(6,0,cats.ids)]
            pc=pos_model.create(pvals)
            note('Punto de venta creado: '+name)
        # Sample entries are optional and must not rollback POS setup.
        # No tax exemption or fiscal setting is imposed on a demo installation.
        try:
            with self.env.cr.savepoint():
                self._seed_accounting(env,company,gen_j,key,note)
        except Exception as ex:
            note('Asientos de ejemplo pendientes para %s: %s'%(company.name,str(ex)[:180]))

    @api.model
    def _seed_accounting(self,env,company,journal,key,note):
        accounts=env['account.account']
        company_domain=[]
        if 'company_ids' in accounts._fields:
            company_domain=[('company_ids','in',company.id)]
        elif 'company_id' in accounts._fields:
            company_domain=[('company_id','=',company.id)]
        def select(types):
            return accounts.search(company_domain+[('account_type','in',types)],limit=1)
        liquidity=select(['asset_cash'])
        equity=select(['equity','equity_unaffected'])
        expense=select(['expense'])
        if not all([liquidity,equity,expense]):
            note('Asientos demostrativos no creados en %s: configure plan de cuentas (caja, patrimonio y gastos).'%company.name)
            return
        for suffix,amount,other,notes in [
            ('APERTURA',50000 if key=='mm' else 45000,equity,'Aporte inicial demostrativo'),
            ('GASTO',800 if key=='mm' else 650,expense,'Gasto operativo demostrativo')]:
            ref='ESI-DEMO-%s-%s'%(key.upper(),suffix)
            if env['account.move'].search([('company_id','=',company.id),('ref','=',ref)],limit=1):continue
            if suffix=='APERTURA':
                lines=[(0,0,{'name':notes,'account_id':liquidity.id,'debit':amount,'credit':0}),
                       (0,0,{'name':notes,'account_id':other.id,'debit':0,'credit':amount})]
            else:
                lines=[(0,0,{'name':notes,'account_id':other.id,'debit':amount,'credit':0}),
                       (0,0,{'name':notes,'account_id':liquidity.id,'debit':0,'credit':amount})]
            mv=env['account.move'].create({'move_type':'entry','company_id':company.id,
                        'journal_id':journal.id,'ref':ref,'date':fields.Date.context_today(self),
                        'line_ids':lines})
            mv.action_post()
            note('Asiento publicado en %s: %s'%(company.name,ref))

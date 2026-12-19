import html
import io
from collections import defaultdict
from datetime import date
from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools.binary import BinaryBytes

class EsiRetailFinanceReport(models.TransientModel):
    _name='esi.retail.finance.report'
    _description='ESI - Informes financieros con apuntes de Odoo'
    name=fields.Char(default='Informe financiero ESI')
    company_id=fields.Many2one('res.company',required=True,default=lambda self:self.env.company)
    date_from=fields.Date(required=True,default=lambda self:date.today().replace(month=1,day=1))
    date_to=fields.Date(required=True,default=fields.Date.context_today)
    report_type=fields.Selection([
      ('balance','Balance general'),('profit','Estado de resultados'),
      ('trial','Sumas y saldos'),('ledger','Libro mayor'),('journal','Libro diario')],required=True,default='balance')
    posted_only=fields.Boolean(default=True,string='Solo asientos publicados')
    show_zero=fields.Boolean(default=False,string='Mostrar cuentas sin movimientos')
    output_html=fields.Html(string='Resultado',sanitize=False,readonly=True)
    download_file=fields.Binary(readonly=True)
    download_name=fields.Char(readonly=True)

    def _numbers(self):
        self.ensure_one()
        if self.date_from>self.date_to:raise UserError('La fecha inicial es posterior a la fecha final.')
        env=self.env['account.move.line'].sudo().with_company(self.company_id)
        domain=[('company_id','=',self.company_id.id),('date','<=',self.date_to),('display_type','not in',('line_section','line_note'))]
        if self.posted_only:domain.append(('parent_state','=','posted'))
        lines=env.search(domain,order='date,id')
        by_acc=defaultdict(lambda:{'opening':0.,'debit':0.,'credit':0.,'lines':[]})
        for l in lines:
            if not l.account_id:continue
            v=by_acc[l.account_id.id]
            if l.date<self.date_from:
                v['opening']+=l.debit-l.credit
            else:
                v['debit']+=l.debit;v['credit']+=l.credit;v['lines'].append(l)
        accounts=self.env['account.account'].sudo().browse(list(by_acc))
        return [(a,by_acc[a.id]) for a in accounts.sorted(key=lambda a:a.code or '')]

    def _money(self,x):return '{:,.2f}'.format(float(x))
    def _build(self):
        self.ensure_one()
        groups=self._numbers()
        rows=[]; currency=self.company_id.currency_id.symbol or 'Bs'
        h=lambda s:html.escape(str(s or ''))
        if self.report_type=='journal':
            rows.append(['Fecha','Asiento','Diario','Cuenta','Concepto / Contacto','Debe','Haber'])
            journal_lines=[]
            for a,v in groups:
                for line in v['lines']:
                    journal_lines.append((line.date,line.move_id.id,line.id,a,line))
            journal_lines.sort(key=lambda x:(x[0],x[1],x[2]))
            sum_debit=sum_credit=0.0
            for _,__,___,account,line in journal_lines:
                sum_debit+=line.debit; sum_credit+=line.credit
                rows.append([str(line.date),line.move_id.name or line.move_id.ref or '',line.journal_id.code or '',
                     (account.code or '')+' - '+str(account.name),
                     ((line.partner_id.name+' / ') if line.partner_id else '')+(line.name or ''),
                     self._money(line.debit),self._money(line.credit)])
            rows.append(['','TOTAL DEL PERÍODO','','','',self._money(sum_debit),self._money(sum_credit)])
        elif self.report_type=='trial':
            rows.append(['Código','Cuenta','Saldo inicial','Debe','Haber','Saldo final'])
            total=[0.,0.,0.,0.]
            for a,v in groups:
                opening=v['opening']; deb=v['debit']; cre=v['credit'];balance=opening+deb-cre
                if not self.show_zero and not any(abs(x)>0.001 for x in [opening,deb,cre]):continue
                total=[x+y for x,y in zip(total,[opening,deb,cre,balance])]
                rows.append([a.code,a.name,*[self._money(x) for x in [opening,deb,cre,balance]]])
            rows.append(['','TOTALES',*[self._money(x) for x in total]])
        elif self.report_type=='ledger':
            rows.append(['Código / Cuenta','Fecha','Diario','Asiento / Referencia','Contacto / Concepto','Debe','Haber','Saldo'])
            for a,v in groups:
                if not self.show_zero and not v['lines'] and abs(v['opening'])<.001:continue
                bal=v['opening']
                rows.append([a.code+' '+a.name,'','SALDO ANTERIOR','','','','',self._money(bal)])
                for l in v['lines']:
                    bal+=l.debit-l.credit
                    rows.append(['',str(l.date),l.journal_id.code or '',(l.move_id.name or '')+' / '+(l.move_id.ref or ''),
                                  (l.partner_id.name or '')+' '+(l.name or ''),self._money(l.debit),self._money(l.credit),self._money(bal)])
                rows.append(['','', '', 'TOTAL '+a.code,'',self._money(v['debit']),self._money(v['credit']),self._money(bal)])
        elif self.report_type=='profit':
            rows.append(['Código','Cuenta o grupo','Importe Bs'])
            running={'income':0.,'cost':0.,'expense':0.}
            sections=[('Ingresos',lambda t:t.startswith('income') or t=='income_other','income'),
                      ('Costos de ventas',lambda t:t=='expense_direct_cost','cost'),
                      ('Gastos operativos',lambda t:t.startswith('expense') and t!='expense_direct_cost','expense')]
            for title,pred,k in sections:
                rows.append(['',title.upper(),''])
                for a,v in groups:
                    if not pred(a.account_type):continue
                    amount=v['credit']-v['debit'] if k=='income' else v['debit']-v['credit']
                    if not self.show_zero and abs(amount)<.001:continue
                    rows.append([a.code,a.name,self._money(amount)])
                    running[k]+=amount
                rows.append(['','TOTAL '+title.upper(),self._money(running[k])])
            rows.append(['','UTILIDAD BRUTA',self._money(running['income']-running['cost'])])
            rows.append(['','RESULTADO DEL PERÍODO',self._money(running['income']-running['cost']-running['expense'])])
        else:
            rows.append(['Código','Cuenta o grupo','Saldo Bs'])
            sections=[('ACTIVO CORRIENTE',lambda t:t.startswith('asset') and t not in ('asset_fixed','asset_non_current'),1),
                      ('ACTIVO NO CORRIENTE',lambda t:t in ('asset_fixed','asset_non_current'),1),
                      ('PASIVO CORRIENTE',lambda t:t.startswith('liability') and t!='liability_non_current',-1),
                      ('PASIVO NO CORRIENTE',lambda t:t=='liability_non_current',-1),
                      ('PATRIMONIO',lambda t:t.startswith('equity'),-1)]
            totals=[]
            for title,pred,sign in sections:
                subtotal=0.
                rows.append(['',title,''])
                for a,v in groups:
                    if not pred(a.account_type):continue
                    amount=(v['opening']+v['debit']-v['credit'])*sign
                    if not self.show_zero and abs(amount)<.001:continue
                    rows.append([a.code,a.name,self._money(amount)]);subtotal+=amount
                rows.append(['','TOTAL '+title,self._money(subtotal)])
                totals.append(subtotal)
            # Current earnings must reconcile assets with liabilities/equity when not closed.
            current_profit=sum(v['credit']-v['debit'] for a,v in groups if a.account_type.startswith('income'))-sum(v['debit']-v['credit'] for a,v in groups if a.account_type.startswith('expense'))
            # Opening P&L is not assumed to be this period's earnings.
            opening_profit=sum(-v['opening'] for a,v in groups if a.account_type.startswith('income'))-sum(v['opening'] for a,v in groups if a.account_type.startswith('expense'))
            earnings=current_profit+opening_profit
            asset=totals[0]+totals[1];liability=totals[2]+totals[3];equity=totals[4]+earnings
            rows.extend([['','Resultado acumulado no cerrado',self._money(earnings)],
                         ['','TOTAL ACTIVO',self._money(asset)],
                         ['','TOTAL PASIVO + PATRIMONIO',self._money(liability+equity)],
                         ['','DIFERENCIA (debe ser 0)',self._money(asset-liability-equity)]])
        return rows

    def action_consultar(self):
        self.ensure_one()
        rows=self._build(); header,body=rows[0],rows[1:]
        out=['<div style="font-family:Arial,sans-serif;color:#182d38"><h2>%s</h2>'%html.escape(dict(self._fields['report_type'].selection)[self.report_type]),
             '<p>%s · %s a %s · %s</p>'%(html.escape(self.company_id.name),self.date_from,self.date_to,html.escape(self.company_id.currency_id.name)),
             '<table style="border-collapse:collapse;width:100%;font-size:12px"><thead><tr>']
        out+=['<th style="padding:8px;border-bottom:2px solid #072955;text-align:left">%s</th>'%html.escape(str(c)) for c in header]
        out.append('</tr></thead><tbody>')
        for row in body:
            emphasis=any(str(c).startswith(('TOTAL','RESULTADO','UTILIDAD','DIFERENCIA')) for c in row)
            out.append('<tr style="font-weight:%s">'%('bold' if emphasis else 'normal'))
            out+=['<td style="padding:5px;border-bottom:1px solid #e1e5e5">%s</td>'%html.escape(str(c)) for c in row]
            out.append('</tr>')
        out.append('</tbody></table><p>Fuente: account.move.line. Los datos cambian al publicar apuntes contables. El inventario periódico requiere cierre de valoración.</p></div>')
        self.write({'output_html': ''.join(out)})
        return {'type':'ir.actions.act_window','res_model':self._name,'res_id':self.id,
                'view_mode':'form','target':'current'}

    def action_export_excel(self):
        self.ensure_one()
        import xlsxwriter
        buffer=io.BytesIO();workbook=xlsxwriter.Workbook(buffer,{'in_memory':True})
        sheet=workbook.add_worksheet('Informe')
        fmt=workbook.add_format({'bold':True,'bg_color':'#072955','font_color':'white'})
        sheet.write(0,0,'%s - %s'%(dict(self._fields['report_type'].selection)[self.report_type],self.company_id.name))
        sheet.write(1,0,'%s a %s'%(self.date_from,self.date_to))
        for r,row in enumerate(self._build(),3):
            for c,v in enumerate(row):sheet.write(r,c,str(v),fmt if r==3 else None)
        sheet.set_column(0,0,21);sheet.set_column(1,2,39);sheet.set_column(3,7,18)
        workbook.close();buffer.seek(0)
        self.write({'download_file':BinaryBytes(buffer.read(), filename='informe_esi.xlsx'),'download_name':'ESI_%s_%s.xlsx'%(self.report_type,self.company_id.id)})
        return {'type':'ir.actions.act_url','url':'/web/content/?model=%s&id=%s&field=download_file&filename_field=download_name&download=true'%(self._name,self.id),'target':'self'}

    def action_export_pdf(self):
        self.ensure_one()
        self.action_consultar()
        return self.env.ref('esi_demo_dos_minimarkets_v20.action_report_esi_retail_financial').report_action(self)

# Etiquetas compactas de cuentas — 20.0.3.1.2

El selector nativo de Odoo utiliza formatted_display_name y muestra name_path
(jerarquía completa), descripción y etiquetas auxiliares. Este ajuste solicita
la etiqueta compacta nativa: código y nombre real, respetando el permiso nativo
para ver códigos. Se aplica a los selectores del modelo account.account.

No cambia datos, jerarquías, cuentas ni asientos. No modifica esi_finanzas_v20.
Conserva la mejora de unidades de medida de 20.0.3.1.1.

Reemplazar esi_tiendas_v20, reiniciar Odoo, actualizar el módulo y recargar el
navegador. Validación local de sintaxis; prueba ORM incluida para ejecutar en
Odoo. No se ha probado en una instancia Odoo en este entorno.

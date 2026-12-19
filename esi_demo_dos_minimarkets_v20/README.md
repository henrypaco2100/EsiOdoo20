# ESI DEMO | Dos Minimarkets + Venta de Pollo (Sucursal 2)

## Estructura (Odoo 20 Community, Ubuntu/Docker)
- **Sucursal 1 - Minimarket:** 50 productos comunes, su almacén, POS y diarios.
- **Sucursal 2 - Minimarket + Pollo:** los **mismos 50 productos comunes** y 10 productos de pollo en kg a precio de referencia Bs 15/kg, almacén, POS y diarios independientes.
- Las 50 plantillas de minimarket son **productos compartidos** (`company_id=False`) en ambas compañías. Los productos de pollo pertenecen **solo a la compañía 2**. No se generan 100 productos duplicados.
- **IMPORTANTE:** la separación operativa se implementa en este prototipo con **dos compañías**, sin tercera matriz. Eso NO determina que legalmente sean dos NIT distintos: en un negocio con un solo NIT, la contabilidad fiscal suele requerir UNA entidad y control por sucursal. Debe validarse antes de producción y, en su caso, adaptar la estructura.
- **Método de COSTO AVCO** por categorías. El precio de venta sigue siendo editable; AVCO no es un modo de cambiar precios de venta.
- 60 ilustraciones generadas y almacenadas localmente (no fotos comerciales auténticas).
- Empaques informativos de compra, sin 50 duplicaciones por presentación; venta de 1, 2 o 3 cajas en POS requiere ingreso de la cantidad total o extensión frontend de empaque.
- Diarios de venta, compra, caja y general por compañía cuando existe un plan de cuentas. **Nunca se inventa un plan fiscal ni impuestos legales automáticamente.**
- Asientos de ejemplo: aporte de capital y gasto operativo por compañía, marcados ESI-DEMO y registrados solo si existen cuentas compatibles.
- Informes sobre `account.move.line` de Odoo: **Libro diario, Libro mayor, Sumas y saldos, Balance general, Estado de resultados**, PDF y XLSX.

## Instalación
1. Usar una **base de pruebas nueva**, NO base de clientes o productiva.
2. Descomprimir el ZIP; colocar `esi_demo_dos_minimarkets_v20` en un `addons_path` montado dentro del contenedor Odoo 20 en Ubuntu.
3. Reiniciar solo el servicio Odoo correspondiente, actualizar lista de apps e instalar **ESI DEMO - Dos Minimarkets (pollo solo sucursal 2)**.
4. En **ESI Demo Retail → Instalación y estado**, revisar qué entidades se crearon y qué configuraciones contables faltan. Si faltan planes contables, configurarlos y elegir **Revisar / completar instalación**.
5. Cambiar de compañía en la interfaz para operar cada POS; probar tanto los productos compartidos como la restricción de pollo en sucursal 1.
6. Revisar plan contable, impuestos, NIT/régimen real, cuentas de ingresos, gastos, caja, clientes, proveedores, y valoración AVCO; no se puede validar fiscalmente sin esta información.
7. Contabilidad: generar un ticket POS y cerrar la sesión; comprobar los movimientos publicados, libro diario, mayor, balance y resultados.

## Comportamiento contable verificado contra documentación oficial
- AVCO cambia el costo promedio al recibir mercancía, no el precio de venta; en Odoo20 la contabilidad del inventario varía por valoración periódica/perpetua y configuración de cierre.
- Las órdenes de compra NO son asientos de deuda por sí solas. Es necesario contabilizar facturas y, en el POS, cerrar/publicar operaciones cuando corresponda.
- El instalador NO crea reportes fiscales bolivianos certificados, ni facturación electrónica SIN, ni libros tributarios homologados.

## Límites / validación
Esta versión **NO ha sido ejecutada en una instancia Odoo 20 real**; se han pasado validaciones estáticas Python/XML/CSV/ZIP. Los campos de POS, generación automática de diarios y compatibilidad contable deben comprobarse en una instancia de pruebas. El reporte de resultados y balance es auxiliar para DEMO, no un estado financiero fiscal certificado. No modifica `esi_finanzas_v20`.

## Corrección 20.0.2.0.1 (2026-12-18)
- Sustituido `security/ir.model.access.csv` por `security/ir.access.csv` con modelo Odoo 20.
- Los permisos de configuración e informes conservan acceso `cru` (crear, leer, actualizar).
- Corrige el `KeyError: ir.model.access` que impedía la instalación.
- La corrección fue verificada de forma estática; instalar en base de pruebas para descubrir eventuales errores siguientes.


## Correcciones 20.0.2.0.2
- Eliminado `report_file` de `ir.actions.report`, campo rechazado por Odoo 20.
- Se conserva `report_name` como identificador de plantilla QWeb.
- Archivo de seguridad Odoo 20: `security/ir.access.csv`.
- Comprobaciones sin servidor: XML, Python, CSV y estructura del ZIP.
- La instalación efectiva y los reportes PDF requieren prueba en Odoo 20 real.


## Correcciones v20.0.2.0.3 (Odoo 20)
- Imágenes: se escriben en `product.template.image_1920` mediante `odoo.tools.binary.BinaryBytes`, no con `bytes` base64. Corrige `TypeError: use BinaryValue instead of bytes` en `post_init_hook`.
- Exportación Excel de informes: usa igualmente `BinaryBytes` para `download_file`.
- Mantiene ajustes previos de `security/ir.access.csv` y eliminación de `report_file`.
- Verificaciones estáticas realizadas: sintaxis Python, parseo XML, manifiesto, imágenes del catálogo e integridad ZIP. **No se ha validado una instalación end-to-end en Odoo 20 real.**

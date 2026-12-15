Traslados entre sucursales — 20.0.3.4.0

Actualizar únicamente esi_sucursales_v20 de este paquete y reiniciar Odoo. Conserva las funciones anteriores del módulo, incluidos diarios y restricciones por sucursal. No modifica módulos financieros, calzados ni otros del archivo original.

Uso
1. Activar las sucursales de origen y destino en el selector nativo.
2. Crear un traslado interno de FÁBRICA (o la sucursal de origen).
3. En borrador, seleccionar Sucursal destino: CBBA o SCZ y Existencias de destino.
4. Agregar productos compartidos entre compañías y lotes cuando corresponda.
5. Confirmar y registrar las cantidades efectivamente enviadas; validar la salida.
6. Abrir el botón Recepción de sucursal en el traslado, o buscar la recepción por su documento origen en Inventario de destino. Revisar cantidades/lotes y validar la entrada.

Diseño
El destino interno de otra compañía no se inserta directamente en un movimiento de origen: se utilizan dos tramos nativos de salida y recepción con sus ubicaciones externas técnicas Customers y Vendors. El campo Existencias de destino señala el destino real. No se generan ventas, compras ni facturas por este flujo. La cuenta de valoración y sus ajustes siguen la configuración nativa; este módulo no crea asientos contables manuales.
Las ubicaciones técnicas externas no constituyen un almacén de tránsito consolidado ni una cuenta contable de mercadería en tránsito.
La recepción enlaza cada movimiento con el de origen para que Odoo20 tome el costo del tramo anterior mediante su lógica nativa de valoración entre compañías. Ambas compañías deben utilizar la misma moneda.
Los productos deben estar compartidos; lotes con el mismo nombre se crean o reutilizan en la compañía receptora. La recepción se prepara por cantidades efectivamente enviadas y permanece pendiente hasta su validación. Los envíos parciales conservan el destino en las órdenes pendientes. Los paquetes y productos en consignación requieren separarse del traslado.
No se amplían reglas globales ni se cambian las compañías de almacenes/ubicaciones. El destino se limita a sucursales activas y autorizadas. No pueden cambiarse los destinos tras confirmar. Una salida validada genera una sola recepción, protegida por bloqueo de la transacción. La devolución/corrección debe efectuarse con documentos de inventario nativos y revisión de ambos tramos.

Validación
11 pruebas locales de permisos, destinos, moneda, parciales, vínculos y vistas. No se dispone de servidor Odoo ni base del cliente en este entorno: la validación completa de existencias, lotes y valoración queda pendiente en una copia de su base antes del uso productivo.

# Unidades en compras y ventas — 20.0.3.1.1

Revisión del paquete odoo_esi: no se encontraron sobreescrituras del selector
comercial de unidades. Odoo nativo limita sus opciones a las unidades asociadas
al producto y, en compras, a las del proveedor.

Este cambio en esi_tiendas_v20 conserva esas opciones y agrega las unidades
activas que comparten la raíz de conversión de la unidad principal. Respeta
permisos y la opción general de múltiples unidades. No cambia productos,
recetas, existencias, precios guardados ni equivalencias existentes.

Ejemplo: Docena debe tener referencia Unidades y Contiene 12. Par puede tener
referencia Unidades y Contiene 2. Una unidad independiente llamada Docena sin
referencia no tiene una conversión definida y no se agrega automáticamente.
Metros y kilogramos tampoco se agregan a productos cuya referencia es Unidades.

Instalación: reemplazar esi_tiendas_v20, reiniciar Odoo y actualizar ese módulo.
Abrir de nuevo el pedido y seleccionar el producto. No requiere modificar
esi_finanzas_v20 ni reinstalar el paquete completo. Compatible con el módulo
de sucursales actualizado anteriormente.

Validación: revisión estática de todos los módulos del paquete, sintaxis Python
y empaquetado. Se incluye una prueba ORM para compras, ventas, conversión y
unidad principal derivada. La prueba requiere ejecutarse en una base Odoo;
no se ejecutó contra una instancia Odoo en este entorno.

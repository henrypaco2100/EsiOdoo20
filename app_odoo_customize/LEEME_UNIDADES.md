Corrección de unidades y limpieza de valoración — 20.0.3.3.2

1. Actualizar app_odoo_customize y reiniciar Odoo.
2. En el perfil de limpieza, marcar únicamente Ajustes de valoración (Odoo 20) para eliminar product.value de las sucursales seleccionadas. La opción Movimientos e inventario también incluye esos ajustes.
3. Mantener desmarcados Productos y variantes y Listas de materiales para conservar el catálogo y las recetas.
4. Calcular vista previa y ejecutar con la confirmación habitual del módulo.
5. En el producto, Corregir unidad tras reinicio: seleccionar Unidades, revisar y aplicar.

Se conservan los IDs y cantidades numéricas de las recetas. Se corrige su unidad junto con la del producto. No se interpreta que un paquete equivale a un número de unidades: esta operación corrige una unidad que estaba mal asignada desde el inicio.
Recetas con una tercera unidad requieren revisar equivalencias. No se permite el cambio mientras haya historial de stock, ventas, compras, contabilidad, valoración, producción, existencias o reservas. Las recetas por sí solas ya no bloquean. Las sucursales de todas las recetas deben estar activas y autorizadas.
Borrar product.value elimina su historial, no cambia el costo actual ni revierte un asiento contable. No sustituye el cierre de gestión.

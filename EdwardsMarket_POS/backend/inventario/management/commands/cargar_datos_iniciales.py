from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from inventario.models import Categoria, Producto, Proveedor
from inventario.services import InventarioService, ProductoService

CATEGORIAS = [
    ("ABARROTES", "Productos de despensa en general"),
    ("BEBIDAS", "Gaseosas, jugos, agua y bebidas en general"),
    ("LACTEOS", "Leche, yogurt, queso y derivados"),
    ("LIMPIEZA", "Productos de limpieza para el hogar"),
    ("CUIDADO PERSONAL", "Higiene y cuidado personal"),
]

# (código de barra de ejemplo, nombre, categoría, precio, costo, stock, stock mínimo)
PRODUCTOS = [
    ("7751271013131", "Inca Kola 500ml", "BEBIDAS", "2.50", "1.80", 48, 12),
    ("7750885001018", "Coca-Cola 500ml", "BEBIDAS", "2.50", "1.75", 36, 12),
    ("7751271003018", "Agua San Luis 625ml", "BEBIDAS", "1.50", "0.90", 0, 10),
    ("7750243000019", "Leche Gloria 400g", "LACTEOS", "4.20", "3.40", 30, 10),
    ("7750243001016", "Yogurt Gloria 1L", "LACTEOS", "7.90", "6.20", 12, 4),
    ("7750151001015", "Arroz Costeño 1kg", "ABARROTES", "4.80", "3.90", 40, 10),
    ("7751271000017", "Aceite Primor 1L", "ABARROTES", "9.50", "7.80", 20, 6),
    ("7750885002015", "Azúcar Rubia 1kg", "ABARROTES", "4.20", "3.40", 25, 8),
    ("7751271002011", "Detergente Bolívar 500g", "LIMPIEZA", "6.50", "5.00", 15, 5),
    ("7750151002012", "Jabón Protex 110g", "CUIDADO PERSONAL", "3.80", "2.80", 3, 5),
]

USUARIOS = [
    ("cajero1", "Carlos Cajero", "70000001", "CAJERO", "cajero123"),
    ("supervisor1", "Sofía Supervisora", "70000002", "SUPERVISOR", "supervisor123"),
]


class Command(BaseCommand):
    help = "Carga categorías, proveedor, productos y usuarios de ejemplo (idempotente)."

    def handle(self, *args, **options):
        categorias = {}
        for nombre, descripcion in CATEGORIAS:
            categorias[nombre], _ = Categoria.objects.get_or_create(
                nombre=nombre, defaults={"descripcion": descripcion}
            )

        Proveedor.objects.get_or_create(
            ruc="20123456789",
            defaults={"nombre": "Distribuidora Lambayeque SAC", "contacto": "Ventas", "telefono": "074-123456"},
        )

        for codigo, nombre, cat, precio, costo, stock, minimo in PRODUCTOS:
            producto, creado = Producto.objects.get_or_create(
                codigo_barra=codigo,
                defaults={
                    "nombre": nombre, "categoria": categorias[cat],
                    "precio_venta": Decimal(precio), "costo": Decimal(costo),
                    "stock_actual": stock, "stock_minimo": minimo,
                },
            )
            if creado:
                InventarioService.actualizar_alertas(producto)

        User = get_user_model()
        User.objects.filter(is_superuser=True).exclude(rol="ADMIN").update(rol="ADMIN")
        for username, nombre, doc, rol, password in USUARIOS:
            if not User.objects.filter(username=username).exists():
                User.objects.create_user(
                    username=username, password=password, documento=doc,
                    rol=rol, first_name=nombre,
                )

        ProductoService.invalidar_busquedas()
        self.stdout.write(self.style.SUCCESS("Datos iniciales cargados."))
        self.stdout.write("Usuarios de prueba: cajero1 / cajero123  y  supervisor1 / supervisor123")

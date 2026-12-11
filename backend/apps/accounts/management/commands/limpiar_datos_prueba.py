"""
Limpieza controlada de datos de prueba en producción.

Uso:
    python manage.py limpiar_datos_prueba            # Simulación (no borra nada)
    python manage.py limpiar_datos_prueba --ejecutar # Borra todo en una única transacción

Reglas de seguridad:
- Selección por listas EXPLÍCITAS (correos exactos), nunca por patrones.
- Lista protegida fija: si cualquier borrado alcanzara un registro protegido, se aborta todo.
- Cualquier usuario que no esté ni en la lista protegida ni en la de eliminación aborta la ejecución
  (evita borrar clientes nuevos registrados después del inventario).
"""
from collections import Counter

from django.core.management.base import BaseCommand, CommandError
from django.db import router, transaction
from django.db.models.deletion import Collector

from apps.accounts.models import User
from apps.businesses.models import Negocio, Local

USUARIOS_PROTEGIDOS = {
    'valentina@lascincohermanas.cl',   # Las Cinco Hermanas (cliente que pagó)
    'ppfernandez@legalthink.cl',       # Mentor Coffee (cliente externo)
    'ppfernaz@gmail.com',              # Mentor Coffee (segunda cuenta del mismo cliente)
    'super@clientbeat.cl',             # Superusuario técnico
    'admin@clientbeat.cl',             # Admin soporte
    'valemarchant89@gmail.com',        # Admin soporte equipo
    'andresbrowned@icloud.com',        # Admin soporte equipo
}
NEGOCIOS_PROTEGIDOS = {'Las Cinco Hermanas', 'Mentor Coffee'}

USUARIOS_A_ELIMINAR = {
    # Cuentas personales / pruebas manuales
    'nnavarrog2@uft.edu', 'nnavarrogarrido02@gmail.com', 'nnavarrogarrido@gmail.com',
    'nicolasnavarrogarrido@gmail.com', 'nnavr@gmail.com', 'cimapilates@gmail.com',
    'contacto@cimapilates.cl', 'pruebaonboarding@clientbeat.cl', 'contactoclientbeat@gmail.com',
    'asdsad@cmpc.cl', 'adsd@gmail.com', 'asda@gmail.com', 'asdasdasd@gmail.com',
    'asdsad@gmail.com', 'asdsaasdd@gmail.com',
    # Cuentas demo / E2E
    'dueno@negociodemo.cl', 'usuario.equipo@negociodemo.cl', 'dueno@clientbeat.cl',
    'e2e.flow.demo@clientbeat.cl',
    # Usuarios generados por pruebas automáticas
    'testuser_4f2c7b2c@example.com', 'testuser_b0ab7b5c@example.com', 'testuser_c4bcc6db@example.com',
    'testuser_1ef8ce36@example.com', 'testuser_d85f2d94@example.com', 'testuser_09a30ad1@example.com',
    'testuser_00539330@example.com', 'testuser_6b23709e@example.com', 'testuser_1dbc5960@example.com',
    'testuser_181cc16a@example.com',
    'speedtest_99645a7c@example.com', 'speedtest_a6f2eb71@example.com', 'speedtest_c4755a6d@example.com',
    'speedtest_2800e443@example.com',
    'debug_user_123@example.com', 'debug_user_999@example.com',
}

# Respuestas QR de prueba dentro de un negocio protegido (se borran solo las respuestas, no el negocio)
NEGOCIOS_LIMPIAR_RESPUESTAS_QR = {'Las Cinco Hermanas'}


class Command(BaseCommand):
    help = 'Elimina datos de prueba (usuarios, negocios, encuestas, auditoría) respetando una lista protegida.'

    def add_arguments(self, parser):
        parser.add_argument('--ejecutar', action='store_true', help='Ejecuta el borrado real (por defecto solo simula).')

    def _collect(self, querysets):
        using = router.db_for_write(User)
        collector = Collector(using=using)
        for qs in querysets:
            collector.collect(qs)
        return collector

    def _resumen(self, collector):
        conteo = Counter()
        for model, objs in collector.data.items():
            conteo[model._meta.label] += len(objs)
        for qs in collector.fast_deletes:
            conteo[qs.model._meta.label] += qs.count()
        return conteo

    def _validar(self, collector):
        protegidos_user_ids = set(User.objects.filter(email__in=USUARIOS_PROTEGIDOS).values_list('pk', flat=True))
        protegidos_neg_ids = set(Negocio.objects.filter(nombre__in=NEGOCIOS_PROTEGIDOS).values_list('pk', flat=True))
        protegidos_local_ids = set(Local.objects.filter(negocio_id__in=protegidos_neg_ids).values_list('pk', flat=True))
        for model, objs in collector.data.items():
            ids = {o.pk for o in objs}
            if model is User and ids & protegidos_user_ids:
                raise CommandError('ABORTADO: el borrado alcanzaría un USUARIO protegido.')
            if model is Negocio and ids & protegidos_neg_ids:
                raise CommandError('ABORTADO: el borrado alcanzaría un NEGOCIO protegido.')
            if model is Local and ids & protegidos_local_ids:
                raise CommandError('ABORTADO: el borrado alcanzaría un LOCAL protegido.')
        for qs in collector.fast_deletes:
            if qs.model is User and qs.filter(pk__in=protegidos_user_ids).exists():
                raise CommandError('ABORTADO: fast-delete alcanzaría un USUARIO protegido.')
            if qs.model is Negocio and qs.filter(pk__in=protegidos_neg_ids).exists():
                raise CommandError('ABORTADO: fast-delete alcanzaría un NEGOCIO protegido.')
            if qs.model is Local and qs.filter(pk__in=protegidos_local_ids).exists():
                raise CommandError('ABORTADO: fast-delete alcanzaría un LOCAL protegido.')

    def handle(self, *args, **options):
        from apps.encuestas.models import RespuestaEncuesta
        from apps.adminpanel.models import AuditoriaAdmin, SolicitudARCOPB

        ejecutar = options['ejecutar']
        self.stdout.write('=== MODO EJECUCIÓN REAL ===' if ejecutar else '=== MODO SIMULACIÓN (no se borra nada) ===')

        # 1. Verificación de cobertura: ningún usuario "desconocido"
        todos = set(User.objects.values_list('email', flat=True))
        desconocidos = todos - USUARIOS_PROTEGIDOS - USUARIOS_A_ELIMINAR
        if desconocidos:
            raise CommandError(f'ABORTADO: hay usuarios no clasificados (posibles clientes nuevos): {sorted(desconocidos)}')
        faltan_protegidos = USUARIOS_PROTEGIDOS - todos
        if faltan_protegidos:
            self.stdout.write(self.style.WARNING(f'Aviso: protegidos no encontrados: {sorted(faltan_protegidos)}'))

        # 2. Construcción de querysets
        usuarios_qs = User.objects.filter(email__in=USUARIOS_A_ELIMINAR)
        negocios_qs = Negocio.objects.exclude(nombre__in=NEGOCIOS_PROTEGIDOS)
        respuestas_qs = RespuestaEncuesta.objects.filter(local__negocio__nombre__in=NEGOCIOS_LIMPIAR_RESPUESTAS_QR)
        auditoria_qs = AuditoriaAdmin.objects.all()
        arco_qs = SolicitudARCOPB.objects.all()

        # Los negocios protegidos deben pertenecer a dueños protegidos
        for n in Negocio.objects.filter(nombre__in=NEGOCIOS_PROTEGIDOS).select_related('dueño'):
            if n.dueño and n.dueño.email not in USUARIOS_PROTEGIDOS:
                raise CommandError(f'ABORTADO: el negocio protegido {n.nombre} pertenece a {n.dueño.email}, que no está protegido.')

        collector = self._collect([negocios_qs, usuarios_qs, respuestas_qs, auditoria_qs, arco_qs])
        self._validar(collector)

        conteo = self._resumen(collector)
        self.stdout.write(f'\nUsuarios a eliminar: {usuarios_qs.count()}')
        self.stdout.write(f'Negocios a eliminar: {negocios_qs.count()} -> {sorted(set(negocios_qs.values_list("nombre", flat=True)))}')
        self.stdout.write('\nRegistros afectados por tabla (incluye cascada):')
        for label, c in sorted(conteo.items()):
            self.stdout.write(f'  {label}: {c}')

        if not ejecutar:
            self.stdout.write(self.style.WARNING('\nSimulación terminada. Ejecuta con --ejecutar para aplicar.'))
            return

        with transaction.atomic():
            collector = self._collect([negocios_qs, usuarios_qs, respuestas_qs, auditoria_qs, arco_qs])
            self._validar(collector)
            total, detalle = collector.delete()
            # Verificación post-borrado dentro de la transacción
            for email in USUARIOS_PROTEGIDOS & todos:
                if not User.objects.filter(email=email).exists():
                    raise CommandError(f'ABORTADO (rollback): se perdió el usuario protegido {email}')
            for nombre in NEGOCIOS_PROTEGIDOS:
                if not Negocio.objects.filter(nombre=nombre).exists():
                    raise CommandError(f'ABORTADO (rollback): se perdió el negocio protegido {nombre}')

        self.stdout.write(self.style.SUCCESS(f'\n[OK] Eliminados {total} registros en total.'))
        for label, c in sorted(detalle.items()):
            self.stdout.write(f'  {label}: {c}')

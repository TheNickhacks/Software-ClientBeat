from django.core.management.base import BaseCommand
from apps.billing.management.commands.procesar_ciclos_vencidos import enviar_avisos_previos_cobro


class Command(BaseCommand):
    help = "Envía avisos por correo 2 días antes de cada cobro automático mensual en Flow (idempotente por ciclo)."

    def add_arguments(self, parser):
        parser.add_argument(
            '--dias',
            type=int,
            default=2,
            help='Días de anticipación antes del cobro automático (por defecto: 2).',
        )

    def handle(self, *args, **options):
        dias = options['dias']
        self.stdout.write(f"=== Enviando avisos previos ({dias} días antes del cobro automático) ===")
        stats = enviar_avisos_previos_cobro(stdout=self.stdout, dias_anticipacion=dias)
        self.stdout.write(
            self.style.SUCCESS(
                f"[OK] Evaluadas: {stats['evaluadas']} | Enviados: {stats['enviados']} | "
                f"Omitidos duplicados: {stats['omitidos_duplicado']} | Omitidos sin datos: {stats['omitidos_sin_datos']}"
            )
        )

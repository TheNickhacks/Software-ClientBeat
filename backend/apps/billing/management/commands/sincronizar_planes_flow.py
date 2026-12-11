from django.core.management.base import BaseCommand
from apps.billing.models import Suscripcion, EstadoSuscripcionChoices
from apps.billing.flow_service import FlowService
from core.url_utils import build_site_url


class Command(BaseCommand):
    help = "Sincroniza el urlCallback de producción (https://clientbeat.cl/billing/flow/webhook/) en los planes ya creados en Flow."

    def handle(self, *args, **options):
        flow_service = FlowService()
        callback_url = build_site_url('billing:flow_webhook')
        self.stdout.write(f"=== Sincronizando planes en Flow con urlCallback: {callback_url} ===")

        if flow_service.is_mock:
            self.stdout.write(self.style.WARNING("FlowService está en modo Mock (sin FLOW_API_KEY real)."))
            return

        suscripciones = (
            Suscripcion.objects.select_related('negocio', 'plan')
            .filter(flow_plan_id__isnull=False)
            .exclude(flow_plan_id='')
            .filter(estado__in=[EstadoSuscripcionChoices.ACTIVA, EstadoSuscripcionChoices.EN_GRACIA, EstadoSuscripcionChoices.PENDIENTE])
        )
        vistos = set()
        actualizados = 0
        for sus in suscripciones:
            if sus.flow_plan_id in vistos:
                continue
            vistos.add(sus.flow_plan_id)
            cant_locales = sus.negocio.locales.filter(estado='ACTIVO').count() or 1
            monto = sus.plan.calcular_monto_mensual(cant_locales) if sus.plan else 0
            resp = flow_service.sincronizar_o_crear_plan(
                plan_id=sus.flow_plan_id,
                nombre=f"ClientBeat {sus.plan.get_nombre_mostrar()} ({cant_locales} sucursales)",
                monto_clp=monto,
                intervalo=3,
                trial_period_days=0,
                url_callback=callback_url,
            )
            if resp.get('error'):
                self.stdout.write(self.style.ERROR(f"[ERROR] Plan {sus.flow_plan_id}: {resp.get('error')}"))
            else:
                actualizados += 1
                self.stdout.write(self.style.SUCCESS(f"[OK] Plan {sus.flow_plan_id} sincronizado con {callback_url}"))

        self.stdout.write(self.style.SUCCESS(f"Total planes sincronizados: {actualizados}"))

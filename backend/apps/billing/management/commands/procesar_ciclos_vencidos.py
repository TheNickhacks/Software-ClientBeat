import logging
from datetime import timedelta
from django.core.management.base import BaseCommand
from django.utils import timezone
from django.conf import settings
from apps.billing.models import (
    Suscripcion,
    EstadoSuscripcionChoices,
    RegistroCobranza,
    TipoRegistroCobranzaChoices,
)
from apps.billing.views import enviar_email_evento_facturacion

logger = logging.getLogger('clientbeat')


def enviar_avisos_previos_cobro(stdout=None, dias_anticipacion: int = 2) -> dict:
    """
    Detecta suscripciones ACTIVAS con renovación automática y tarjeta enrolada cuyo próximo
    cobro automático ocurra en `dias_anticipacion` días (por defecto 2 días) y envía un correo
    de aviso previo al responsable de la cuenta.
    Evita envíos duplicados por ciclo de facturación mediante `RegistroCobranza`.
    """
    ahora = timezone.now()
    fecha_objetivo = timezone.localdate(ahora) + timedelta(days=dias_anticipacion)
    ciclo_tag = fecha_objetivo.strftime('%Y-%m-%d')

    stats = {
        'evaluadas': 0,
        'enviados': 0,
        'omitidos_duplicado': 0,
        'omitidos_sin_datos': 0,
    }

    qs = Suscripcion.objects.select_related('negocio', 'negocio__dueño', 'plan').filter(
        estado=EstadoSuscripcionChoices.ACTIVA,
        renovacion_automatica=True,
    )

    for sus in qs:
        fecha_cobro_dt = sus.proximo_ciclo or sus.fecha_vencimiento
        if not fecha_cobro_dt:
            continue
        if timezone.localdate(fecha_cobro_dt) != fecha_objetivo:
            continue

        stats['evaluadas'] += 1

        # Validar tarjeta enrolada y responsable con correo
        dueno = sus.negocio.dueño if sus.negocio else None
        if not sus.tarjeta_enrolada:
            stats['omitidos_sin_datos'] += 1
            logger.info('[Aviso Previo] Suscripción %s omitida: sin tarjeta enrolada.', sus.id)
            continue
        if not dueno or not dueno.email:
            stats['omitidos_sin_datos'] += 1
            logger.warning('[Aviso Previo] Suscripción %s omitida: negocio sin titular/email definido.', sus.id)
            continue

        # Deduplicación estricta por ciclo (fecha objetivo YYYY-MM-DD)
        asunto_key = f'[Ciclo {ciclo_tag}] Aviso previo cobro automático ({sus.plan.get_nombre_mostrar() if sus.plan else "ClientBeat"})'
        ya_enviado = RegistroCobranza.objects.filter(
            suscripcion=sus,
            tipo=TipoRegistroCobranzaChoices.AVISO_VENCIMIENTO,
            enviado=True,
            asunto__contains=f'[Ciclo {ciclo_tag}]',
        ).exists()
        if ya_enviado:
            stats['omitidos_duplicado'] += 1
            continue

        cant_locales = sus.negocio.locales.filter(estado='ACTIVO').count() or 1
        monto = sus.plan.calcular_monto_mensual(cant_locales) if sus.plan else 0
        ok = enviar_email_evento_facturacion(sus, 'aviso_previo', monto=monto)
        if ok is not False:
            RegistroCobranza.objects.create(
                suscripcion=sus,
                tipo=TipoRegistroCobranzaChoices.AVISO_VENCIMIENTO,
                enviado=True,
                fecha_envio=ahora,
                destinatario=dueno.email,
                asunto=asunto_key[:255],
            )
            stats['enviados'] += 1
            if stdout:
                stdout.write(f"[AVISO PREVIO 2D] Enviado a {dueno.email} ({sus.negocio.nombre}) para cobro {ciclo_tag}.")

    return stats


def ejecutar_barrido_ciclos_vencidos(stdout=None) -> dict:
    """
    Revisa todas las suscripciones activas, vencidas o en período de gracia:
      1. Si venció hoy y está dentro de los 3 días de gracia -> pasa a EN_GRACIA y envía alerta inicial.
      2. Si está en EN_GRACIA y le queda 1 día restante -> envía recordatorio urgente ('ultima_advertencia').
      3. Si superó los 3 días de gracia -> pasa a SUSPENDIDA (activa Hard Paywall) y envía correo de suspensión.
    """
    ahora = timezone.now()
    stats = {
        'pasadas_a_gracia': 0,
        'ultimas_advertencias': 0,
        'suspendidas': 0,
    }

    qs = Suscripcion.objects.select_related('negocio', 'negocio__dueño', 'plan').filter(
        estado__in=[
            EstadoSuscripcionChoices.ACTIVA,
            EstadoSuscripcionChoices.VENCIDA,
            EstadoSuscripcionChoices.EN_GRACIA,
        ],
        fecha_vencimiento__lt=ahora,
    )

    for sus in qs:
        dias_gracia = sus.dias_gracia or getattr(settings, 'FLOW_DIAS_GRACIA_IMPAGO', 3)
        limite_gracia = sus.fecha_vencimiento + timedelta(days=dias_gracia)

        if ahora > limite_gracia:
            # Superó los días de gracia -> Suspender acceso definitivamente
            sus.estado = EstadoSuscripcionChoices.SUSPENDIDA
            sus.save(update_fields=['estado'])
            enviar_email_evento_facturacion(sus, 'suspension')
            stats['suspendidas'] += 1
            if stdout:
                stdout.write(f"[SUSPENDIDA] Negocio '{sus.negocio.nombre}' superó los {dias_gracia} días de gracia.")
        else:
            # Aún está dentro de los 3 días de gracia
            cambio_a_gracia = False
            if sus.estado != EstadoSuscripcionChoices.EN_GRACIA:
                sus.estado = EstadoSuscripcionChoices.EN_GRACIA
                sus.save(update_fields=['estado'])
                cambio_a_gracia = True
                stats['pasadas_a_gracia'] += 1

            dias_rest = sus.dias_restantes_gracia()
            if dias_rest == 1:
                enviar_email_evento_facturacion(sus, 'ultima_advertencia')
                stats['ultimas_advertencias'] += 1
                if stdout:
                    stdout.write(f"[ULTIMA ADVERTENCIA - 1 DIA] Negocio '{sus.negocio.nombre}'.")
            elif cambio_a_gracia:
                enviar_email_evento_facturacion(sus, 'gracia')
                if stdout:
                    stdout.write(f"[EN GRACIA - {dias_rest} DIAS] Negocio '{sus.negocio.nombre}'.")

    return stats


class Command(BaseCommand):
    help = "Procesa diariamente los períodos de gracia (3 días), recordatorios Dunning y suspensiones por impago en Flow."

    def handle(self, *args, **options):
        self.stdout.write("=== Iniciando barrido diario de suscripciones, avisos previos y períodos de gracia Flow ===")
        avisos = enviar_avisos_previos_cobro(stdout=self.stdout, dias_anticipacion=2)
        stats = ejecutar_barrido_ciclos_vencidos(stdout=self.stdout)
        self.stdout.write(
            self.style.SUCCESS(
                f"[OK] Barrido completado: {avisos['enviados']} avisos previos (2d) | "
                f"{stats['pasadas_a_gracia']} en gracia | "
                f"{stats['ultimas_advertencias']} últimas advertencias | "
                f"{stats['suspendidas']} cuentas suspendidas."
            )
        )


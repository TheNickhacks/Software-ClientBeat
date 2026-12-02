import logging
from django.utils.deprecation import MiddlewareMixin
from django.shortcuts import redirect
from django.urls import reverse
from django.contrib import messages
from apps.billing.models import Suscripcion, EstadoSuscripcionChoices

logger = logging.getLogger('clientbeat')


class SubscriptionRequiredMiddleware(MiddlewareMixin):
    """
    Middleware de control de acceso por Suscripción (Hard Paywall).
    Verifica que el negocio activo del usuario cuente con una suscripción válida y pagada.
    Si la suscripción está suspendida, vencida (fuera del período de gracia) o cancelada,
    bloquea el acceso a las funciones del Dashboard y redirige a la pantalla de regularización.
    """

    EXEMPT_URL_PREFIXES = (
        '/static/',
        '/media/',
        '/favicon.ico',
        '/admin/',
        '/admin-panel/',
        '/admin-soporte/',
        '/accounts/login/',
        '/accounts/logout/',
        '/accounts/password-reset/',
        '/accounts/password_reset/',
        '/accounts/reset/',
        '/accounts/invitacion/',
        '/accounts/registro/',
        '/accounts/register/',
        '/accounts/onboarding/',
        '/billing/flow/',
        '/billing/bloqueado/',
        '/encuestas/publica/',
        '/encuestas/respondida/',
        '/e/',
        '/qr/',
        '/geo/',
        '/legal/',
        '/api/encuestas/',
        '/terminos-y-condiciones/',
        '/politica-de-privacidad/',
    )

    EXEMPT_EXACT_URLS = (
        '/',
        '/accounts/logout/',
    )

    def process_request(self, request):
        path = request.path_info

        # 1. Omitir URLs públicas, de autenticación, onboarding y webhooks
        if path in self.EXEMPT_EXACT_URLS:
            return None
        for prefix in self.EXEMPT_URL_PREFIXES:
            if path.startswith(prefix):
                return None

        # 2. Solo evaluar usuarios autenticados
        if not getattr(request, 'user', None) or not request.user.is_authenticated:
            return None

        # 3. Personal de soporte y superusuarios tienen pase libre
        if getattr(request.user, 'is_admin_soporte', False) or getattr(request.user, 'is_staff', False):
            return None

        # 4. Obtener negocio activo (inyectado previamente por TenantMiddleware)
        negocio = getattr(request, 'negocio', None)
        if not negocio:
            # Dueño autenticado sin negocio configurado: obligar a completar Paso 2 del onboarding
            if getattr(request.user, 'rol', None) == 'DUENO':
                return redirect(f"{reverse('onboarding')}?paso=2")
            return None

        # 5. Obtener suscripción del negocio
        suscripcion = Suscripcion.objects.select_related('plan').filter(negocio=negocio).first()
        request.suscripcion = suscripcion

        # Si no existe suscripción o sigue PENDIENTE de pago inicial:
        # no permitir entrar a la web (ni siquiera a /accounts/perfil/); dirigir al Paso 3 para pagar en Flow.
        # (Si un administrador otorgó una demo manual, la suscripción estará en estado ACTIVA y pasa normalmente.)
        if not suscripcion or suscripcion.estado == EstadoSuscripcionChoices.PENDIENTE:
            return redirect(f"{reverse('onboarding')}?paso=3")

        # 6. Evaluar bloqueo estricto (Hard Paywall para cuentas ya activadas que vencieron/suspendieron)
        if suscripcion.esta_bloqueada():
            # Permitir acceso al perfil para ver comprobantes/regularizar, bloqueando el resto
            if path.startswith('/accounts/perfil/'):
                return None
            return redirect('billing:bloqueado')

        # 7. Si está en período de gracia (dentro de los 3 días tras fallo de cobro)
        if suscripcion.en_periodo_gracia():
            request.en_periodo_gracia = True
            request.dias_restantes_gracia = suscripcion.dias_restantes_gracia()

        return None

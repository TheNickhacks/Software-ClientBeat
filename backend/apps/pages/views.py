from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.conf import settings
from django.core.cache import cache
from datetime import datetime

from apps.accounts.onboarding_service import onboarding_pendiente, onboarding_siguiente_paso


TERMINOS_Y_CONDICIONES = """
1. OBJETO Y ACEPTACIÓN
Client Beat es una plataforma de software como servicio (SaaS) que permite a dueños de negocios monitorear, en un panel centralizado, su reputación digital, compararla con la de sus competidores directos y capturar la opinión de sus propios clientes en el punto de venta, sin requerir conocimientos técnicos.
Al registrarse, acceder o utilizar el Servicio, el Cliente acepta íntegra y vinculantemente estos Términos y Condiciones. Si el Cliente no está de acuerdo con ellos, deberá abstenerse de registrarse o de utilizar la plataforma.

2. DEFINICIONES
Cliente: persona natural o jurídica que se registra y contrata el Servicio para su negocio.
Servicio o Plataforma: Client Beat, incluyendo su sitio web, panel de administración, motor de reputación y benchmarking, módulo de encuestas por código QR, motor de análisis de sentimiento y pasarela de pagos integrada.
Tenant: la instancia lógica y aislada de datos correspondiente a cada Cliente dentro de la arquitectura multi-tenant de la Plataforma.

3. DESCRIPCIÓN DEL SERVICIO (PLAN MVP)
El plan inicial contratado comprende:
• Reputación y benchmarking de competencia mediante Google Places API.
• Captura de voz directa mediante encuestas QR (NPS y CSAT).
• Motor de análisis de sentimiento léxico con modismos chilenos.
• Ciclo completo de suscripción y pago a través de Flow.

4. REGISTRO Y CUENTA
El Cliente debe ser mayor de 18 años y declarar esta condición al registrarse.
Client Beat no almacena contraseñas en texto plano ni tiene acceso a la contraseña del Cliente.
El Cliente es responsable de la confidencialidad de sus credenciales.

5. CONDICIONES ECONÓMICAS Y FACTURACIÓN
Los precios se expresan en UF o CLP, netos de IVA, conforme a la práctica comercial chilena.
La suscripción se renueva automáticamente al vencimiento de cada ciclo de facturación salvo cancelación oportuna.
En caso de mora, el acceso a la Plataforma podrá suspenderse.

6. PASARELA DE PAGOS FLOW
El cobro se procesa exclusivamente en los servidores de Flow. Client Beat no almacena datos de tarjetas.
Las notificaciones de pago se validan mediante firma digital antes de activar suscripciones.

7. PROPIEDAD INTELECTUAL
Client Beat conserva todos los derechos sobre su software, algoritmos y diseño. El Cliente conserva la titularidad de sus propios datos.

8. DISPONIBILIDAD Y RESPONSABILIDAD
El Servicio se presta "tal como está". La responsabilidad de Client Beat se limita al monto pagado en los últimos 12 meses.

9. PROTECCIÓN DE DATOS PERSONALES
Client Beat SpA (RUT 77.607.311-3) actúa como responsable del tratamiento. Los titulares pueden ejercer sus derechos ARCOPB al correo contactoclientbeat@gmail.com.

10. LEY APLICABLE Y JURISDICCIÓN
Estos Términos se rigen por las leyes de la República de Chile y se someten a la jurisdicción de los tribunales ordinarios justicia.

Versión inicial — Agosto 2026.
"""

POLITICA_PRIVACIDAD = """
1. RESPONSABLE DEL TRATAMIENTO
Nombre: Client Beat SpA
RUT: 77.607.311-3
Domicilio: Asturias 790 E, Rancagua
Correo contacto: contactoclientbeat@gmail.com

2. CATEGORÍAS DE DATOS
• Datos del Cliente: nombre o razón social, RUT, rubro, datos de contacto, credenciales, facturación.
• Datos de clientes finales: respuestas de satisfacción, comentarios, calificaciones, reseñas públicas de Google.
• Datos de navegación: registros técnicos de acceso, direcciones IP, logs de actividad.

3. FINALIDAD DEL TRATAMIENTO
• Gestión del registro y la relación contractual.
• Prestación del Servicio: reputación, benchmarking, encuestas, análisis de sentimiento.
• Cumplimiento de obligaciones legales y tributarias.

4. BASE DE LICITUD
El tratamiento se funda en la ejecución del contrato (servicio contratado), el consentimiento del titular (encuestas QR) y el interés legítimo del responsable (benchmarking anonimizado).

5. DERECHOS DEL TITULAR (ARCOPB)
Todo titular puede ejercer gratuitamente sus derechos de Acceso, Rectificación, Cancelación/Supresión, Oposición, Portabilidad y Bloqueo escribiendo a contactoclientbeat@gmail.com. Plazo de respuesta: 30 días, prorrogables por 30 más.

6. CONSERVACIÓN
• Datos tributarios: 6 años.
• Logs de navegación: 12 meses.
• Datos de encuestas: hasta que el titular solicite su supresión.

7. TRANSFERENCIAS INTERNACIONALES
Neon (PostgreSQL), Google Places API y proveedores de correo pueden implicar transferencias internacionales. Se adoptan las garantías legales correspondientes.

8. SEGURIDAD
Aislamiento lógico multi-tenant, cifrado SSL/TLS, hashing de credenciales, respaldos periódicos y procedimiento de notificación de brechas.

9. NOTIFICACIÓN DE BRECHAS
En caso de vulnerabilidad relevante, se notificará a la Agencia de Protección de Datos y a los titulares afectados sin dilación indebida.
"""

POLITICA_COOKIES = """
¿Qué son las cookies?
Las cookies son pequeños archivos de texto que se almacenan en tu navegador al visitar una página web. Nos permiten recordar tus preferencias y mejorar la experiencia.

Cookies que utilizamos en Client Beat:
1. Cookies esenciales: necesarias para el funcionamiento del sitio (sesión de usuario, carrito, seguridad CSRF). No pueden desactivarse.
2. Cookies analíticas (opcionales): para medir el tráfico y mejorar el servicio.

Cómo gestionar las cookies
Puedes eliminar o bloquear las cookies desde la configuración de tu navegador. Ten en cuenta que algunas funcionalidades del sitio podrían dejar de funcionar correctamente.

Al continuar navegando por www.clientbeat.cl, aceptas nuestra política de cookies.
"""


_CONTENIDOS_LEGALES = {
    'terminos': {
        'titulo': 'Términos y Condiciones de Servicio',
        'fecha': '04 de Agosto del 2026',
        'contenido': TERMINOS_Y_CONDICIONES.strip(),
    },
    'privacidad': {
        'titulo': 'Política de Privacidad y Protección de Datos',
        'fecha': '04 de Agosto del 2026',
        'contenido': POLITICA_PRIVACIDAD.strip(),
    },
    'cookies': {
        'titulo': 'Política de Cookies',
        'fecha': '04 de Agosto del 2026',
        'contenido': POLITICA_COOKIES.strip(),
    },
}


TEMPORALIDAD_CHOICES = [
    ('SEMANAL', 'Semanal (7 días)', 7),
    ('MENSUAL', 'Mensual (30 días)', 30),
    ('TRIMESTRAL', 'Trimestral (90 días)', 90),
    ('SEMESTRAL', 'Semestral (180 días)', 180),
    ('ANUAL', 'Anual (365 días)', 365),
]


UBICACION_CHOICES = [
    ('KM_5',     'Hasta 5 km',     5),
    ('KM_10',    'Hasta 10 km',    10),
    ('KM_MAS_10','Más de 10 km',   9999),
    ('COMUNAL',  'Comunal',        None),
    ('REGIONAL', 'Regional',       None),
    ('NACIONAL', 'Nacional',       None),
]


NPS_CAT_CHOICES = [
    ('TODOS', 'Todas las categorías'),
    ('PROMOTOR', 'Solo Promotores (NPS 9-10)'),
    ('PASIVO', 'Solo Pasivos (NPS 7-8)'),
    ('DETRACTOR', 'Solo Detractores (NPS 0-6)'),
]


DIMENSIONES_TEMATICAS = {
    'ATENCION': {
        'nombre': 'Atención al Cliente',
        'icono': 'fa-user-tie',
        'color': 'cbblue',
        'keywords': ['atención', 'atencion', 'personal', 'trato', 'amable', 'amabilidad',
                     'rápido', 'rapido', 'velocidad', 'espera', 'demora', 'lento',
                     'caja', 'pago', 'horario', 'empleado', 'mozo', 'asesor', 'asesor',
                     'ayuda', 'amigable', 'cordial', 'grosero', 'mala atención', 'mal atendido'],
    },
    'PRODUCTO': {
        'nombre': 'Producto / Servicio',
        'icono': 'fa-mug-hot',
        'color': 'amber',
        'keywords': ['producto', 'comida', 'bebida', 'café', 'cafe', 'alimento', 'calidad',
                     'precio', 'variedad', 'fresco', 'frescura', 'presentación', 'presentacion',
                     'rico', 'sabor', 'soso', 'malo', 'barato', 'caro', 'cantidad', 'porción',
                     'porcion', 'servicio', 'resultado', 'stock', 'disponible', 'talla', 'modelo'],
    },
    'ESPACIO': {
        'nombre': 'Espacio / Ambiente',
        'icono': 'fa-couch',
        'color': 'purple',
        'keywords': ['local', 'ambiente', 'lugar', 'espacio', 'música', 'musica', 'decoración',
                     'decoracion', 'iluminación', 'iluminacion', 'temperatura', 'acogedor',
                     'cómodo', 'comodo', 'mobiliario', 'mesa', 'silla', 'sucio', 'desorden',
                     'orden', 'grande', 'pequeño', 'pequeno', 'ruido', 'silencio', 'estacionamiento'],
    },
    'LIMPIEZA': {
        'nombre': 'Limpieza e Higiene',
        'icono': 'fa-soap',
        'color': 'emerald',
        'keywords': ['limpio', 'limpieza', 'aseo', 'higiene', 'baño', 'bano', 'aseado',
                     'sucio', 'basura', 'mancha', 'olor', 'desinfectado', 'utensilios',
                     'vajilla', 'mesa', 'piso', 'orden', 'cocina', 'higienico', 'sanitario'],
    },
}


def landing(request):
    from apps.billing.models import Plan
    planes = Plan.objects.filter(activo=True).order_by('orden', 'precio_clp')[:3]
    return render(request, 'landing.html', {'planes': planes})



def _parse_date(s):
    if not s:
        return None
    for fmt in ('%Y-%m-%d', '%d/%m/%Y', '%d-%m-%Y'):
        try:
            return datetime.strptime(s, fmt).date()
        except (ValueError, TypeError):
            continue
    return None


MESES_CORTOS_ES = ['Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic']


def _analizar_tematicas(respuestas_iterable, rubro=None):
    """
    Retorna únicamente los motivos/categorías realmente seleccionados en las respuestas QR (count > 0).
    No muestra categorías con 0 respuestas ni inventa categorías por suposición.
    """
    from apps.encuestas.services import consolidar_encuestas_qr

    consolidado = consolidar_encuestas_qr(respuestas_iterable)
    result = {}
    total = consolidado['total_con_motivo']
    for m in consolidado['motivos_evaluados']:
        result[m['key']] = {
            'menciones': m['count'],
            'nombre': m['label'],
            'icono': m['icon'],
            'color': m['color'],
            'pct': m['pct'],
        }
    return result, total


def _estrellas_html(n):
    n = max(0, min(5, int(n or 0)))
    return ('★' * n) + ('☆' * (5 - n))


def _percentile(sorted_vals, pct):
    """Calcula el percentil (0-100) mediante interpolación lineal sobre una lista ordenada."""
    if not sorted_vals:
        return 0.0
    n = len(sorted_vals)
    if n == 1:
        return round(float(sorted_vals[0]), 1)
    pos = (pct / 100.0) * (n - 1)
    lo = int(pos)
    hi = min(lo + 1, n - 1)
    frac = pos - lo
    val = float(sorted_vals[lo]) + frac * (float(sorted_vals[hi]) - float(sorted_vals[lo]))
    return round(val, 1)


def _filter_by_local_uuid_or_id(qs, local_val, field_name='local_id'):
    """Filtra de forma segura un queryset por UUID o ID de local."""
    if not local_val:
        return qs
    try:
        return qs.filter(**{field_name: str(local_val).strip()})
    except Exception:
        return qs


def _filtrar_respuestas_qr(
    negocio,
    *,
    filtro_local_id=None,
    desde_temp=None,
    filtro_fecha_desde=None,
    filtro_fecha_hasta=None,
    filtro_fecha_exacta=None,
    filtro_nps_cat='TODOS',
):
    """
    Aplica exactamente los mismos filtros de local, fechas, temporalidad y categoría NPS
    para que todos los gráficos, listados y exportaciones Excel usen la misma base de datos.
    """
    from django.utils import timezone
    from apps.encuestas.models import RespuestaEncuesta

    base_qs = RespuestaEncuesta.objects.filter(
        local__negocio=negocio,
    ).select_related('local', 'local__comuna', 'plantilla')

    if filtro_local_id and str(filtro_local_id).lower() not in ('all', 'todos', ''):
        base_qs = _filter_by_local_uuid_or_id(base_qs, filtro_local_id, 'local_id')

    tz = timezone.get_current_timezone()
    if filtro_fecha_desde:
        dt_desde = datetime.combine(filtro_fecha_desde, datetime.min.time(), tzinfo=tz)
        base_qs = base_qs.filter(fecha_respuesta__gte=dt_desde)
    if filtro_fecha_hasta:
        dt_hasta = datetime.combine(filtro_fecha_hasta, datetime.max.time(), tzinfo=tz)
        base_qs = base_qs.filter(fecha_respuesta__lte=dt_hasta)
    if filtro_fecha_exacta:
        dt_exacta = datetime.combine(filtro_fecha_exacta, datetime.min.time(), tzinfo=tz)
        dt_exacta_fin = datetime.combine(filtro_fecha_exacta, datetime.max.time(), tzinfo=tz)
        base_qs = base_qs.filter(fecha_respuesta__range=(dt_exacta, dt_exacta_fin))

    if not (filtro_fecha_desde or filtro_fecha_hasta or filtro_fecha_exacta) and desde_temp is not None:
        rango_qs = base_qs.filter(fecha_respuesta__gte=desde_temp)
    else:
        rango_qs = base_qs

    if filtro_nps_cat == 'PROMOTOR':
        rango_qs = rango_qs.filter(nps_puntaje__gte=9)
    elif filtro_nps_cat == 'PASIVO':
        rango_qs = rango_qs.filter(nps_puntaje__in=[7, 8])
    elif filtro_nps_cat == 'DETRACTOR':
        rango_qs = rango_qs.filter(nps_puntaje__lte=6)

    return base_qs, rango_qs


def _serie_mensual_qr_real(respuestas_list):
    """
    Agrupa respuestas QR reales por mes cronológico (solo meses con evaluaciones reales).
    No genera meses vacíos ni rectas simuladas.
    """
    from collections import defaultdict
    from django.utils import timezone
    from apps.encuestas.services import consolidar_encuestas_qr

    grupos = defaultdict(list)
    for r in respuestas_list:
        dt = getattr(r, 'fecha_respuesta', None)
        if dt is None:
            continue
        dt_loc = timezone.localtime(dt)
        grupos[(dt_loc.year, dt_loc.month)].append(r)

    labels = []
    csat_series = []
    nps_series = []
    totales_series = []
    for (year, month) in sorted(grupos.keys()):
        st = consolidar_encuestas_qr(grupos[(year, month)])
        labels.append(f"{MESES_CORTOS_ES[month - 1]} {year}")
        csat_series.append(st['csat_pct'] if st['csat_pct'] is not None else 0.0)
        nps_series.append(st['nps_score'] if st['nps_score'] is not None else 0)
        totales_series.append(st['total'])

    return {
        'tiene_datos': len(labels) > 0,
        'labels': labels,
        'csat_pct': csat_series,
        'nps_score': nps_series,
        'totales': totales_series,
    }


def _calcular_stats_nps_csat(qs):
    """
    Calcula métricas exactas y fidedignas de NPS, CSAT (0-10 y emociones) y motivos
    usando la función canónica unificada sobre RespuestaEncuesta.
    """
    from apps.encuestas.services import consolidar_encuestas_qr

    st = consolidar_encuestas_qr(qs)
    return {
        **st,
        'promedio_nps': st['promedio_nps'] if st['promedio_nps'] is not None else 0.0,
        'nps_score': st['nps_score'] if st['nps_score'] is not None else 0,
        'csat_pct': st['csat_pct'] if st['csat_pct'] is not None else 0.0,
        'csat_pct_int': st['csat_pct_int'] if st['csat_pct_int'] is not None else 0,
        'promedio_csat_10': st['promedio_csat_10'] if st['promedio_csat_10'] is not None else 0.0,
        'csat_escala_5': st['csat_escala_5'] if st['csat_escala_5'] is not None else 0.0,
    }


def _analizar_areas_csat_encuestas(qs, rubro=None):
    """
    Extrae desde las encuestas QR únicamente los motivos realmente seleccionados por los clientes (count > 0).
    Si no hay evaluaciones, retorna tiene_datos=False y mejor_area/peor_area=None ('Sin evaluaciones').
    """
    from apps.encuestas.services import consolidar_encuestas_qr

    consolidado = consolidar_encuestas_qr(qs)
    areas_list = list(consolidado['motivos_evaluados'])

    max_sat = max([a['satisfactorio'] for a in areas_list] + [1])
    max_pas = max([a['pasivos'] for a in areas_list] + [1])
    max_ins = max([a['insatisfechos'] for a in areas_list] + [1])
    for a in areas_list:
        a['bar_satisfactorio'] = round(100 * a['satisfactorio'] / max_sat) if a['satisfactorio'] > 0 else 0
        a['bar_pasivos'] = round(100 * a['pasivos'] / max_pas) if a['pasivos'] > 0 else 0
        a['bar_insatisfechos'] = round(100 * a['insatisfechos'] / max_ins) if a['insatisfechos'] > 0 else 0

    if len(areas_list) >= 1:
        mejor_area = max(areas_list, key=lambda x: (x['pct_satisfactorio'], x['satisfactorio'], -x['insatisfechos']))
    else:
        mejor_area = None

    if len(areas_list) >= 2:
        restantes = [a for a in areas_list if a['key'] != mejor_area['key']]
        peor_area = min(restantes, key=lambda x: (x['pct_satisfactorio'], -x['insatisfechos'], -x['total']))
    else:
        peor_area = None

    ranking_por_csat = sorted(areas_list, key=lambda x: (x['pct_satisfactorio'], x['satisfactorio']), reverse=True)
    return {
        'tiene_datos': len(areas_list) > 0,
        'areas_list': areas_list,
        'ranking_por_csat': ranking_por_csat,
        'mejor_area': mejor_area,
        'peor_area': peor_area,
        'total_evaluaciones_area': sum(a['total'] for a in areas_list),
        'total_satisfactorio': sum(a['satisfactorio'] for a in areas_list),
        'total_pasivos': sum(a['pasivos'] for a in areas_list),
        'total_insatisfechos': sum(a['insatisfechos'] for a in areas_list),
        'labels_json': [a['nombre'] for a in areas_list],
        'data_satisfactorio_json': [a['satisfactorio'] for a in areas_list],
        'data_pasivos_json': [a['pasivos'] for a in areas_list],
        'data_insatisfechos_json': [a['insatisfechos'] for a in areas_list],
        'pct_satisfactorio_json': [a['pct_satisfactorio'] for a in areas_list],
        'pct_pasivos_json': [a['pct_pasivos'] for a in areas_list],
        'pct_insatisfechos_json': [a['pct_insatisfechos'] for a in areas_list],
    }


@login_required(login_url='/accounts/login/')
def dashboard(request):
    # ================= ROLES SEGMENTACIÓN =================
    is_admin = request.user.is_superuser or getattr(request.user, 'rol', None) == 'ADMIN_SOPORTE'
    admin_preview = request.GET.get('admin_preview') == '1' or request.session.get('admin_preview_modo')
    if is_admin and not admin_preview:
        return redirect('/admin-panel/')

    # ================= ONBOARDING OBLIGATORIO (SIN OMITIR) =================
    request.session.pop('onboarding_omitido', None)
    onboarding_pendiente_flag = onboarding_pendiente(request.user, session=request.session)
    if onboarding_pendiente_flag and not is_admin:
        paso, _ = onboarding_siguiente_paso(request.user, session=request.session)
        return redirect(f'/accounts/onboarding/?paso={paso}')

    onboarding_incompleto = None



    # ========= TABS / PESTAÑAS =========
    tabs = [
        {'key': 'resumen',  'label': '📊 Resumen KPI',          'icon': 'fa-chart-column'},
        {'key': 'benchmark','label': '🏆 Benchmark ClientBeat', 'icon': 'fa-trophy'},
        {'key': 'csat_nps', 'label': '😊 CSAT y NPS',           'icon': 'fa-face-smile'},
        {'key': 'google',   'label': '⭐ Reseñas Google',       'icon': 'fa-star'},
        {'key': 'analisis', 'label': '🧠 Análisis Comparativo', 'icon': 'fa-brain'},
        {'key': 'encuestas','label': '📱 Mi QR',               'icon': 'fa-qrcode'},
    ]
    tab_actual = request.GET.get('tab', 'resumen')
    if tab_actual not in [t['key'] for t in tabs]:
        tab_actual = 'resumen'

    # ========= FILTROS GLOBALES =========
    temp_key = request.GET.get('temporalidad', 'MENSUAL')
    temp_map = {c[0]: c for c in TEMPORALIDAD_CHOICES}
    temp_selected = temp_map.get(temp_key, TEMPORALIDAD_CHOICES[1])
    temp_days = temp_selected[2]
    temp_label = temp_selected[1]

    ubi_key = request.GET.get('ubicacion', 'COMUNAL')
    ubi_map = {c[0]: c for c in UBICACION_CHOICES}
    ubi_selected = ubi_map.get(ubi_key, UBICACION_CHOICES[3])
    ubi_km = ubi_selected[2]
    ubi_label = ubi_selected[1]

    filtro_local_id = request.GET.get('local')
    filtro_nps_cat = request.GET.get('nps_cat', 'TODOS')
    filtro_fecha_desde = _parse_date(request.GET.get('fecha_desde'))
    filtro_fecha_hasta = _parse_date(request.GET.get('fecha_hasta'))
    filtro_fecha_exacta = _parse_date(request.GET.get('fecha_exacta'))

    ctx = {
        'is_admin_preview': admin_preview,
        'welcome': request.GET.get('welcome') == '1',
        'negocio': getattr(request, 'negocio', None),
        'negocios_qs': getattr(request, 'negocios_qs', None),
        'rol_actual': getattr(request, 'rol_actual_negocio', None),
        'temporalidad_actual': temp_key,
        'temporalidad_label': temp_label,
        'temporalidad_dias': temp_days,
        'temporalidad_choices': TEMPORALIDAD_CHOICES,
        'ubicacion_actual': ubi_key,
        'ubicacion_label': ubi_label,
        'ubicacion_km': ubi_km,
        'ubicacion_choices': UBICACION_CHOICES,
        'tabs': tabs,
        'tab_actual': tab_actual,
        'filtro_nps_cat': filtro_nps_cat,
        'nps_cat_choices': NPS_CAT_CHOICES,
        'filtro_local_id': filtro_local_id,
        'filtro_fecha_desde': request.GET.get('fecha_desde', '') if filtro_fecha_desde is None else filtro_fecha_desde.strftime('%Y-%m-%d'),
        'filtro_fecha_hasta': request.GET.get('fecha_hasta', '') if filtro_fecha_hasta is None else filtro_fecha_hasta.strftime('%Y-%m-%d'),
        'filtro_fecha_exacta': request.GET.get('fecha_exacta', '') if filtro_fecha_exacta is None else filtro_fecha_exacta.strftime('%Y-%m-%d'),
        'filtro_fecha_desde_obj': filtro_fecha_desde,
        'filtro_fecha_hasta_obj': filtro_fecha_hasta,
        'filtro_fecha_exacta_obj': filtro_fecha_exacta,
        # ================= OMITIR ONBOARDING: banner chico sin obligar =================
        'onboarding_incompleto': onboarding_incompleto,
    }
    negocio = ctx['negocio']
    if negocio is not None:
        from apps.billing.models import Suscripcion, EstadoSuscripcionChoices
        suscripcion_ultima = (
            Suscripcion.objects
            .filter(negocio=negocio)
            .select_related('plan')
            .order_by('-fecha_inicio')
            .first()
        )
        suscripcion_activa = (
            suscripcion_ultima
            if suscripcion_ultima and suscripcion_ultima.estado == EstadoSuscripcionChoices.ACTIVA
            else None
        )
        ctx['suscripcion_ultima'] = suscripcion_ultima
        ctx['suscripcion_activa'] = suscripcion_activa
        ctx['plan_activo'] = suscripcion_activa.plan if suscripcion_activa else (suscripcion_ultima.plan if suscripcion_ultima else None)

        if suscripcion_ultima:
            estado = suscripcion_ultima.estado
            fecha_vence = suscripcion_ultima.fecha_vencimiento.strftime('%d/%m/%Y') if suscripcion_ultima.fecha_vencimiento else '—'
            estado_map = {
                EstadoSuscripcionChoices.ACTIVA:      {'label': f'Activa · vence {fecha_vence}',           'color': 'emerald', 'icon': 'fa-circle-check'},
                EstadoSuscripcionChoices.PENDIENTE:   {'label': 'Pendiente de activación por Admin Soporte', 'color': 'amber',   'icon': 'fa-clock'},
                EstadoSuscripcionChoices.VENCIDA:     {'label': 'Vencida - renovación pendiente',            'color': 'rose',    'icon': 'fa-triangle-exclamation'},
                EstadoSuscripcionChoices.SUSPENDIDA:  {'label': 'Suspendida - contacta a soporte',           'color': 'orange',  'icon': 'fa-lock'},
                EstadoSuscripcionChoices.CANCELADA:   {'label': 'Cancelada',                                 'color': 'slate',   'icon': 'fa-circle-xmark'},
            }
            info = estado_map.get(estado, {'label': str(estado), 'color': 'slate', 'icon': 'fa-circle-info'})
            ctx['suscripcion_estado_label'] = info['label']
            ctx['suscripcion_estado_color'] = info['color']
            ctx['suscripcion_estado_icon']  = info['icon']

        ctx['locales_disponibles'] = list(
            negocio.locales.filter(estado='ACTIVO').values('id', 'nombre').order_by('nombre')
        )

        from django.db.models import Count, Avg
        from apps.encuestas.models import RespuestaEncuesta
        from apps.encuestas.services import consolidar_encuestas_qr
        from django.utils import timezone
        ahora = timezone.now()
        desde_temp = ahora - timezone.timedelta(days=temp_days)
        hace_30d = ahora - timezone.timedelta(days=30)
        hace_60d = ahora - timezone.timedelta(days=60)
        es_export_excel = (request.GET.get('export') == 'excel')

        # Base QS y Rango unificados con exactamente los mismos filtros para todas las vistas
        locales_negocio_qs, locales_rango = _filtrar_respuestas_qr(
            negocio,
            filtro_local_id=filtro_local_id,
            desde_temp=desde_temp,
            filtro_fecha_desde=filtro_fecha_desde,
            filtro_fecha_hasta=filtro_fecha_hasta,
            filtro_fecha_exacta=filtro_fecha_exacta,
            filtro_nps_cat=filtro_nps_cat,
        )

        # Contexto base limpio (sin valores mock ni números inventados)
        ctx.update({
            'qr_tiene_datos': False,
            'kpi_total_respuestas': 0,
            'kpi_respuestas_rango': 0,
            'kpi_respuestas_30d': 0,
            'val_mes_actual': 0,
            'val_mes_anterior': 0,
            'var_valoraciones_diff': 0,
            'var_valoraciones_pct': 0.0,
            'nps_mes_actual': None,
            'nps_mes_anterior': None,
            'var_nps_diff': 0,
            'var_nps_pct': 0.0,
            'kpi_nps_score': None,
            'kpi_nps_promedio': None,
            'kpi_promotores': 0,
            'kpi_pasivos': 0,
            'kpi_detractores': 0,
            'kpi_promotores_pct': 0.0,
            'kpi_pasivos_pct': 0.0,
            'kpi_detractores_pct': 0.0,
            'nps_badge': 'Sin evaluaciones',
            'nps_color': 'slate',
            'kpi_csat_felices_pct': None,
            'kpi_csat_felices_pct_exact': None,
            'kpi_csat_promedio_10': None,
            'kpi_csat_total': 0,
            'kpi_muy_feliz': 0,
            'kpi_feliz': 0,
            'kpi_neutral': 0,
            'kpi_insatisfecho': 0,
            'kpi_muy_insatisfecho': 0,
            'kpi_muy_feliz_pct': 0.0,
            'kpi_feliz_pct': 0.0,
            'kpi_neutral_pct': 0.0,
            'kpi_insatisfecho_pct': 0.0,
            'kpi_muy_insatisfecho_pct': 0.0,
            'google_tiene_datos': False,
            'google_conectado': False,
            'google_es_muestra_parcial': False,
            'google_api_error': None,
            'google_place_verificado': None,
            'google_total': 0,
            'google_total_oficial': None,
            'google_rango': 0,
            'google_rating_promedio': None,
            'google_estrellas': '',
            'google_rating_rows': [],
            'res_mes_actual': 0,
            'res_mes_anterior': 0,
            'var_resenas_diff': 0,
            'var_resenas_pct': 0.0,
            'ultimas_respuestas': [],
            'metricas_motivos': [],
            'locales_qr_data': [],
            'benchmark_rubro_nombre': (negocio.rubro.nombre if negocio and negocio.rubro else (negocio.rubro_google or 'General')) if negocio else 'General',
        })

        locales_negocio_total = 0
        consolidado_rango = None

        # ==========================================================
        # 1. CONSOLIDADO ÚNICO DE ENCUESTAS QR FILTRADAS
        # ==========================================================
        if tab_actual in ('resumen', 'encuestas', 'analisis') or es_export_excel:
            locales_negocio_total = locales_negocio_qs.count()
            consolidado_rango = consolidar_encuestas_qr(locales_rango.order_by('-fecha_respuesta'))

            ctx.update({
                'qr_tiene_datos': consolidado_rango['tiene_datos'],
                'stats_rango': consolidado_rango,
                'kpi_total_respuestas': locales_negocio_total,
                'kpi_respuestas_rango': consolidado_rango['total'],
                'kpi_nps_score': consolidado_rango['nps_score'],
                'kpi_nps_promedio': consolidado_rango['promedio_nps'],
                'kpi_promotores': consolidado_rango['promotores'],
                'kpi_pasivos': consolidado_rango['pasivos'],
                'kpi_detractores': consolidado_rango['detractores'],
                'kpi_promotores_pct': consolidado_rango['promotores_pct'],
                'kpi_pasivos_pct': consolidado_rango['pasivos_pct'],
                'kpi_detractores_pct': consolidado_rango['detractores_pct'],
                'nps_badge': consolidado_rango['nps_badge'],
                'nps_color': consolidado_rango['nps_color'],
                'kpi_csat_felices_pct': consolidado_rango['csat_pct_int'],
                'kpi_csat_felices_pct_exact': consolidado_rango['csat_pct'],
                'kpi_csat_promedio_10': consolidado_rango['promedio_csat_10'],
                'kpi_csat_total': consolidado_rango['csat_total'],
                'kpi_muy_feliz': consolidado_rango['muy_feliz'],
                'kpi_feliz': consolidado_rango['feliz'],
                'kpi_neutral': consolidado_rango['neutral'],
                'kpi_insatisfecho': consolidado_rango['insatisfecho'],
                'kpi_muy_insatisfecho': consolidado_rango['muy_insatisfecho'],
                'kpi_muy_feliz_pct': consolidado_rango['muy_feliz_pct'],
                'kpi_feliz_pct': consolidado_rango['feliz_pct'],
                'kpi_neutral_pct': consolidado_rango['neutral_pct'],
                'kpi_insatisfecho_pct': consolidado_rango['insatisfecho_pct'],
                'kpi_muy_insatisfecho_pct': consolidado_rango['muy_insatisfecho_pct'],
                # Misma fuente y clasificación exacta para tarjetas superiores y listados inferiores
                'ultimas_respuestas': consolidado_rango['respuestas_clasificadas'],
                'metricas_motivos': consolidado_rango['motivos_evaluados'],
            })

        # ==========================================================
        # 2. PESTAÑA RESUMEN (VARIACIONES RESPECTO AL MES ANTERIOR)
        # ==========================================================
        if tab_actual == 'resumen' or es_export_excel:
            qs_val_mes_actual = locales_negocio_qs.filter(fecha_respuesta__gte=hace_30d)
            qs_val_mes_anterior = locales_negocio_qs.filter(fecha_respuesta__gte=hace_60d, fecha_respuesta__lt=hace_30d)

            val_mes_actual = qs_val_mes_actual.count()
            val_mes_anterior = qs_val_mes_anterior.count()
            var_valoraciones_diff = val_mes_actual - val_mes_anterior
            var_valoraciones_pct = round(100.0 * var_valoraciones_diff / val_mes_anterior, 1) if val_mes_anterior > 0 else (100.0 if val_mes_actual > 0 else 0.0)

            stats_nps_mes_act = consolidar_encuestas_qr(qs_val_mes_actual)
            stats_nps_mes_ant = consolidar_encuestas_qr(qs_val_mes_anterior)
            nps_mes_actual = stats_nps_mes_act['nps_score']
            nps_mes_anterior = stats_nps_mes_ant['nps_score']
            if nps_mes_actual is not None and nps_mes_anterior is not None:
                var_nps_diff = nps_mes_actual - nps_mes_anterior
                var_nps_pct = round(100.0 * var_nps_diff / abs(nps_mes_anterior), 1) if nps_mes_anterior != 0 else float(var_nps_diff)
            else:
                var_nps_diff = 0
                var_nps_pct = 0.0

            ctx.update({
                'val_mes_actual': val_mes_actual,
                'val_mes_anterior': val_mes_anterior,
                'var_valoraciones_diff': var_valoraciones_diff,
                'var_valoraciones_pct': var_valoraciones_pct,
                'nps_mes_actual': nps_mes_actual,
                'nps_mes_anterior': nps_mes_anterior,
                'var_nps_diff': var_nps_diff,
                'var_nps_pct': var_nps_pct,
                'kpi_respuestas_30d': val_mes_actual,
            })

        # ==========================================================
        # 3. PESTAÑA ENCUESTAS (MI QR)
        # ==========================================================
        if tab_actual == 'encuestas':
            locales_primer_local = negocio.locales.order_by('fecha_creacion').first()
            if locales_primer_local:
                ctx['qr_primer_local'] = locales_primer_local
                ctx['qr_url'] = request.build_absolute_uri('/e/' + locales_primer_local.qr_token + '/')

            locales_qr_data = []
            for loc in negocio.locales.all().order_by('fecha_creacion'):
                locales_qr_data.append({
                    'id': str(loc.id),
                    'nombre': loc.nombre,
                    'direccion': loc.direccion or '',
                    'estado': loc.estado,
                    'qr_token': loc.qr_token,
                    'qr_url': request.build_absolute_uri(f'/e/{loc.qr_token}/'),
                    'qr_logo_url': loc.qr_logo.url if getattr(loc, 'qr_logo', None) else '',
                })
            ctx['locales_qr_data'] = locales_qr_data

        # ==========================================================
        # 4. PESTAÑA CSAT Y NPS (Filtros separados Izquierda y Derecha)
        # ==========================================================
        if tab_actual == 'csat_nps':
            csat_izq_local = request.GET.get('csat_izq_local', filtro_local_id or '')
            csat_izq_temp = request.GET.get('csat_izq_temp', temp_key or 'MENSUAL')
            izq_temp_tuple = temp_map.get(csat_izq_temp, TEMPORALIDAD_CHOICES[1])
            izq_temp_days = izq_temp_tuple[2]
            izq_temp_label = izq_temp_tuple[1]

            csat_der_local = request.GET.get('csat_der_local', filtro_local_id or '')
            csat_der_temp = request.GET.get('csat_der_temp', temp_key or 'MENSUAL')
            der_temp_tuple = temp_map.get(csat_der_temp, TEMPORALIDAD_CHOICES[1])
            der_temp_days = der_temp_tuple[2]
            der_temp_label = der_temp_tuple[1]

            _, qs_izq = _filtrar_respuestas_qr(
                negocio,
                filtro_local_id=csat_izq_local,
                desde_temp=ahora - timezone.timedelta(days=izq_temp_days),
                filtro_fecha_desde=filtro_fecha_desde,
                filtro_fecha_hasta=filtro_fecha_hasta,
                filtro_fecha_exacta=filtro_fecha_exacta,
                filtro_nps_cat=filtro_nps_cat,
            )
            _, qs_der = _filtrar_respuestas_qr(
                negocio,
                filtro_local_id=csat_der_local,
                desde_temp=ahora - timezone.timedelta(days=der_temp_days),
                filtro_fecha_desde=filtro_fecha_desde,
                filtro_fecha_hasta=filtro_fecha_hasta,
                filtro_fecha_exacta=filtro_fecha_exacta,
                filtro_nps_cat=filtro_nps_cat,
            )

            ctx['csat_izq_local'] = str(csat_izq_local or '')
            ctx['csat_izq_temp'] = csat_izq_temp
            ctx['csat_izq_temp_label'] = izq_temp_label
            ctx['csat_nps_izq'] = _calcular_stats_nps_csat(qs_izq)

            ctx['csat_der_local'] = str(csat_der_local or '')
            ctx['csat_der_temp'] = csat_der_temp
            ctx['csat_der_temp_label'] = der_temp_label
            ctx['csat_nps_der'] = _analizar_areas_csat_encuestas(qs_der)

        # ==========================================================
        #  ANÁLISIS LATENCIA + DISTRIBUCIÓN TEMPORAL + MOTIVOS QR REALES
        #  (Solo si tab es 'resumen' o exportación Excel)
        # ==========================================================
        if tab_actual == 'resumen' or es_export_excel:
            fechas = [
                r.fecha_respuesta
                for r in (consolidado_rango['respuestas_clasificadas'] if consolidado_rango else [])
                if r.fecha_respuesta is not None
            ]
            fechas.sort()
            if len(fechas) >= 2:
                deltas_horas = [
                    (fechas[i] - fechas[i - 1]).total_seconds() / 3600.0
                    for i in range(1, len(fechas))
                    if (fechas[i] - fechas[i - 1]).total_seconds() >= 0
                ]
                if deltas_horas:
                    prom_horas = sum(deltas_horas) / len(deltas_horas)
                    ctx['analisis_latencia'] = {
                        'n_intervalos': len(deltas_horas),
                        'promedio_horas': round(prom_horas, 1),
                        'promedio_minutos': round(prom_horas * 60, 0),
                        'respuestas_por_dia_prom': round(len(fechas) / max(1, temp_days), 2),
                        'primera': fechas[0],
                        'ultima': fechas[-1],
                    }
            if fechas:
                horas_count = [0] * 24
                dias_semana_count = [0] * 7
                dias_labels = ['Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom']
                for dt in fechas:
                    dt_loc = timezone.localtime(dt)
                    horas_count[dt_loc.hour] += 1
                    dias_semana_count[dt_loc.weekday()] += 1
                ctx['dist_horas'] = {
                    'labels': list(range(24)),
                    'data': horas_count,
                    'pico_hora': max(range(24), key=lambda i: horas_count[i]),
                }
                ctx['dist_dias'] = {
                    'labels': dias_labels,
                    'data': dias_semana_count,
                    'pico_dia': dias_labels[max(range(7), key=lambda i: dias_semana_count[i])],
                }

            tematicas, total_menciones = _analizar_tematicas(
                consolidado_rango['respuestas_clasificadas'] if consolidado_rango else []
            )
            ctx['tematicas_4d'] = tematicas
            ctx['tematicas_total_menciones'] = total_menciones
            ctx['comentarios_analizados'] = consolidado_rango['total'] if consolidado_rango else 0
            tematicas_list = sorted(tematicas.items(), key=lambda kv: kv[1]['menciones'], reverse=True)
            ctx['tematicas_ranking'] = tematicas_list

        # ==========================================================
        #  RESEÑAS GOOGLE MAPS (100% SEPARADAS DE QR · SIN SUPOSICIONES NI MOCKS)
        # ==========================================================
        if tab_actual in ('resumen', 'google', 'analisis') or es_export_excel:
            from apps.reputation.models import ResenaGoogle
            from apps.businesses.models import Local as _LocalG, SnapshotReputacion

            _loc_qs_g = _LocalG.objects.filter(negocio=negocio, estado='ACTIVO').order_by('fecha_creacion')
            if filtro_local_id:
                _loc_filtrados_g = list(_filter_by_local_uuid_or_id(_loc_qs_g, filtro_local_id, 'id'))
            else:
                _loc_filtrados_g = list(_loc_qs_g)
            _google_local_activo = _loc_filtrados_g[0] if _loc_filtrados_g else _loc_qs_g.first()

            # Leer último snapshot oficial de Google Places API por cada local filtrado
            snapshots_por_local = {}
            for snap in SnapshotReputacion.objects.filter(
                local__in=_loc_filtrados_g, competidor__isnull=True
            ).order_by('local_id', '-fecha_captura'):
                if snap.local_id not in snapshots_por_local:
                    snapshots_por_local[snap.local_id] = snap

            google_qs = ResenaGoogle.objects.filter(
                local__negocio=negocio
            ).select_related('local').order_by('-fecha_google')
            if filtro_local_id:
                google_qs = _filter_by_local_uuid_or_id(google_qs, filtro_local_id, 'local_id')

            tz_curr = timezone.get_current_timezone()
            if not (filtro_fecha_desde or filtro_fecha_hasta or filtro_fecha_exacta):
                google_rango = google_qs.filter(fecha_google__gte=desde_temp)
            else:
                google_rango = google_qs
            if filtro_fecha_desde:
                google_rango = google_rango.filter(
                    fecha_google__gte=datetime.combine(filtro_fecha_desde, datetime.min.time(), tzinfo=tz_curr)
                )
            if filtro_fecha_hasta:
                google_rango = google_rango.filter(
                    fecha_google__lte=datetime.combine(filtro_fecha_hasta, datetime.max.time(), tzinfo=tz_curr)
                )
            if filtro_fecha_exacta:
                google_rango = google_rango.filter(
                    fecha_google__range=(
                        datetime.combine(filtro_fecha_exacta, datetime.min.time(), tzinfo=tz_curr),
                        datetime.combine(filtro_fecha_exacta, datetime.max.time(), tzinfo=tz_curr),
                    )
                )

            res_mes_actual = google_qs.filter(fecha_google__gte=hace_30d).count()
            res_mes_anterior = google_qs.filter(fecha_google__gte=hace_60d, fecha_google__lt=hace_30d).count()
            var_resenas_diff = res_mes_actual - res_mes_anterior
            var_resenas_pct = (
                round(100.0 * var_resenas_diff / res_mes_anterior, 1)
                if res_mes_anterior > 0
                else (100.0 if res_mes_actual > 0 else 0.0)
            )

            google_importadas_total = google_qs.count()
            google_importadas_rango = google_rango.count()
            google_rango_list = list(google_rango)

            # Evaluar estado de conexión, errores reales de API y datos oficiales del Place ID
            snap_activo = snapshots_por_local.get(_google_local_activo.id) if _google_local_activo else None
            snap_datos = (snap_activo.datos or {}) if snap_activo and isinstance(snap_activo.datos, dict) else {}
            google_api_error = None
            if not getattr(settings, 'GOOGLE_PLACES_API_KEY', ''):
                google_api_error = 'La clave GOOGLE_PLACES_API_KEY no está configurada en el servidor.'
            elif getattr(settings, 'USE_MOCK_GOOGLE_PLACES', False):
                google_api_error = 'El modo simulación está activo (USE_MOCK_GOOGLE_PLACES=True). Desactívalo para consultar datos reales de Google Maps.'
            elif snap_datos.get('ok') is False and snap_datos.get('error'):
                google_api_error = snap_datos.get('error')

            google_conectado = any(bool(loc.google_place_id) for loc in _loc_filtrados_g)
            google_place_verificado = None
            if _google_local_activo and _google_local_activo.google_place_id:
                google_place_verificado = {
                    'local_nombre': _google_local_activo.nombre,
                    'place_id': _google_local_activo.google_place_id,
                    'google_maps_url': snap_datos.get('google_maps_url') or _google_local_activo.google_review_url,
                    'nombre_google': snap_datos.get('nombre_google'),
                    'direccion_google': snap_datos.get('direccion_google'),
                    'fecha_captura': snap_activo.fecha_captura if snap_activo else None,
                }

            # Calcular rating oficial de Google Maps (NUNCA derivado desde encuestas QR)
            snaps_ok = [
                s for s in snapshots_por_local.values()
                if s.calificacion is not None and (not isinstance(s.datos, dict) or s.datos.get('ok') is not False)
            ]
            if snaps_ok:
                pesos_tot = sum(max(1, int(s.opiniones or 1)) for s in snaps_ok)
                prom_pond = sum(float(s.calificacion) * max(1, int(s.opiniones or 1)) for s in snaps_ok) / pesos_tot
                google_rating_promedio = round(prom_pond, 1)
                opiniones_known = [int(s.opiniones) for s in snaps_ok if s.opiniones is not None]
                google_total_oficial = sum(opiniones_known) if opiniones_known else None
            elif google_importadas_total > 0:
                avg_db = google_qs.aggregate(avg=Avg('calificacion'))['avg']
                google_rating_promedio = round(float(avg_db), 1) if avg_db is not None else None
                google_total_oficial = None
            else:
                google_rating_promedio = None
                google_total_oficial = None

            google_tiene_datos = (google_rating_promedio is not None) or (google_importadas_total > 0)
            google_es_muestra_parcial = bool(
                (google_total_oficial is not None and google_importadas_total < google_total_oficial)
                or (google_total_oficial is None and google_importadas_total == 5)
            )
            google_mostrar_estadisticas_completas = bool(
                google_importadas_rango > 0 and not google_es_muestra_parcial
            )

            google_rating_rows = []
            if google_mostrar_estadisticas_completas:
                rating_counts = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
                for row in google_rango.values('calificacion').annotate(c=Count('id')):
                    if row['calificacion'] in rating_counts:
                        rating_counts[row['calificacion']] = row['c']
                denom_g = sum(rating_counts.values()) or 1
                for stars in (5, 4, 3, 2, 1):
                    c = rating_counts[stars]
                    google_rating_rows.append({
                        'stars': stars,
                        'estrellas': _estrellas_html(stars),
                        'count': c,
                        'estrellas_entregadas': c * stars,
                        'pct': round(100.0 * c / denom_g, 1),
                    })

            google_resenas_tarjetas = []
            for rg_item in google_rango_list:
                cal_val = max(1, min(5, int(rg_item.calificacion or 5)))
                google_resenas_tarjetas.append({
                    'calificacion': cal_val,
                    'estrellas': _estrellas_html(cal_val),
                    'origen': 'Google Maps',
                    'origen_icono': 'fa-brands fa-google',
                    'origen_badge_cls': 'bg-amber-100 text-amber-800 border-amber-200',
                    'local_nombre': rg_item.local.nombre if rg_item.local else negocio.nombre,
                    'autor': rg_item.autor_nombre or 'Usuario de Google Maps',
                    'fecha': rg_item.fecha_google,
                    'comentario': rg_item.comentario or '',
                })

            ctx.update({
                'google_tiene_datos': google_tiene_datos,
                'google_conectado': google_conectado,
                'google_local_activo': _google_local_activo,
                'google_places_live_mode': bool(getattr(settings, 'GOOGLE_PLACES_API_KEY', '')) and not getattr(settings, 'USE_MOCK_GOOGLE_PLACES', False),
                'google_api_error': google_api_error,
                'google_place_verificado': google_place_verificado,
                'google_total': google_total_oficial if google_total_oficial is not None else google_importadas_total,
                'google_total_oficial': google_total_oficial,
                'google_importadas_total': google_importadas_total,
                'google_rango': google_importadas_rango,
                'google_es_muestra_parcial': google_es_muestra_parcial,
                'google_mostrar_estadisticas_completas': google_mostrar_estadisticas_completas,
                'google_rating_promedio': google_rating_promedio,
                'google_estrellas': _estrellas_html(round(google_rating_promedio)) if google_rating_promedio is not None else '',
                'google_rating_rows': google_rating_rows,
                'google_resenas': google_rango_list,
                'google_resenas_tarjetas': google_resenas_tarjetas,
                'res_mes_actual': res_mes_actual,
                'res_mes_anterior': res_mes_anterior,
                'var_resenas_diff': var_resenas_diff,
                'var_resenas_pct': var_resenas_pct,
                '_snapshots_google_por_local': snapshots_por_local,
            })

            # Estadísticas temporales de Google SOLO cuando NO es muestra parcial (nunca mezclar fechas QR)
            if tab_actual == 'google' and google_mostrar_estadisticas_completas:
                google_fechas = sorted(
                    dt for dt in google_rango.values_list('fecha_google', flat=True) if dt is not None
                )
                g_prom_horas = None
                n_intervalos_medidos = 0
                if len(google_fechas) >= 2:
                    g_deltas = [
                        (google_fechas[i] - google_fechas[i - 1]).total_seconds() / 3600.0
                        for i in range(1, len(google_fechas))
                        if (google_fechas[i] - google_fechas[i - 1]).total_seconds() >= 0
                    ]
                    n_intervalos_medidos = len(g_deltas)
                    if g_deltas:
                        g_prom_horas = sum(g_deltas) / len(g_deltas)

                g_horas_count = [0] * 24
                g_dias_count = [0] * 7
                dias_labels = ['Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom']
                dias_labels_largos = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo']
                for dt in google_fechas:
                    dt_loc = timezone.localtime(dt)
                    g_horas_count[dt_loc.hour] += 1
                    g_dias_count[dt_loc.weekday()] += 1

                pico_h_idx = max(range(24), key=lambda i: g_horas_count[i]) if any(g_horas_count) else None
                pico_d_idx = max(range(7), key=lambda i: g_dias_count[i]) if any(g_dias_count) else None
                g_max_h = max(g_horas_count) if any(g_horas_count) else 1
                g_max_d = max(g_dias_count) if any(g_dias_count) else 1

                ctx['google_analisis_latencia'] = {
                    'promedio_minutos': round(g_prom_horas * 60, 0) if g_prom_horas is not None else None,
                    'n_intervalos': n_intervalos_medidos,
                    'respuestas_30d': res_mes_actual,
                    'respuestas_dia_30d': round(res_mes_actual / 30.0, 2),
                    'pico_hora_label': f'{pico_h_idx:02d}:00' if pico_h_idx is not None else None,
                    'pico_dia': dias_labels[pico_d_idx] if pico_d_idx is not None else None,
                    'pico_dia_largo': dias_labels_largos[pico_d_idx] if pico_d_idx is not None else None,
                }
                ctx['google_dist_horas'] = {
                    'rows': [
                        {'hora': h, 'label': f'{h:02d}:00', 'count': g_horas_count[h], 'pct': round(100 * g_horas_count[h] / g_max_h, 0)}
                        for h in range(24)
                    ]
                }
                ctx['google_dist_dias'] = {
                    'rows': [
                        {'label': dias_labels[i], 'label_largo': dias_labels_largos[i], 'count': g_dias_count[i], 'pct': round(100 * g_dias_count[i] / g_max_d, 0)}
                        for i in range(7)
                    ]
                }

        # ==========================================================
        #  ANÁLISIS COMPARATIVO (100% DATOS REALES FILTRADOS · CERO MOCKS · QR SEPARADO DE GOOGLE)
        # ==========================================================
        if tab_actual == 'analisis':
            from apps.reputation.models import ResenaGoogle
            from apps.businesses.models import Local as LocalModel

            locales_qs_an = negocio.locales.filter(estado='ACTIVO').order_by('fecha_creacion')
            if filtro_local_id:
                locales_qs_an = _filter_by_local_uuid_or_id(locales_qs_an, filtro_local_id, 'id')
            locales_activos = list(locales_qs_an)

            snapshots_map = ctx.get('_snapshots_google_por_local', {})
            analisis_locales_data = []
            for idx, loc_obj in enumerate(locales_activos):
                qs_loc = locales_rango.filter(local=loc_obj)
                st_loc = consolidar_encuestas_qr(qs_loc)

                snap_loc = snapshots_map.get(loc_obj.id)
                if snap_loc and snap_loc.calificacion is not None and (not isinstance(snap_loc.datos, dict) or snap_loc.datos.get('ok') is not False):
                    g_rat_loc = round(float(snap_loc.calificacion), 1)
                else:
                    rg_loc = ResenaGoogle.objects.filter(local=loc_obj)
                    if not (filtro_fecha_desde or filtro_fecha_hasta or filtro_fecha_exacta):
                        rg_loc = rg_loc.filter(fecha_google__gte=desde_temp)
                    avg_rg = rg_loc.aggregate(avg=Avg('calificacion'))['avg']
                    g_rat_loc = round(float(avg_rg), 1) if avg_rg is not None else None

                analisis_locales_data.append({
                    'num': idx + 1,
                    'id': str(loc_obj.id),
                    'nombre': loc_obj.nombre,
                    'tiene_qr': st_loc['tiene_datos'],
                    'promedio_csat_10': st_loc['promedio_csat_10'],
                    'csat_escala_5': st_loc['csat_escala_5'],
                    'csat_pct': st_loc['csat_pct'],
                    'csat_pct_int': st_loc['csat_pct_int'],
                    'nps_score': st_loc['nps_score'],
                    'promedio_nps': st_loc['promedio_nps'],
                    'google_rating': g_rat_loc,
                    'total_respuestas': st_loc['total'],
                })

            ctx['analisis_locales_cards'] = analisis_locales_data[:4]
            ctx['analisis_locales_all'] = analisis_locales_data

            locales_con_qr = [l for l in analisis_locales_data if l['tiene_qr']]
            ctx['chart_locales_qr_tiene_datos'] = len(locales_con_qr) > 0
            ctx['chart_locales_labels'] = [l['nombre'] for l in locales_con_qr]
            ctx['chart_locales_csat'] = [l['csat_pct'] for l in locales_con_qr]
            ctx['chart_locales_nps'] = [l['nps_score'] for l in locales_con_qr]

            locales_con_google = [l for l in analisis_locales_data if l['google_rating'] is not None]
            ctx['chart_locales_google_tiene_datos'] = len(locales_con_google) > 0
            ctx['chart_locales_google_labels'] = [l['nombre'] for l in locales_con_google]
            ctx['chart_locales_google'] = [l['google_rating'] for l in locales_con_google]

            rubro_obj = getattr(negocio, 'rubro', None)
            pares_rubro_stats = []
            if rubro_obj:
                for loc_peer in LocalModel.objects.filter(estado='ACTIVO', negocio__rubro=rubro_obj).select_related('negocio'):
                    _, peer_rango = _filtrar_respuestas_qr(
                        loc_peer.negocio,
                        filtro_local_id=loc_peer.id,
                        desde_temp=desde_temp,
                        filtro_fecha_desde=filtro_fecha_desde,
                        filtro_fecha_hasta=filtro_fecha_hasta,
                        filtro_fecha_exacta=filtro_fecha_exacta,
                        filtro_nps_cat=filtro_nps_cat,
                    )
                    st_peer = consolidar_encuestas_qr(peer_rango)
                    if st_peer['tiene_datos'] and st_peer['csat_pct'] is not None and st_peer['nps_score'] is not None:
                        pares_rubro_stats.append(st_peer)

            if (
                len(pares_rubro_stats) >= 2
                and consolidado_rango
                and consolidado_rango['tiene_datos']
                and consolidado_rango['csat_pct'] is not None
                and consolidado_rango['nps_score'] is not None
            ):
                rubro_csat_prom = round(sum(p['csat_pct'] for p in pares_rubro_stats) / len(pares_rubro_stats), 1)
                rubro_nps_prom = round(sum(p['nps_score'] for p in pares_rubro_stats) / len(pares_rubro_stats), 1)
                ctx['chart_vs_rubro_activo'] = True
                ctx['chart_vs_rubro_mi_local'] = [consolidado_rango['csat_pct'], consolidado_rango['nps_score']]
                ctx['chart_vs_rubro_promedio'] = [rubro_csat_prom, rubro_nps_prom]
            else:
                ctx['chart_vs_rubro_activo'] = False
                ctx['chart_vs_rubro_mi_local'] = []
                ctx['chart_vs_rubro_promedio'] = []

            respuestas_filtradas_list = consolidado_rango['respuestas_clasificadas'] if consolidado_rango else []
            hist_global = _serie_mensual_qr_real(respuestas_filtradas_list)
            ctx['hist_global_tiene_datos'] = hist_global['tiene_datos']
            ctx['nps_history_labels'] = hist_global['labels']
            ctx['csat_history_local'] = hist_global['csat_pct']
            ctx['nps_history_local'] = hist_global['nps_score']

            loc_seleccionado = None
            if filtro_local_id:
                for l in analisis_locales_data:
                    if str(l.get('id')) == str(filtro_local_id):
                        loc_seleccionado = l
                        break
            if not loc_seleccionado and analisis_locales_data:
                loc_seleccionado = analisis_locales_data[0]

            ctx['local_seleccionado_nombre'] = loc_seleccionado['nombre'] if loc_seleccionado else 'Sin local'
            respuestas_indiv_list = (
                [r for r in respuestas_filtradas_list if str(r.local_id) == str(loc_seleccionado['id'])]
                if loc_seleccionado else []
            )
            hist_indiv = _serie_mensual_qr_real(respuestas_indiv_list)
            ctx['hist_indiv_tiene_datos'] = hist_indiv['tiene_datos']
            ctx['hist_indiv_labels'] = hist_indiv['labels']
            ctx['csat_history_individual'] = hist_indiv['csat_pct']
            ctx['nps_history_individual'] = hist_indiv['nps_score']

            motivos_ev = consolidado_rango['motivos_evaluados'] if consolidado_rango else []
            motivos_pos = [m for m in motivos_ev if m['pos'] > 0]
            motivos_neg = [m for m in motivos_ev if m['neg'] > 0]

            ctx['chart_topicos_pos_tiene_datos'] = len(motivos_pos) > 0
            ctx['chart_topicos_pos_labels'] = [m['label'] for m in motivos_pos]
            ctx['chart_topicos_pos'] = [m['pos'] for m in motivos_pos]

            ctx['chart_topicos_neg_tiene_datos'] = len(motivos_neg) > 0
            ctx['chart_topicos_neg_labels'] = [m['label'] for m in motivos_neg]
            ctx['chart_topicos_neg'] = [m['neg'] for m in motivos_neg]

            ranking_pos_sorted = sorted(motivos_pos, key=lambda x: (x['pct_satisfactorio'], x['pos']), reverse=True)
            ctx['chart_ranking_pos_tiene_datos'] = len(ranking_pos_sorted) > 0
            ctx['chart_ranking_pos_labels'] = [m['label'] for m in ranking_pos_sorted]
            ctx['chart_ranking_pos_data'] = [m['pct_satisfactorio'] for m in ranking_pos_sorted]

            ranking_neg_sorted = sorted(motivos_neg, key=lambda x: (x['pct_insatisfechos'], x['neg']), reverse=True)
            ctx['chart_ranking_neg_tiene_datos'] = len(ranking_neg_sorted) > 0
            ctx['chart_ranking_neg_labels'] = [m['label'] for m in ranking_neg_sorted]
            ctx['chart_ranking_neg_data'] = [m['pct_insatisfechos'] for m in ranking_neg_sorted]

        # ==========================================================
        #  BENCHMARK CLIENTBEAT (SOLO PARES Y COMPETIDORES REALES · CERO MOCKS)
        # ==========================================================
        if tab_actual == 'benchmark' or es_export_excel:
            from apps.reputation.models import Benchmark
            from apps.businesses.models import Local as LocalModel, Competidor as CompetidorModel

            rubro_obj = getattr(negocio, 'rubro', None)
            rubro_nombre = (
                rubro_obj.nombre if rubro_obj else (negocio.rubro_google or 'Comercio y Servicios')
            )
            ctx['benchmark_rubro_nombre'] = rubro_nombre

            if rubro_obj:
                locales_rubro_qs = LocalModel.objects.filter(
                    estado='ACTIVO', negocio__rubro=rubro_obj
                ).select_related('negocio', 'comuna')
            else:
                locales_rubro_qs = LocalModel.objects.filter(
                    estado='ACTIVO'
                ).select_related('negocio', 'comuna')

            cant_locales_rubro = locales_rubro_qs.count()
            rubro_csat_map = {}
            for loc_r in locales_rubro_qs:
                _, r_qs = _filtrar_respuestas_qr(
                    loc_r.negocio,
                    filtro_local_id=loc_r.id,
                    desde_temp=desde_temp,
                    filtro_fecha_desde=filtro_fecha_desde,
                    filtro_fecha_hasta=filtro_fecha_hasta,
                    filtro_fecha_exacta=filtro_fecha_exacta,
                    filtro_nps_cat=filtro_nps_cat,
                )
                st_r = consolidar_encuestas_qr(r_qs)
                if st_r['csat_total'] > 0 and st_r['csat_pct'] is not None:
                    rubro_csat_map[str(loc_r.id)] = {
                        'local_id': str(loc_r.id),
                        'csat_pct': st_r['csat_pct'],
                        'csat_satisfechos': st_r['csat_satisfechos'],
                        'csat_total': st_r['csat_total'],
                        'nps_score': st_r['nps_score'],
                    }

            benchmark_clientbeat_activo = (cant_locales_rubro > 1) and (len(rubro_csat_map) > 1)
            ctx['benchmark_clientbeat_activo'] = benchmark_clientbeat_activo
            ctx['cant_locales_rubro'] = cant_locales_rubro
            ctx['cant_locales_rubro_evaluados'] = len(rubro_csat_map)

            benchmark_locales_data = []
            locales_negocio = list(negocio.locales.filter(estado='ACTIVO').select_related('comuna').order_by('fecha_creacion'))
            total_locales = len(locales_negocio)
            locales_con_benchmark = 0
            csat_promedio_acum = 0.0
            posicion_promedio_acum = 0
            diferencia_vs_rubro_acum = 0.0
            benchmark_local_activo_id = str(filtro_local_id).strip() if filtro_local_id else None

            all_benchmarks = Benchmark.objects.filter(local__in=locales_negocio).order_by('local_id', '-fecha_generacion')
            benchmarks_dict = {}
            for b in all_benchmarks:
                if b.local_id not in benchmarks_dict:
                    benchmarks_dict[b.local_id] = b

            all_rubro_scores = sorted(v['csat_pct'] for v in rubro_csat_map.values())
            for local_obj in locales_negocio:
                ult_b = benchmarks_dict.get(local_obj.id)
                loc_id_str = str(local_obj.id)
                loc_info = rubro_csat_map.get(loc_id_str)
                if not loc_info or not benchmark_clientbeat_activo:
                    continue

                csat_local = loc_info['csat_pct']
                csat_local_satisfechos = loc_info['csat_satisfechos']
                csat_local_total = loc_info['csat_total']

                total_evaluados_csat = len(all_rubro_scores)
                promedio_rubro_csat = round(sum(all_rubro_scores) / total_evaluados_csat, 1)

                ranking_sorted = sorted(all_rubro_scores, reverse=True)
                posicion_csat = next((idx_r for idx_r, sc in enumerate(ranking_sorted, start=1) if sc <= csat_local), total_evaluados_csat)

                csat_p25 = _percentile(all_rubro_scores, 25)
                csat_p50 = _percentile(all_rubro_scores, 50)
                csat_p75 = _percentile(all_rubro_scores, 75)

                diff_csat = round(csat_local - promedio_rubro_csat, 1)
                if diff_csat > 0:
                    delta_label = f"+{diff_csat:.1f}% vs rubro"
                    delta_color = 'emerald'
                elif diff_csat < 0:
                    delta_label = f"{diff_csat:.1f}% vs rubro"
                    delta_color = 'rose'
                else:
                    delta_label = "= al promedio rubro"
                    delta_color = 'amber'

                comp_rows = []
                seen_names = set()
                db_competidores = list(
                    CompetidorModel.objects.filter(local=local_obj, estado='ACTIVO')
                    .order_by('-calificacion_global', '-numero_opiniones')[:10]
                )
                for c_obj in db_competidores:
                    c_name = (c_obj.nombre or '').strip()
                    if not c_name or c_name.lower() in seen_names or c_obj.calificacion_global is None:
                        continue
                    seen_names.add(c_name.lower())
                    comp_rows.append({
                        'nombre': c_name,
                        'puntuacion': round(float(c_obj.calificacion_global), 1),
                        'opiniones': int(c_obj.numero_opiniones or 0),
                        'direccion': c_obj.direccion or '—',
                        'rubro': c_obj.rubro or rubro_nombre,
                    })

                if ult_b and len(comp_rows) < 10:
                    datos_b = ult_b.datos or {}
                    for c_raw in (datos_b.get('competidores') or []):
                        if len(comp_rows) >= 10:
                            break
                        c_name = (c_raw.get('nombre') or c_raw.get('place_nombre') or '').strip()
                        raw_rat = c_raw.get('puntuacion') if c_raw.get('puntuacion') is not None else c_raw.get('rating')
                        if not c_name or c_name.lower() in seen_names or raw_rat is None:
                            continue
                        seen_names.add(c_name.lower())
                        comp_rows.append({
                            'nombre': c_name,
                            'puntuacion': round(float(raw_rat), 1),
                            'opiniones': int(c_raw.get('opiniones') or c_raw.get('numero_opiniones') or 0),
                            'direccion': c_raw.get('direccion') or c_raw.get('place_direccion') or '—',
                            'rubro': c_raw.get('rubro') or rubro_nombre,
                        })

                comp_rows.sort(key=lambda x: (x['puntuacion'], x['opiniones']), reverse=True)
                comp_rows = comp_rows[:10]
                for idx_c, c_item in enumerate(comp_rows, start=1):
                    c_item['pos'] = idx_c
                    c_item['pct_bar'] = int(max(0, min(100, (c_item['puntuacion'] / 5.0) * 100)))
                    c_item['estrellas'] = _estrellas_html(round(c_item['puntuacion']))

                locales_con_benchmark += 1
                csat_promedio_acum += csat_local
                posicion_promedio_acum += posicion_csat
                diferencia_vs_rubro_acum += diff_csat

                entry = {
                    'local_id': loc_id_str,
                    'local_nombre': local_obj.nombre,
                    'rubro_nombre': rubro_nombre,
                    'tiene_benchmark': True,
                    'benchmark': ult_b,
                    'fecha_generacion': ult_b.fecha_generacion if ult_b else ahora,
                    'posicion_local': posicion_csat,
                    'total_evaluados': total_evaluados_csat,
                    'promedio_rubro': promedio_rubro_csat,
                    'rating_local': csat_local,
                    'csat_local': csat_local,
                    'csat_local_total': csat_local_total,
                    'csat_local_satisfechos': csat_local_satisfechos,
                    'promedio_rubro_csat': promedio_rubro_csat,
                    'posicion_csat': posicion_csat,
                    'total_evaluados_csat': total_evaluados_csat,
                    'top25_promedio': csat_p75,
                    'bottom25_promedio': csat_p25,
                    'csat_p25': csat_p25,
                    'csat_p50': csat_p50,
                    'csat_p75': csat_p75,
                    'percentiles': {'p25': csat_p25, 'p50': csat_p50, 'p75': csat_p75},
                    'competidores_rows': comp_rows,
                    'diferencia_vs_rubro': diff_csat,
                    'delta_label': delta_label,
                    'delta_color': delta_color,
                }
                if benchmark_local_activo_id is None:
                    benchmark_local_activo_id = loc_id_str
                benchmark_locales_data.append(entry)

            ctx['benchmark_locales'] = benchmark_locales_data
            ctx['benchmark_total_locales'] = total_locales
            ctx['benchmark_locales_con_benchmark'] = locales_con_benchmark

            if locales_con_benchmark > 0:
                ctx['benchmark_rating_promedio'] = round(csat_promedio_acum / locales_con_benchmark, 1)
                ctx['benchmark_posicion_promedio'] = round(posicion_promedio_acum / locales_con_benchmark, 1)
                ctx['benchmark_diferencia_vs_rubro_promedio'] = round(diferencia_vs_rubro_acum / locales_con_benchmark, 1)
            else:
                ctx['benchmark_rating_promedio'] = None
                ctx['benchmark_posicion_promedio'] = None
                ctx['benchmark_diferencia_vs_rubro_promedio'] = None

            ctx['benchmark_local_activo_id'] = benchmark_local_activo_id
            activo_entry = next((e for e in benchmark_locales_data if str(e['local_id']) == str(benchmark_local_activo_id)), None)
            if activo_entry is None and benchmark_locales_data:
                activo_entry = benchmark_locales_data[0]
            ctx['benchmark_activo'] = activo_entry


        # ==========================================================
        #  EXPORT EXCEL
        # ==========================================================
        puede_exportar = request.user.is_superuser or (
            ctx.get('plan_activo') and getattr(ctx['plan_activo'], 'tiene_export_excel', False)
        )
        ctx['puede_exportar_excel'] = puede_exportar

        if request.GET.get('export') == 'excel' and puede_exportar:
            from io import BytesIO
            from openpyxl import Workbook
            from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
            from openpyxl.utils import get_column_letter
            from django.http import HttpResponse

            hoy = timezone.localdate()
            filename = f"ClientBeat-KPIs-{negocio.slug}-{hoy:%Y%m%d}.xlsx"

            wb = Workbook()
            delgada = Side(style='thin', color='D1D5DB')
            borde_completo = Border(left=delgada, right=delgada, top=delgada, bottom=delgada)
            fuente_header = Font(bold=True, color='FFFFFF', size=11)
            fill_header = PatternFill(start_color='4F46E5', end_color='4F46E5', fill_type='solid')
            fill_subhead = PatternFill(start_color='EEF2FF', end_color='EEF2FF', fill_type='solid')
            centro = Alignment(horizontal='center', vertical='center', wrap_text=True)

            ws_kpi = wb.active
            ws_kpi.title = "Resumen KPI"
            ws_kpi['A1'] = f"ClientBeat - Reporte KPI {negocio.nombre}"
            ws_kpi['A1'].font = Font(bold=True, size=16, color='4F46E5')
            ws_kpi.merge_cells('A1:F1')
            ws_kpi['A2'] = f"Periodo: {temp_label} · Ubicación: {ubi_label} · Generado: {hoy:%d-%m-%Y}"
            ws_kpi['A2'].font = Font(size=11, italic=True, color='6B7280')
            ws_kpi.merge_cells('A2:F2')

            headers1 = ['Indicador', 'Valor', 'Detalle', 'Fórmula / Contexto', '', '']
            for col_idx, h in enumerate(headers1, start=1):
                celda = ws_kpi.cell(row=4, column=col_idx, value=h)
                celda.font = fuente_header
                celda.fill = fill_header
                celda.alignment = centro
                celda.border = borde_completo

            kpi_rows = [
                ("TOTAL RESPUESTAS (histórico)", locales_negocio_total, "", "Todas las RespuestaEncuesta del negocio", "", ""),
                (f"RESPUESTAS ÚLTIMOS {temp_days} DÍAS", ctx['kpi_respuestas_rango'], f"Rango filtrado {temp_label}", "", "", ""),
                ("", "", "", "", "", ""),
                ("== NPS (Net Promoter Score) ==", "", "", "Escala 0-10 · Promotores 9-10 · Pasivos 7-8 · Detractores 0-6", "", ""),
                ("NPS SCORE (RANGO)", ctx['kpi_nps_score'] if ctx['kpi_nps_score'] is not None else "Sin evaluaciones", f"[{ctx['nps_badge']}]", "(%PROMOTORES - %DETRACTORES)", "", ""),
                ("NPS Promedio (0-10)", ctx['kpi_nps_promedio'] if ctx['kpi_nps_promedio'] is not None else "Sin evaluaciones", "", "Media aritmética nps_puntaje", "", ""),
                ("  · Promotores (P)", ctx['kpi_promotores'], "", "nps_puntaje 9 ó 10", "", ""),
                ("  · Pasivos (Pa)", ctx['kpi_pasivos'], "", "nps_puntaje 7 ó 8", "", ""),
                ("  · Detractores (D)", ctx['kpi_detractores'], "", "nps_puntaje 0 a 6", "", ""),
                ("", "", "", "", "", ""),
                ("== CSAT (Customer Satisfaction) ==", "", "", "Índice = Σ Felices / Total * 100", "", ""),
                ("CSAT Índice Felices (%)", ctx['kpi_csat_felices_pct_exact'] if ctx['kpi_csat_felices_pct_exact'] is not None else "Sin evaluaciones", "", "(Muy Feliz + Feliz) / CSAT Total * 100", "", ""),
                ("CSAT Promedio (0-10)", ctx['kpi_csat_promedio_10'] if ctx['kpi_csat_promedio_10'] is not None else "Sin evaluaciones", "", "Media aritmética csat_puntaje", "", ""),
                ("CSAT Total", ctx['kpi_csat_total'], "", "Respuestas con evaluación CSAT", "", ""),
                ("  · Muy Feliz", ctx['kpi_muy_feliz'], "", "EmocionCSATChoices.MUY_FELIZ", "", ""),
                ("  · Feliz", ctx['kpi_feliz'], "", "EmocionCSATChoices.FELIZ", "", ""),
                ("  · Neutral", ctx['kpi_neutral'], "", "EmocionCSATChoices.NEUTRAL", "", ""),
                ("  · Insatisfecho", ctx['kpi_insatisfecho'], "", "EmocionCSATChoices.INSATISFECHO", "", ""),
                ("  · Muy Insatisfecho", ctx['kpi_muy_insatisfecho'], "", "EmocionCSATChoices.MUY_INSATISFECHO", "", ""),
                ("", "", "", "", "", ""),
                ("== RESEÑAS GOOGLE MAPS (SEPARADAS DE QR) ==", "", "", "", "", ""),
                ("Total reseñas Google", ctx.get('google_total', 0) if ctx.get('google_tiene_datos') else "Sin evaluaciones", "", "Oficial Google Maps", "", ""),
                ("Rating Google Maps", ctx.get('google_rating_promedio') if ctx.get('google_rating_promedio') is not None else "Sin evaluaciones", "/ 5.0", "Calificación oficial Google Maps", "", ""),
                ("", "", "", "", "", ""),
                ("== PLAN ACTIVO ==", "", "", "", "", ""),
                ("Plan", str(ctx.get('plan_activo') or "Sin plan"), "", "Suscripcion del negocio", "", ""),
            ]
            for r_idx, fila in enumerate(kpi_rows, start=5):
                for c_idx, val in enumerate(fila, start=1):
                    cel = ws_kpi.cell(row=r_idx, column=c_idx, value=val)
                    cel.border = borde_completo
                    if isinstance(val, str) and val.startswith("=="):
                        cel.fill = fill_subhead
                        cel.font = Font(bold=True, color='4F46E5')
            anchos1 = [44, 14, 28, 50, 8, 8]
            for i, w in enumerate(anchos1, start=1):
                ws_kpi.column_dimensions[get_column_letter(i)].width = w

            ws_hist = wb.create_sheet(title="Histórico Respuestas")
            headers2 = [
                "#", "Fecha Respuesta", "Local", "RUT Cliente",
                "NPS 0-10", "Categoría NPS", "CSAT Emoción",
                "Edad", "Género", "¿Volverías?", "Comentario",
            ]
            for col_idx, h in enumerate(headers2, start=1):
                celda = ws_hist.cell(row=1, column=col_idx, value=h)
                celda.font = fuente_header
                celda.fill = fill_header
                celda.alignment = centro
                celda.border = borde_completo

            def nps_cat(p):
                if p is None: return ""
                if p >= 9: return "PROMOTOR"
                if p >= 7: return "PASIVO"
                return "DETRACTOR"

            for r_idx, resp in enumerate(locales_rango.order_by('fecha_respuesta'), start=2):
                fila = [
                    r_idx - 1,
                    timezone.localtime(resp.fecha_respuesta).strftime("%Y-%m-%d %H:%M") if resp.fecha_respuesta else "",
                    getattr(resp.local, 'nombre', '') if resp.local else "",
                    getattr(resp, 'cliente_rut', '') or "",
                    resp.nps_puntaje if resp.nps_puntaje is not None else "",
                    nps_cat(resp.nps_puntaje),
                    resp.get_csat_emocion_display() if resp.csat_emocion else "",
                    getattr(resp, 'get_rango_edad_display', lambda: '')() or "",
                    getattr(resp, 'get_genero_display', lambda: '')() or "",
                    getattr(resp, 'get_volveria_display', lambda: '')() or "",
                    (getattr(resp, 'comentario', None) or "")[:300],
                ]
                for c_idx, val in enumerate(fila, start=1):
                    celda = ws_hist.cell(row=r_idx, column=c_idx, value=val)
                    celda.border = borde_completo
                    celda.alignment = Alignment(vertical='center', wrap_text=True)
                    if c_idx == 6 and isinstance(val, str):
                        if val == "PROMOTOR": celda.font = Font(bold=True, color='059669')
                        elif val == "DETRACTOR": celda.font = Font(bold=True, color='DC2626')
                        elif val == "PASIVO": celda.font = Font(bold=True, color='D97706')
            anchos2 = [5, 19, 26, 14, 9, 12, 18, 14, 12, 14, 42]
            for i, w in enumerate(anchos2, start=1):
                ws_hist.column_dimensions[get_column_letter(i)].width = w
            ws_hist.freeze_panes = 'A2'

            ws_google = wb.create_sheet(title="Reseñas Google")
            headers_g = ["#", "Fecha Google", "Local", "Autor", "Calificación (★)", "Sentimiento", "Comentario"]
            for col_idx, h in enumerate(headers_g, start=1):
                celda = ws_google.cell(row=1, column=col_idx, value=h)
                celda.font = fuente_header
                celda.fill = fill_header
                celda.alignment = centro
                celda.border = borde_completo
            for r_idx, rg in enumerate(google_rango_list, start=2):
                fila_g = [
                    r_idx - 1,
                    timezone.localtime(rg.fecha_google).strftime("%Y-%m-%d") if rg.fecha_google else "",
                    getattr(rg.local, 'nombre', '') if rg.local else "",
                    rg.autor_nombre,
                    int(rg.calificacion or 0),
                    rg.get_sentimiento_display() if rg.sentimiento else "—",
                    (rg.comentario or "")[:500],
                ]
                for c_idx, val in enumerate(fila_g, start=1):
                    celda = ws_google.cell(row=r_idx, column=c_idx, value=val)
                    celda.border = borde_completo
                    celda.alignment = Alignment(vertical='center', wrap_text=True)
            anchos_g = [5, 14, 24, 22, 16, 14, 70]
            for i, w in enumerate(anchos_g, start=1):
                ws_google.column_dimensions[get_column_letter(i)].width = w
            ws_google.freeze_panes = 'A2'

            virtual_book = BytesIO()
            wb.save(virtual_book)
            virtual_book.seek(0)

            response = HttpResponse(
                virtual_book.read(),
                content_type=(
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                ),
            )
            response['Content-Disposition'] = f'attachment; filename="{filename}"'
            return response

    return render(request, 'dashboard_placeholder.html', ctx)


@login_required
def exportar_matriz_qr_excel(request):
    """Descarga de Matriz de Respuestas de Encuestas QR en formato Excel (.XLSX)."""
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
    from django.http import HttpResponse
    from django.utils import timezone
    from apps.encuestas.models import RespuestaEncuesta



    user = request.user

    negocios = user.negocios_permitidos_qs()
    negocio = negocios.first() if negocios.exists() else None
    if not negocio:
        messages.error(request, 'No tienes un negocio asociado para exportar.')
        return redirect('pages:dashboard')

    from apps.encuestas.services import clasificar_respuesta_qr

    local_id = request.GET.get('local')
    temp_key = request.GET.get('temporalidad', '')
    temp_map = {c[0]: c for c in TEMPORALIDAD_CHOICES}
    desde_temp = None
    if temp_key in temp_map:
        desde_temp = timezone.now() - timezone.timedelta(days=temp_map[temp_key][2])

    _, respuestas_qs = _filtrar_respuestas_qr(
        negocio,
        filtro_local_id=local_id,
        desde_temp=desde_temp,
        filtro_fecha_desde=_parse_date(request.GET.get('fecha_desde')),
        filtro_fecha_hasta=_parse_date(request.GET.get('fecha_hasta')),
        filtro_fecha_exacta=_parse_date(request.GET.get('fecha_exacta')),
        filtro_nps_cat=request.GET.get('nps_cat', 'TODOS'),
    )
    respuestas_qs = respuestas_qs.order_by('-fecha_respuesta')

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Matriz Respuestas QR"

    fill_header = PatternFill(start_color="0B3EA6", end_color="0B3EA6", fill_type="solid")
    font_header = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    font_title = Font(name="Calibri", size=15, bold=True, color="0B3EA6")
    font_subtitle = Font(name="Calibri", size=10, italic=True, color="64748B")
    borde_thin = Border(
        left=Side(style='thin', color='E2E8F0'),
        right=Side(style='thin', color='E2E8F0'),
        top=Side(style='thin', color='E2E8F0'),
        bottom=Side(style='thin', color='E2E8F0'),
    )

    ws.merge_cells("A1:L1")
    ws["A1"] = f"ClientBeat · Matriz de Respuestas QR — {negocio.nombre}"
    ws["A1"].font = font_title

    ws.merge_cells("A2:L2")
    ws["A2"] = f"Generado el {timezone.now().strftime('%d/%m/%Y %H:%M')} | Total respuestas filtradas: {respuestas_qs.count()}"
    ws["A2"].font = font_subtitle

    headers = [
        "Fecha / Hora",
        "Sucursal / Local",
        "Comuna",
        "NPS (0-10)",
        "Clasificación NPS",
        "CSAT (0-10)",
        "Emoción CSAT",
        "Motivo Seleccionado",
        "Comentario Cliente",
        "Preguntas Adicionales",
        "Tipo Respuesta",
        "Email Contacto",
    ]

    for col_idx, header in enumerate(headers, start=1):
        cell = ws.cell(row=4, column=col_idx, value=header)
        cell.font = font_header
        cell.fill = fill_header
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    row_idx = 5
    for r in respuestas_qs:
        info = clasificar_respuesta_qr(r)
        comuna_nom = r.local.comuna.nombre if (r.local and r.local.comuna) else (r.local.ciudad if r.local else "")
        csat_num = info['csat_puntaje_efectivo'] if info['csat_puntaje_efectivo'] is not None else ""
        nps_num = info['nps_puntaje'] if info['nps_puntaje'] is not None else ""
        clasif_nps = info['nps_categoria']
        emocion_csat = info['csat_emocion_label'] or ""
        motivo = info['motivo_label'] or "Sin motivo seleccionado"
        meta_r = r.metadata if isinstance(r.metadata, dict) else {}
        custom_dict = meta_r.get('respuestas_custom') if isinstance(meta_r.get('respuestas_custom'), dict) else {}
        custom_str = " | ".join(f"{qk}: {qv}" for qk, qv in custom_dict.items() if qv not in (None, ""))
        tipo_resp = "Anónimo" if info['es_cliente_anonimo'] else f"Identificado ({info['nombre_cliente']})"
        email = r.email_opcional if not info['es_cliente_anonimo'] else ""

        datos_fila = [
            timezone.localtime(r.fecha_respuesta).strftime('%d/%m/%Y %H:%M') if r.fecha_respuesta else "",
            r.local.nombre if r.local else "Principal",
            comuna_nom,
            nps_num,
            clasif_nps,
            csat_num,
            emocion_csat,
            motivo,
            r.comentario or "",
            custom_str,
            tipo_resp,
            email or "",
        ]

        for col_idx, valor in enumerate(datos_fila, start=1):
            c = ws.cell(row=row_idx, column=col_idx, value=valor)
            c.border = borde_thin
            c.alignment = Alignment(vertical="center")
            if col_idx in (1, 4, 6, 11):
                c.alignment = Alignment(horizontal="center", vertical="center")
        row_idx += 1

    for col in ws.columns:
        max_len = max(len(str(cell.value or '')) for cell in col)
        col_letter = get_column_letter(col[0].column)
        ws.column_dimensions[col_letter].width = max(max_len + 3, 12)

    response = HttpResponse(
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    nombre_limpio = "".join(c for c in negocio.nombre if c.isalnum() or c in (' ', '_', '-')).strip()[:20]
    filename = f"Matriz_Respuestas_QR_{nombre_limpio}_{timezone.now().strftime('%Y%m%d_%H%M')}.xlsx"
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    wb.save(response)
    return response


@login_required
def descargar_qr_png(request, local_id):
    """
    Genera y descarga el código QR en formato PNG HD directamente desde el servidor
    (usando qrcode + Pillow) con Content-Disposition: attachment.
    Garantiza descarga 100% funcional en producción independiente del navegador o CDN.
    """
    import io
    import re
    import qrcode
    from django.http import HttpResponse, Http404
    from django.shortcuts import get_object_or_404
    from apps.businesses.models import Local

    local = get_object_or_404(Local.objects.select_related('negocio'), id=local_id)
    user = request.user
    es_admin = bool(user.is_superuser or getattr(user, 'is_admin_soporte', False))
    if not es_admin:
        permitidos = user.negocios_permitidos_qs().values_list('id', flat=True)
        if local.negocio_id not in permitidos:
            raise Http404("Local no encontrado.")

    from core.url_utils import build_site_url
    qr_url = build_site_url(f'/e/{local.qr_token}/', request=request)

    color_raw = (request.GET.get('color') or '#0B3EA6').strip()
    fill_color = color_raw if re.match(r'^#[0-9A-Fa-f]{6}$', color_raw) else '#0B3EA6'

    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_H,
        box_size=14,
        border=3,
    )
    qr.add_data(qr_url)
    qr.make(fit=True)
    img = qr.make_image(fill_color=fill_color, back_color='white').convert('RGBA')

    buf = io.BytesIO()
    img.save(buf, format='PNG')
    buf.seek(0)

    nombre_limpio = re.sub(r'[^a-zA-Z0-9_-]+', '_', local.nombre or 'Local').strip('_')[:30] or 'Local'
    response = HttpResponse(buf.getvalue(), content_type='image/png')
    response['Content-Disposition'] = f'attachment; filename="ClientBeat-QR-{nombre_limpio}.png"'
    response['Cache-Control'] = 'no-store'
    return response


@login_required
def conectar_google_maps(request):
    """
    Recibe el enlace de Google Maps de un local (POST), resuelve su Place ID vía
    GoogleMapsUrlResolver + Google Places API (New v1) y sincroniza las últimas reseñas.
    """
    from django.contrib import messages
    from django.shortcuts import get_object_or_404
    from apps.businesses.models import Local
    from apps.reputation.services import GooglePlacesSyncService

    if request.method != 'POST':
        return redirect('/dashboard/?tab=google')

    local_id = (request.POST.get('local_id') or '').strip()
    google_maps_url = (request.POST.get('google_maps_url') or '').strip()

    user = request.user
    es_admin = bool(user.is_superuser or getattr(user, 'is_admin_soporte', False))
    if not local_id:
        messages.error(request, 'Debes seleccionar un local antes de conectar Google Maps.')
        return redirect('/dashboard/?tab=google')

    local = get_object_or_404(Local.objects.select_related('negocio', 'comuna'), id=local_id)
    if not es_admin:
        permitidos = user.negocios_permitidos_qs().values_list('id', flat=True)
        if local.negocio_id not in permitidos:
            messages.error(request, 'No tienes permisos para configurar este local.')
            return redirect('/dashboard/?tab=google')

    # Rate limit suave para proteger cuota de Google Places API (1 sync cada 60s por local en modo live)
    rl_key = f'google_sync_rl:{local.id}'
    if not getattr(settings, 'USE_MOCK_GOOGLE_PLACES', True) and cache.get(rl_key):
        messages.warning(request, 'Ya sincronizamos este local hace menos de 1 minuto. Espera un momento antes de volver a sincronizar.')
        return redirect(f'/dashboard/?tab=google&local={local.id}')

    service = GooglePlacesSyncService()
    res = service.sincronizar_desde_url(local, google_maps_url=google_maps_url or None)

    if res.rating_sync_ok:
        cache.set(rl_key, 1, timeout=60)
        lugar_txt = f'"{res.place_nombre_oficial}"' if res.place_nombre_oficial else f'"{local.nombre}"'
        dir_txt = f' ({res.place_direccion_oficial})' if res.place_direccion_oficial else ''
        muestra_txt = ''
        if res.total_opiniones_oficial is not None and res.resenas_entregadas_api < res.total_opiniones_oficial:
            muestra_txt = (
                f' Google Places API entregó una muestra de {res.resenas_entregadas_api} '
                f'de {res.total_opiniones_oficial} reseñas totales.'
            )
        messages.success(
            request,
            f'✅ Google Maps verificado: {lugar_txt}{dir_txt} · Place ID: {res.place_id_usado}. '
            f'Reseñas nuevas: {res.nuevas_resenas}, actualizadas: {res.actualizadas_resenas}.{muestra_txt}'
        )
    else:
        messages.error(request, f'Error al consultar Google Places API: {res.error}')

    return redirect(f'/dashboard/?tab=google&local={local.id}')


def legal(request, slug):
    alias_map = {
        'terms': 'terminos',
        'privacy': 'privacidad',
    }
    slug_norm = alias_map.get((slug or '').lower(), (slug or '').lower())
    data = _CONTENIDOS_LEGALES.get(slug_norm) or _CONTENIDOS_LEGALES['terminos']
    ctx = {
        'titulo': data['titulo'],
        'fecha_actualizacion': data['fecha'],
        'contenido': data['contenido'],
    }
    return render(request, 'legal.html', ctx)

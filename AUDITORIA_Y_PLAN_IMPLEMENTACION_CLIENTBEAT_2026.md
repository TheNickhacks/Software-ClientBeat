# Auditoría Integral de Código y Plan de Implementación — ClientBeat (2026)

> **Estado del documento**: Propuesta para revisión y aprobación previa a la implementación.  
> **Restricción aplicada**: Auditoría 100% de solo lectura. No se ha modificado ningún archivo adicional ni se ha alterado la base de datos.  
> **Alcance auditado**: Configuración Django (`backend/core/`), Autenticación y Onboarding (`apps/accounts`), Negocios y Multi-tenancy (`apps/businesses`), Facturación y Flow Chile (`apps/billing`), Encuestas QR (`apps/encuestas`), Panel Administrativo (`apps/adminpanel`), Dashboard y Páginas (`apps/pages`), Geografía (`apps/geo`), Reputación (`apps/reputation`) y Templates HTML.

---

## 1. Resumen Ejecutivo

La plataforma ClientBeat cuenta con una arquitectura funcional sólida (multi-tenant, wizard de onboarding, integración Flow v2, encuestas QR, benchmark sectorial y panel de soporte). Sin embargo, la auditoría profunda detectó **fallas críticas de seguridad, bugs activos en producción (500/405/datos incorrectos), duplicación de código que sobrescribe vistas administrativas y cuellos de botella de rendimiento** que deben corregirse de forma ordenada antes de escalar el tráfico de clientes.

### Distribución de Hallazgos por Severidad

| Prioridad | Cantidad | Riesgo Principal |
| :--- | :---: | :--- |
| **P0 — Crítico (Seguridad / Caídas 500)** | **4** | Bypass de firma en webhook de Flow, escalación de privilegios a Superusuario, crash `NoReverseMatch` en middleware de suscripción y 7 vistas duplicadas/sobrescritas en AdminPanel. |
| **P1 — Alto (Flujos rotos / Integridad)** | **5** | Doble cobro/registro por falta de idempotencia en Flow, botones de cierre de sesión rotos (HTTP 405), Política de Privacidad mostrando Términos, encuestas QR sin límite de spam y límites de plan no aplicados en encuestas custom. |
| **P2 — Medio (Rendimiento / Hardening)** | **5** | Caché Redis desactivada en producción remota (cae a `LocMemCache`), `SECRET_KEY`/`ALLOWED_HOSTS` permisivos si faltan envs, `TenantMiddleware` consultando BD en rutas públicas/admin, latencia residual en pestañas `resumen`/`analisis` y manejo silencioso de excepciones (`except Exception: pass`). |
| **Fuera de Alcance / No Compete Ahora** | **3** | Migración de Tailwind CDN a build Node/PostCSS, rediseño de esquema BD / migraciones destructivas y refactor total a SPA (React/Vue). |

---

## 2. Detalle Técnico de Hallazgos

### 🔴 P0 — CRÍTICOS (Corregir con máxima prioridad)

#### P0-1. Bypass de validación criptográfica en Webhook de Flow Chile
* **Ubicación**: [`backend/apps/billing/flow_service.py`](file:///c:/Users/nnava/Desktop/ClienBeat/backend/apps/billing/flow_service.py#L50-L82) y [`backend/apps/billing/views.py`](file:///c:/Users/nnava/Desktop/ClienBeat/backend/apps/billing/views.py#L572-L643).
* **Problema**: `FlowService.validar_firma_webhook()` valida la firma si viene `'s'` en los parámetros o si viene la cabecera `X-Flow-Signature`. Sin embargo, en la **línea 82 retorna `True` por defecto** si ninguna de las dos viene presente.
* **Impacto**: Cualquier tercero sin autenticación puede enviar un `POST` JSON sin firma a `/billing/flow/webhook/` con `{"event": "invoice.paid", "subscriptionId": "..."}` para activar suscripciones gratuitamente, o con `{"event": "subscription.canceled", ...}` para dar de baja a clientes reales.
* **Cómo corregirlo**:
  1. Cambiar el retorno por defecto de `validar_firma_webhook()` a `False` cuando `not self.is_mock`.
  2. Exigir firma HMAC válida (`'s'` o `X-Flow-Signature`) en todos los eventos JSON de suscripción del Caso B en `WebhookPagoFlowView`.
  3. Mantener el Caso A (notificación solo con `token`) seguro verificando el estado directamente contra la API firmada de Flow (`obtener_estado_pago(token)`).

---

#### P0-2. Escalación de privilegios y 7 clases de vista duplicadas en `adminpanel/views.py`
* **Ubicación**: [`backend/apps/adminpanel/views.py`](file:///c:/Users/nnava/Desktop/ClienBeat/backend/apps/adminpanel/views.py#L2346-L2492) sobrescribiendo las definiciones originales en líneas `834`, `1095`, `1133`, `1156`, `1177`, `1200` y `1225`.
* **Problema**: Existen **7 clases definidas dos veces** en el mismo archivo Python (`AdminPanelPlanMarcarDefaultView`, `AdminPanelUsuariosListView`, `AdminPanelUsuarioCambiarRolView`, `AdminPanelUsuarioCambiarEstadoView`, `AdminPanelUsuarioResetClaveView`, `AdminPanelPlantillasListView`, `AdminPanelPlantillaToggleActivaView`). Python conserva únicamente la segunda definición (al final del archivo), anulando las versiones completas originales (que tenían paginación, validaciones y filtros).
* **Impacto de Seguridad Crítico**:
  * En la versión duplicada de `AdminPanelUsuarioCambiarRolView` (línea 2421), cualquier usuario `ADMIN_SOPORTE` (no superusuario) puede enviar `nuevo_rol=SUPERUSER` y promoverse a sí mismo o a otro usuario a `is_superuser = True`, sin actualizar tampoco el campo `rol` del modelo `User`.
  * `AdminPanelUsuarioCambiarEstadoView` (línea 2442) permite a soporte desactivar a un `SUPERUSER` o a sí mismo.
  * `AdminPanelUsuarioResetClaveView` (línea 2454) permite a soporte resetear la contraseña de un `SUPERUSER` y expone la clave temporal en texto plano dentro del mensaje flash UI.
* **Cómo corregirlo**:
  1. Consolidar en una sola definición limpia cada una de las 7 vistas, eliminando el código duplicado.
  2. En `AdminPanelUsuarioCambiarRolView`, `CambiarEstadoView` y `ResetClaveView`:
     * Prohibir modificar usuarios `is_superuser=True` salvo que `request.user.is_superuser` sea `True`.
     * Prohibir asignar `SUPERUSER` salvo por un `SUPERUSER`.
     * Prohibir que un usuario se desactive o degrade a sí mismo (`target_user.id == request.user.id`).
     * Sincronizar siempre `target_user.rol` junto con `is_staff` / `is_superuser`.

---

#### P0-3. Crash `500 Internal Server Error` (`NoReverseMatch`) y rutas desactualizadas en `SubscriptionRequiredMiddleware`
* **Ubicación**: [`backend/apps/billing/middleware.py`](file:///c:/Users/nnava/Desktop/ClienBeat/backend/apps/billing/middleware.py#L19-L77).
* **Problema**:
  1. La línea 76 ejecuta `reverse('accounts:onboarding')`, pero [`backend/apps/accounts/urls.py`](file:///c:/Users/nnava/Desktop/ClienBeat/backend/apps/accounts/urls.py) **no define `app_name = 'accounts'`**, lo que genera `NoReverseMatch: 'accounts' is not a registered namespace` para todo usuario que tenga `Negocio` pero aún no tenga `Suscripcion`.
  2. `EXEMPT_URL_PREFIXES` contiene rutas incorrectas o incompletas:
     * Tiene `/accounts/password_reset/` (guion bajo) en vez de `/accounts/password-reset/` (guion medio) y omite `/accounts/reset/` y `/accounts/invitacion/`.
     * Tiene `/admin-soporte/` en vez de `/admin-panel/`.
     * Tiene `/terminos-y-condiciones/` y `/politica-de-privacidad/` en vez de `/legal/`.
     * Omite `/geo/` (las APIs de cascada Región → Provincia → Comuna podrían quedar bloqueadas por el paywall).
* **Cómo corregirlo**:
  1. Reemplazar `reverse('accounts:onboarding')` por `reverse('onboarding')` (o ruta explícita `/accounts/onboarding/?paso=3&retomar=1`) sin romper URLs existentes.
  2. Corregir `EXEMPT_URL_PREFIXES` para incluir `/accounts/password-reset/`, `/accounts/reset/`, `/accounts/invitacion/`, `/admin-panel/`, `/legal/` y `/geo/`.

---

#### P0-4. Falla en `IniciarPagoFlowView` (invocación directa sin `.as_view()`)
* **Ubicación**: [`backend/apps/billing/views.py`](file:///c:/Users/nnava/Desktop/ClienBeat/backend/apps/billing/views.py#L476-L483).
* **Problema**: `IniciarPagoFlowView.post()` instancia `IniciarSuscripcionFlowView()` manualmente y llama `view.post(request, *args, **kwargs)` saltándose el ciclo de vida de Django (`setup()`/`dispatch()`).
* **Cómo corregirlo**: Delegar correctamente vía `IniciarSuscripcionFlowView.as_view()(request, *args, **kwargs)`.

---

### 🟠 P1 — ALTOS (Flujos rotos e integridad operativa)

#### P1-1. Falta de idempotencia en retornos y webhooks de Flow (riesgo de pagos duplicados)
* **Ubicación**: [`backend/apps/billing/views.py`](file:///c:/Users/nnava/Desktop/ClienBeat/backend/apps/billing/views.py#L432-L465) (`RetornoRegistroTarjetaFlowView`) y líneas [551-615](file:///c:/Users/nnava/Desktop/ClienBeat/backend/apps/billing/views.py#L551-L615) (`WebhookPagoFlowView`).
* **Problema**:
  1. Si el usuario refresca `/billing/flow/tarjeta-retorno/?token=...` o Flow reenvía el retorno, se llama nuevamente a `crear_suscripcion()`, se crea un segundo registro `Pago` aprobado y se reenvía el correo de activación.
  2. Si Flow reintenta un webhook `invoice.paid` con el mismo `invoiceId`, se duplica el `Pago` y se vuelve a extender `fecha_vencimiento`.
  3. En la línea 554, `pago.datos_webhook.update(estado_info)` lanza `AttributeError` si `pago.datos_webhook` es `None`.
* **Cómo corregirlo**:
  1. Envolver la activación y registro de pagos en `transaction.atomic()` con `select_for_update()` sobre `Suscripcion`.
  2. Verificar existencia previa por `flow_invoice_id` / `token` antes de crear `Pago` o crear nueva suscripción en Flow (si `suscripcion.flow_subscription_id` y `suscripcion.estado == ACTIVA` ya están activos para ese token, redirigir limpiamente sin duplicar).
  3. Inicializar `pago.datos_webhook = {**(pago.datos_webhook or {}), **estado_info}`.

---

#### P1-2. Enlaces de cierre de sesión rotos (HTTP 405 Method Not Allowed)
* **Ubicación**:
  * [`backend/templates/billing/bloqueado.html`](file:///c:/Users/nnava/Desktop/ClienBeat/backend/templates/billing/bloqueado.html#L99)
  * [`backend/templates/partials/_navbar.html`](file:///c:/Users/nnava/Desktop/ClienBeat/backend/templates/partials/_navbar.html#L18-L32)
* **Problema**: Usan `<a href="/accounts/logout/">` (petición `GET`). En Django 5+, `LogoutView` rechaza `GET` con **HTTP 405**, impidiendo que un usuario con suscripción bloqueada pueda cerrar sesión.
* **Cómo corregirlo**: Reemplazar dichos enlaces por `<form method="post" action="/accounts/logout/">` con `{% csrf_token %}` y `<button type="submit">`.

---

#### P1-3. Enlaces legales desalineados (Política de Privacidad muestra Términos y Condiciones)
* **Ubicación**:
  * [`backend/apps/pages/views.py`](file:///c:/Users/nnava/Desktop/ClienBeat/backend/apps/pages/views.py#L109-L125) y líneas [2048-2058](file:///c:/Users/nnava/Desktop/ClienBeat/backend/apps/pages/views.py#L2048-L2058)
  * [`backend/templates/base.html`](file:///c:/Users/nnava/Desktop/ClienBeat/backend/templates/base.html#L213) y [270-271](file:///c:/Users/nnava/Desktop/ClienBeat/backend/templates/base.html#L270-L271)
  * [`backend/templates/admin_panel/base.html`](file:///c:/Users/nnava/Desktop/ClienBeat/backend/templates/admin_panel/base.html#L423-L424)
  * [`backend/templates/accounts/onboarding_paso2.html`](file:///c:/Users/nnava/Desktop/ClienBeat/backend/templates/accounts/onboarding_paso2.html#L256) (`href="#"`)
* **Problema**: `_CONTENIDOS_LEGALES` usa claves en español (`terminos`, `privacidad`, `cookies`), mientras que `base.html` y `admin_panel/base.html` apuntan a `/legal/terms/` y `/legal/privacy/`. Como `legal()` hace fallback a `terminos` si el slug no coincide, **al hacer clic en "Privacidad" se muestran los Términos y Condiciones**. Además, en el Paso 2 del onboarding el enlace a Privacidad apunta a `#`.
* **Cómo corregirlo**:
  1. Agregar alias en `legal()` (`terms` → `terminos`, `privacy` → `privacidad`) para retrocompatibilidad total.
  2. Unificar todos los enlaces en templates hacia `/legal/terminos/` y `/legal/privacidad/` (incluyendo el `href="#"` de `onboarding_paso2.html`).

---

#### P1-4. Encuesta pública QR sin protección anti-spam y sin CSRF
* **Ubicación**: [`backend/apps/encuestas/views.py`](file:///c:/Users/nnava/Desktop/ClienBeat/backend/apps/encuestas/views.py#L54-L93).
* **Problema**: `EncuestaPublicaQRView` tiene `@csrf_exempt` y carece de limitación por tasa (rate limit) o campo honeypot. Un bot puede enviar miles de respuestas falsas con NPS=0 en segundos, destruyendo los KPIs de un negocio y disparando cientos de alertas por correo.
* **Cómo corregirlo**:
  1. Agregar un rate limit ligero basado en `django.core.cache` (ej. máx. 5 envíos por IP + `qr_token` cada 10 minutos).
  2. Incorporar un campo honeypot invisible en `encuesta_publica_qr.html` para descartar bots silenciosamente.
  3. Validar si el formulario ya incluye `{% csrf_token %}` para poder retirar `@csrf_exempt` de forma segura (o mantenerlo solo si hay embeds externos, compensado con el rate limit).

---

#### P1-5. Límites del plan ignorados en `ConfigurarPlantillaView`
* **Ubicación**: [`backend/apps/encuestas/views.py`](file:///c:/Users/nnava/Desktop/ClienBeat/backend/apps/encuestas/views.py#L132-L134).
* **Problema**: Evalúa `getattr(negocio, 'plan', None)`, pero el modelo `Negocio` no tiene un atributo `.plan` (el plan pertenece a `Suscripcion`). Por tanto `plan` siempre resulta `None` y cualquier plan accede a las funciones custom con límite fijo de 5 preguntas.
* **Cómo corregirlo**: Obtener el plan desde la suscripción activa del negocio (`Suscripcion.objects.select_related('plan').filter(negocio=negocio).order_by('-fecha_inicio').first()`), manteniendo fallback seguro si no existe.

---

### 🟡 P2 — MEDIOS (Rendimiento, Estabilidad y Hardening de Producción)

#### P2-1. Caché Redis desactivada en entornos remotos de producción
* **Ubicación**: [`backend/core/settings.py`](file:///c:/Users/nnava/Desktop/ClienBeat/backend/core/settings.py#L147-L163).
* **Problema**: La condición `if REDIS_URL and (REDIS_URL.startswith('redis://localhost') or REDIS_URL.startswith('redis://127.0.0.1'))` impide usar Redis cuando `REDIS_URL` apunta a un servicio gestionado en producción (`rediss://...` o host remoto), cayendo silenciosamente a `LocMemCache` (que no se comparte entre workers de Gunicorn).
* **Cómo corregirlo**: Habilitar `RedisCache` cuando `REDIS_URL` sea válida (`redis://` o `rediss://`) y no sea un placeholder, con `IGNORE_EXCEPTIONS: True` en `OPTIONS` para que un fallo temporal de Redis nunca tumbe el sitio.

---

#### P2-2. Hardening de variables críticas en producción (`settings.py`)
* **Ubicación**: [`backend/core/settings.py`](file:///c:/Users/nnava/Desktop/ClienBeat/backend/core/settings.py#L15-L20) y [201-206](file:///c:/Users/nnava/Desktop/ClienBeat/backend/core/settings.py#L201-L206).
* **Problema**:
  * Si `DJANGO_DEBUG=False` y falta `DJANGO_SECRET_KEY`, el sistema arranca con la clave insegura por defecto (`dev-insecure-change-me...`).
  * `ALLOWED_HOSTS` cae en `['*']` por defecto si falta `DJANGO_ALLOWED_HOSTS`.
  * `CORS_ALLOWED_ORIGINS` no incluye `https://clientbeat.cl` ni `https://www.clientbeat.cl`.
  * Falta `SECURE_REFERRER_POLICY = 'same-origin'`.
* **Cómo corregirlo**: Validar/restringir valores por defecto seguros cuando `not DEBUG`, agregar los dominios de producción a `CORS_ALLOWED_ORIGINS` y configurar `SECURE_REFERRER_POLICY`.

---

#### P2-3. Consultas redundantes en `TenantMiddleware`
* **Ubicación**: [`backend/apps/businesses/middleware/tenant.py`](file:///c:/Users/nnava/Desktop/ClienBeat/backend/apps/businesses/middleware/tenant.py#L13-L28).
* **Problema**: Ejecuta consultas SQL a NeonDB incluso en rutas donde no se usa `request.negocio` (`/geo/`, `/legal/`, `/billing/flow/webhook/`, `/e/`, `/admin-panel/`), sumando ~150-300 ms por petición.
* **Cómo corregirlo**: Ampliar los prefijos omitidos en `TenantMiddleware` (`/static/`, `/media/`, `/favicon.ico`, `/geo/`, `/legal/`, `/billing/flow/webhook/`, `/e/`, `/admin-panel/`).

---

#### P2-4. Vistas huérfanas / sin protección y excepciones silenciadas
* **Ubicación**:
  * [`backend/apps/businesses/views.py`](file:///c:/Users/nnava/Desktop/ClienBeat/backend/apps/businesses/views.py#L4-L5): `businesses_placeholder` retorna `None` (lanza `ValueError` si se enruta).
  * [`backend/apps/reputation/views.py`](file:///c:/Users/nnava/Desktop/ClienBeat/backend/apps/reputation/views.py#L5-L7): `ReputationHomeView` carece de `LoginRequiredMixin`.
  * Múltiples bloques `except Exception: pass` en `accounts/views.py`, `encuestas/views.py`, `reputation/services.py` y `adminpanel/views.py` ocultan errores reales en producción.
* **Cómo corregirlo**: Proteger `ReputationHomeView` con `LoginRequiredMixin`, devolver respuesta válida o retirar `businesses_placeholder`, y registrar logs (`logger.warning`/`logger.exception`) en bloques `except` críticos (notificaciones, pagos, auditoría).

---

#### P2-5. Limpieza del repositorio (archivos temporales en `backend/scratch/`)
* **Ubicación**: `backend/scratch/test_tab_optimization.py`, `backend/scratch/test_admin_urls.py`, etc.
* **Problema**: Scripts ad-hoc mezclados dentro de `backend/` junto al código productivo.
* **Cómo corregirlo**: Mover pruebas válidas a suites formales de tests Django (`tests.py`) o mantener scripts temporales fuera del código productivo / en `.gitignore`.

---

## 3. Qué Compete Corregir vs. Qué NO Conviene Tocar Ahora

### ✅ Sí compete implementar en este ciclo (Alto impacto, 0 riesgo de esquema BD)
* **Todos los hallazgos P0 (4) y P1 (5)**: Son bugs reales o brechas de seguridad que afectan pagos, permisos, cierre de sesión, textos legales y estabilidad. **Ninguno requiere migraciones de base de datos.**
* **Hallazgos P2-1, P2-2, P2-3 y P2-4**: Mejoran seguridad de producción, velocidad transversal (menos queries por request) y observabilidad en logs.

### ⏸️ NO compete / Diferir para una fase posterior
1. **Alteraciones de esquema o migraciones de base de datos**: No son necesarias para ninguno de los hallazgos anteriores; se respeta integridad 100% de los datos en producción.
2. **Compilación local de Tailwind CSS (reemplazar CDN por pipeline Node/PostCSS)**: Aunque optimizaría aún más el peso inicial del frontend, implica introducir toolchain Node en el pipeline de despliegue (Render/CI) y no resuelve ningún error funcional actual (el FOUC ya fue resuelto).
3. **Reescritura del Dashboard a SPA (React/Next.js)**: Innecesario; las transiciones asíncronas actuales y optimización por pestaña cubren la experiencia sin riesgo de regresiones masivas.

---

## 4. Plan de Implementación por Fases

> **Garantía**: 0 cambios en base de datos, 0 migraciones, 100% compatible con los flujos ya funcionales.

### Fase 1 — Seguridad y Bloqueos Críticos (P0)
1. **Flow Webhook (`flow_service.py` + `billing/views.py`)**:
   * Cerrar bypass en `validar_firma_webhook()` (retornar `False` si falta firma en modo no-mock).
   * Corregir `IniciarPagoFlowView` para delegar mediante `.as_view()`.
2. **Middleware de Suscripción (`billing/middleware.py`)**:
   * Corregir `reverse('accounts:onboarding')` → `reverse('onboarding')`.
   * Actualizar `EXEMPT_URL_PREFIXES` con `/accounts/password-reset/`, `/accounts/reset/`, `/accounts/invitacion/`, `/admin-panel/`, `/legal/` y `/geo/`.
3. **AdminPanel (`adminpanel/views.py`)**:
   * Eliminar las 7 clases duplicadas al final del archivo consolidando lo mejor de ambas versiones.
   * Restringir cambios de rol/estado/clave sobre superusuarios y auto-modificaciones.

### Fase 2 — Integridad de Pagos, Flujos de Usuario y Encuestas (P1)
4. **Idempotencia en Flow (`billing/views.py`)**:
   * Proteger `RetornoRegistroTarjetaFlowView` y `WebhookPagoFlowView` con `transaction.atomic()` + verificación de `flow_invoice_id`/estado previo + inicialización segura de `datos_webhook`.
5. **Logout POST y Enlaces Legales (`templates/` + `pages/views.py`)**:
   * Cambiar `<a href="/accounts/logout/">` por formularios `POST` con CSRF en `billing/bloqueado.html` y `partials/_navbar.html`.
   * Agregar alias `terms`/`privacy` en `pages/views.py:legal()` y corregir enlaces en `base.html`, `admin_panel/base.html` y `onboarding_paso2.html`.
6. **Encuestas QR (`encuestas/views.py` + template QR)**:
   * Añadir rate limit por IP + `qr_token` y honeypot en `EncuestaPublicaQRView`.
   * Corregir lectura del plan activo desde `Suscripcion` en `ConfigurarPlantillaView`.

### Fase 3 — Hardening y Optimización Transversal (P2)
7. **Configuración y Middleware (`core/settings.py`, `tenant.py`, `reputation/views.py`)**:
   * Habilitar Redis remoto (`redis://`/`rediss://`) con tolerancia a fallos (`IGNORE_EXCEPTIONS: True`).
   * Agregar dominios productivos a `CORS_ALLOWED_ORIGINS` y `SECURE_REFERRER_POLICY`.
   * Excluir rutas públicas/admin/geo innecesarias en `TenantMiddleware`.
   * Agregar `LoginRequiredMixin` a `ReputationHomeView` y logging en excepciones críticas.

### Fase 4 — Validación Automatizada (con Rollback / 0 cambios en BD)
8. **Suite de verificación integral**:
   * `python backend/manage.py check`
   * Pruebas automatizadas de:
     * Webhook Flow sin firma → `403 Forbidden` (en modo no-mock).
     * Webhook Flow duplicado → 0 pagos duplicados.
     * `ADMIN_SOPORTE` intentando escalar a `SUPERUSER` → bloqueado.
     * `SubscriptionRequiredMiddleware` con negocio sin suscripción → redirección `302` limpia (sin `NoReverseMatch`).
     * `/legal/privacy/` y `/legal/privacidad/` → muestran Política de Privacidad.
     * Logout en `bloqueado.html` vía `POST` → `302` (sin `405`).
     * Rate limit en encuesta QR pública → bloquea ráfaga abusiva.
     * Regresión de Onboarding (Paso 1 → 2 → 3) y Dashboard (6 pestañas).

---

## 5. Aprobación Requerida

Por favor indícame si deseas:
* **Opción A (Recomendada)**: Ejecutar las **Fases 1, 2, 3 y 4 completas** (incluyendo el commit pendiente de los arreglos de onboarding ya probados).
* **Opción B**: Ejecutar solo **Fase 1 y Fase 2** (críticos de seguridad y bugs funcionales) y dejar Fase 3 para después.
* **Opción C**: Ajustar algún punto específico del plan antes de implementarlo.

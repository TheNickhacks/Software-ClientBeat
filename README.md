# ClientBeat — Plataforma SaaS de Experiencia de Clientes, Encuestas QR y Reputación

**ClientBeat** (`https://clientbeat.cl`) es una plataforma SaaS multi-sucursal diseñada para que negocios en Chile midan, analicen y comparen la satisfacción de sus clientes en tiempo real mediante **encuestas QR nativas (CSAT & NPS)**, **análisis automatizado de categorías según rubro**, **integración con Google Places API (New v1)** y **Benchmark sectorial ClientBeat**, con facturación recurrente integrada vía **Flow Chile**.

---

## Arquitectura y Stack Tecnológico

| Capa | Tecnología |
|---|---|
| **Backend** | Python 3.11 · Django 5.1 · Django REST Framework 3.15 |
| **Base de Datos** | PostgreSQL Serverless (Neon, `sslmode=require`, `CONN_MAX_AGE=600`) |
| **Caché y Colas** | Redis 7 · Celery 5.4 · `django-celery-beat` · Flower 2.0 |
| **Frontend / UI** | Django Templates · Tailwind CSS · HTMX · Chart.js · WhiteNoise |
| **Pagos y Suscripciones** | Flow Chile API (Enrolamiento de tarjeta + Suscripciones recurrentes + Webhooks HMAC-SHA256) |
| **Reputación Externa** | Google Places API (New v1) con resolución segura anti-SSRF de enlaces de Google Maps |
| **Correo Transaccional** | SMTP TLS (`smtp.gmail.com:587`) con plantillas corporativas HTML |
| **Infraestructura** | Docker & Docker Compose · Gunicorn · Reverse Proxy HTTPS |

---

## Estructura del Repositorio

```text
ClienBeat/
├── backend/
│   ├── apps/
│   │   ├── accounts/       # Autenticación, Onboarding obligatorio de 3 pasos, RBAC, Perfil y Equipo
│   │   ├── adminpanel/     # Panel de Gestión de Servicio (/admin-panel/), Reportería Excel, Auditoría y ARCO
│   │   ├── billing/        # Planes, Suscripciones Flow, Webhooks, Avisos previos de cobro y Paywall
│   │   ├── businesses/     # Multi-tenancy (Negocio, Local, MiembroEquipo, InvitacionEquipo, Competidor)
│   │   ├── encuestas/      # Encuestas públicas QR (/e/<qr_token>/), plantillas y AnalizadorCategoriasQR
│   │   ├── geo/            # Regiones, Provincias, Comunas de Chile y Catálogo de 37 Rubros + Dimensiones
│   │   ├── notifications/  # Notificaciones in-app, alertas por correo (CSAT/NPS/Reseñas) y preferencias
│   │   ├── pages/          # Landing comercial, Dashboard multi-pestaña, descarga QR PNG HD y Matriz Excel
│   │   ├── reputation/     # Sincronización Google Places API v1, sentimiento y cálculo de Benchmark
│   │   ├── sentiment/      # Diccionario de sentimiento y modismos chilenos (115 términos ponderados)
│   │   └── surveys/        # Modelos base de cuestionarios estructurados
│   ├── core/               # settings.py, urls.py, url_utils.py (SITE_URL centralizada), celery.py, wsgi.py
│   ├── static/             # Hojas de estilo compiladas y activos de marca (LogoClientBeat)
│   ├── templates/          # Vistas HTML del Dashboard, Onboarding, Billing, Correos y Panel Admin
│   └── manage.py
├── Dockerfile
├── docker-compose.yml
├── entrypoint.sh
├── regiones-chile.xlsx     # Fuente geográfica oficial utilizada por `manage.py seed_geo`
└── requirements.txt
```

---

## Módulos Principales

1. **Onboarding Estricto de 3 Pasos y Suscripción Flow**:
   - Paso 1: Registro de titular y verificación de términos.
   - Paso 2: Configuración obligatoria de empresa, rubro oficial y sucursales.
   - Paso 3: Selección de plan y enrolamiento de tarjeta en Flow (`urlReturn` y `urlCallback` centralizados con `SITE_URL`), pantalla de confirmación *¡Tu plan está validado!* y correo automático de bienvenida.
2. **Dashboard Multi-Pestaña (`/dashboard/`)**:
   - **Resumen KPI**: NPS, % CSAT, volumen 30 días, latencia entre respuestas y distribución temporal.
   - **Benchmark ClientBeat**: Ranking anónimo sectorial (activo automáticamente cuando existen >1 locales activos en el mismo rubro).
   - **CSAT y NPS**: Filtros duales independientes por sucursal/temporalidad y ranking de áreas mejor y peor evaluadas según dimensiones del rubro.
   - **Reseñas Google**: Conexión directa pegando el enlace de Google Maps del local, distribución de estrellas, horarios/días peak y separación de hallazgos positivos/negativos por temática.
   - **Análisis Comparativo**: Tarjetas por sucursal (máx. 4), series históricas CSAT/NPS, comparativas por local vs. rubro y **consolidación Google + Encuestas QR** por tópico del rubro.
   - **Mi QR**: Generador y descarga de QR en PNG HD con logo por sucursal, activación/desactivación por local, clasificación automática por dimensiones/atributos del rubro y descarga de **Matriz de Respuestas QR en Excel (`.xlsx`)**.
3. **Panel Administrativo de Doble Capa**:
   - `/admin-panel/`: Gestión comercial no técnica (`ADMIN_SOPORTE`) para clientes, suscripciones, otorgamiento de demos, edición libre de planes, simulador tarifario, criterios metodológicos, reportería Excel, plantillas de correo, auditoría y solicitudes ARCO (Ley 21.719).
   - `/admin/`: Django Admin técnico restringido exclusivamente a `is_superuser=True`.
4. **Automatización de Cobranza (Celery Beat)**:
   - `08:30 America/Santiago`: `billing.procesar_ciclos_vencidos_diario` (control de ciclos, período de gracia configurable y bloqueo por morosidad).
   - `09:00 America/Santiago`: `billing.enviar_avisos_previos_diario` (correo automático idempotente 2 días antes de cada cobro recurrente con monto, plan, período y últimos 4 dígitos de la tarjeta).

---

## Configuración de Variables de Entorno (`.env`)

Crear un archivo `.env` en la raíz del proyecto:

```env
# Django & Dominio
DJANGO_SECRET_KEY=cambiar_por_clave_aleatoria_segura
DJANGO_DEBUG=False
DJANGO_ALLOWED_HOSTS=clientbeat.cl,www.clientbeat.cl,127.0.0.1,localhost
SITE_URL=https://clientbeat.cl
SITE_DOMAIN=https://clientbeat.cl
CSRF_TRUSTED_ORIGINS=https://clientbeat.cl,https://www.clientbeat.cl,https://www.flow.cl,https://sandbox.flow.cl
DJANGO_SECURE_SSL_REDIRECT=True

# Base de Datos (PostgreSQL / Neon)
DATABASE_URL=postgresql://usuario:password@host/dbname?sslmode=require

# Redis & Celery
REDIS_URL=redis://redis:6379/0
CELERY_BROKER_URL=redis://redis:6379/0
CELERY_RESULT_BACKEND=redis://redis:6379/0
FLOWER_PASSWORD=cambiar_password_flower

# Flow Chile ('sandbox' o 'production')
FLOW_ENVIRONMENT=production
FLOW_PROD_API_KEY=
FLOW_PROD_SECRET_KEY=
FLOW_WEBHOOK_SECRET=
FLOW_DIAS_GRACIA_IMPAGO=3

# Google Places API (New v1)
GOOGLE_PLACES_API_KEY=
GOOGLE_PLACES_USE_NEW_API=True
USE_MOCK_GOOGLE_PLACES=False

# Correo SMTP
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=contactoclientbeat@gmail.com
EMAIL_HOST_PASSWORD=
DEFAULT_FROM_EMAIL=Client Beat <contactoclientbeat@gmail.com>

# Datos Corporativos
EMPRESA_NOMBRE=Client Beat SpA
EMPRESA_RUT=77.607.311-3
EMPRESA_DOMICILIO=Asturias 790, Rancagua
EMPRESA_CONTACTO=contactoclientbeat@gmail.com
EMPRESA_SITIO_WEB=www.clientbeat.cl
```

---

## Ejecución Local (Desarrollo)

```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Linux / macOS:
# source .venv/bin/activate

pip install -r requirements.txt
python backend/manage.py migrate
python backend/manage.py seed_geo
python backend/manage.py seed_rubros
python backend/manage.py seed_planes_oficiales
python backend/manage.py seed_diccionario_sentimiento
python backend/manage.py seed_notificaciones
python backend/manage.py runserver
```

---

## Despliegue y Operación en Producción (Docker Compose)

```bash
# Actualizar código y recrear servicios recargando variables de .env
git pull origin main
docker compose up -d --force-recreate web celery-worker celery-beat flower

# Verificar estado de contenedores
docker compose ps
```

### Comandos Administrativos (`manage.py`)

| Comando | Descripción |
|---|---|
| `seed_geo` | Carga regiones, provincias y comunas desde `regiones-chile.xlsx`. |
| `seed_rubros` | Carga las categorías Google, los 37 rubros y sus dimensiones/atributos. |
| `seed_planes_oficiales` | Asegura los 3 planes comerciales oficiales activos. |
| `seed_diccionario_sentimiento` | Carga el diccionario ponderado de polaridad y modismos chilenos. |
| `seed_notificaciones` | Carga las 24 plantillas corporativas de notificaciones y correos. |
| `sincronizar_planes_flow` | Actualiza en Flow el `urlCallback` (`SITE_URL/billing/flow/webhook/`) de los planes activos. |
| `enviar_avisos_cobro` | Envía avisos por correo 2 días antes de cada renovación automática (`--dias 2`). |
| `procesar_ciclos_vencidos` | Evalúa vencimientos, días de gracia y bloqueo de suscripciones impagas. |
| `sincronizar_google_places` | Sincroniza reseñas y benchmark Google Places para los locales conectados. |
| `limpiar_datos_prueba` | Audita (modo simulación por defecto) o purga (`--ejecutar`) registros de prueba protegiendo cuentas reales. |

---

© Client Beat SpA — Todos los derechos reservados.

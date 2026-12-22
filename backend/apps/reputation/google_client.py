import logging
import re
import time
import random
import hashlib
import urllib.parse
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any, Tuple
from decimal import Decimal

from django.conf import settings
from django.utils import timezone

logger = logging.getLogger('clientbeat')

ALLOWED_GOOGLE_MAPS_HOSTS = {
    'maps.app.goo.gl',
    'goo.gl',
    'g.page',
    'www.g.page',
    'g.co',
    'www.google.com',
    'google.com',
    'maps.google.com',
    'www.google.cl',
    'google.cl',
    'maps.google.cl',
    'search.google.com',
}

FIELDS_DETAILS_NEW = (
    'id,displayName,formattedAddress,rating,userRatingCount,'
    'location,types,primaryType,addressComponents,reviews'
)
FIELDS_SEARCH_NEW = (
    'places.id,places.displayName,places.formattedAddress,'
    'places.rating,places.userRatingCount,places.location,places.types'
)


@dataclass
class GooglePlaceReview:
    google_review_id: str
    autor_nombre: str
    autor_foto_url: Optional[str]
    calificacion: int
    comentario: Optional[str]
    fecha_google: datetime
    autor_url: Optional[str] = None

    @staticmethod
    def _hash_id(parts: list) -> str:
        h = hashlib.sha1('|'.join(str(p) for p in parts).encode('utf-8')).hexdigest()
        return f'GR-{h}'


@dataclass
class GooglePlace:
    place_id: str
    nombre: str
    direccion: Optional[str]
    rating: Optional[Decimal]
    numero_opiniones: Optional[int]
    latitud: Optional[Decimal]
    longitud: Optional[Decimal]
    rubro_google: Optional[str]
    comuna: Optional[str]
    opiniones: List[GooglePlaceReview] = field(default_factory=list)


class GooglePlacesClientError(Exception):
    pass


class GooglePlacesClient:
    BASE_NEW = 'https://places.googleapis.com/v1'
    BASE_LEGACY = 'https://maps.googleapis.com/maps/api/place'

    def __init__(
        self,
        api_key: Optional[str] = None,
        use_new_api: Optional[bool] = None,
        rate_limit_per_second: Optional[float] = None,
        max_retries: Optional[int] = None,
    ):
        self.api_key = api_key or settings.GOOGLE_PLACES_API_KEY
        self.use_new_api = use_new_api if use_new_api is not None else settings.GOOGLE_PLACES_USE_NEW_API
        self.rate_limit_per_second = rate_limit_per_second or settings.GOOGLE_PLACES_RATE_LIMIT_PER_SECOND
        self.max_retries = max_retries or settings.GOOGLE_PLACES_MAX_RETRIES
        self._last_request_at = 0.0

    # --------- internals ---------
    def _throttle(self):
        if self.rate_limit_per_second <= 0:
            return
        min_interval = 1.0 / self.rate_limit_per_second
        now = time.time()
        wait = min_interval - (now - self._last_request_at)
        if wait > 0:
            time.sleep(wait)
        self._last_request_at = time.time()

    def _request(
        self,
        method: str,
        url: str,
        *,
        params: Optional[dict] = None,
        json_body: Optional[dict] = None,
        field_mask: Optional[str] = None,
    ) -> dict:
        import json as _json
        import urllib.request as _urllib_req
        import urllib.error as _urllib_err

        last_exc = None
        for attempt in range(1, self.max_retries + 1):
            self._throttle()
            try:
                headers: Dict[str, str] = {}
                if self.use_new_api and 'places.googleapis.com' in url:
                    headers['X-Goog-Api-Key'] = self.api_key
                    headers['X-Goog-FieldMask'] = field_mask or FIELDS_DETAILS_NEW

                full_url = url
                if params:
                    qs = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
                    full_url = f'{url}?{qs}' if '?' not in url else f'{url}&{qs}'

                data_bytes = None
                if method.upper() == 'POST':
                    headers['Content-Type'] = 'application/json'
                    data_bytes = _json.dumps(json_body or {}).encode('utf-8')
                elif method.upper() != 'GET':  # pragma: no cover
                    raise ValueError(f'Método HTTP no soportado: {method}')

                req = _urllib_req.Request(full_url, data=data_bytes, headers=headers, method=method.upper())
                with _urllib_req.urlopen(req, timeout=30) as resp:
                    raw = resp.read().decode('utf-8')
                    return _json.loads(raw) if raw else {}
            except _urllib_err.HTTPError as e:
                last_exc = e
                code = getattr(e, 'code', 0)
                if code == 429:
                    wait_s = min(2 ** attempt, 15)
                    logger.warning('Google Places rate limit 429. Reintento %s/%s en %ss', attempt, self.max_retries, wait_s)
                    time.sleep(wait_s)
                    continue
                if code >= 500:
                    wait_s = min(2 ** attempt, 10)
                    logger.warning('Google Places server error %s. Reintento %s/%s en %ss', code, attempt, self.max_retries, wait_s)
                    time.sleep(wait_s)
                    continue
                try:
                    err_body = e.read().decode('utf-8', errors='ignore')[:300]
                except Exception:
                    err_body = str(e)
                raise GooglePlacesClientError(f'Google Places HTTP {code}: {err_body}')
            except Exception as e:
                last_exc = e
                wait_s = min(2 ** attempt, 10)
                logger.warning('Google Places error intento %s/%s: %s. Espera %ss', attempt, self.max_retries, e, wait_s)
                time.sleep(wait_s)
        raise GooglePlacesClientError(f'Google Places falló después de {self.max_retries} intentos: {last_exc}')

    # --------- high level public ---------
    def search_places_text(
        self,
        query: str,
        language: str = 'es-CL',
        region_code: str = 'CL',
        max_results: int = 10,
        lat: Optional[float] = None,
        lng: Optional[float] = None,
        radius_m: float = 250.0,
    ) -> List[Dict[str, Any]]:
        if not self.api_key:
            raise GooglePlacesClientError('GOOGLE_PLACES_API_KEY no está configurada.')
        if self.use_new_api:
            url = f'{self.BASE_NEW}/places:searchText'
            body: Dict[str, Any] = {
                'textQuery': query,
                'languageCode': language,
                'regionCode': region_code,
                'pageSize': max_results,
            }
            if lat is not None and lng is not None:
                body['locationBias'] = {
                    'circle': {
                        'center': {'latitude': float(lat), 'longitude': float(lng)},
                        'radius': float(radius_m),
                    }
                }
            data = self._request('POST', url, json_body=body, field_mask=FIELDS_SEARCH_NEW)
            return list(data.get('places', []) or [])
        else:  # legacy
            url = f'{self.BASE_LEGACY}/textsearch/json'
            params: Dict[str, Any] = {
                'query': query,
                'language': language,
                'region': region_code,
                'key': self.api_key,
            }
            if lat is not None and lng is not None:
                params['location'] = f'{lat},{lng}'
                params['radius'] = int(radius_m)
            data = self._request('GET', url, params=params)
            return list(data.get('results', []) or [])

    def get_place_details(self, place_id: str, language: str = 'es-CL') -> Optional[Dict[str, Any]]:
        if not self.api_key:
            raise GooglePlacesClientError('GOOGLE_PLACES_API_KEY no está configurada.')
        if self.use_new_api:
            url = f'{self.BASE_NEW}/places/{place_id}'
            params = {'languageCode': language}
            return self._request('GET', url, params=params, field_mask=FIELDS_DETAILS_NEW)
        else:
            url = f'{self.BASE_LEGACY}/details/json'
            params = {
                'place_id': place_id,
                'language': language,
                'fields': 'place_id,name,formatted_address,geometry,rating,user_ratings_total,reviews,types',
                'key': self.api_key,
            }
            data = self._request('GET', url, params=params)
            return data.get('result')

    def _reviews_from_place_dict(self, place: dict, place_id: str) -> List[GooglePlaceReview]:
        from datetime import timezone as dt_timezone
        reviews_raw = place.get('reviews') or []
        out: List[GooglePlaceReview] = []
        for r in reviews_raw:
            # Soportar Places API (New) v1 y Legacy transparentemente
            attr = r.get('authorAttribution') or {}
            author = attr.get('displayName') or r.get('author_name') or 'Usuario Google'
            photo_url = attr.get('photoUri') or r.get('profile_photo_url') or None
            author_url = attr.get('uri') or r.get('author_url') or None
            rating = int(r.get('rating') or 0)

            text_raw = r.get('text')
            if isinstance(text_raw, dict):
                text = text_raw.get('text') or ''
            else:
                text = str(text_raw or '')
            if not text:
                orig_raw = r.get('originalText')
                if isinstance(orig_raw, dict):
                    text = orig_raw.get('text') or ''

            publish_time = r.get('publishTime')
            time_seconds = r.get('time')
            fecha = None
            if publish_time:
                try:
                    iso_str = str(publish_time).replace('Z', '+00:00')
                    fecha = datetime.fromisoformat(iso_str)
                    if fecha.tzinfo is None:
                        fecha = fecha.replace(tzinfo=dt_timezone.utc)
                except Exception:
                    fecha = None
            if fecha is None and time_seconds:
                try:
                    fecha = datetime.fromtimestamp(int(time_seconds), tz=dt_timezone.utc)
                except Exception:
                    fecha = None
            if fecha is None:
                fecha = timezone.now() - timedelta(days=random.randint(1, 30))

            rid = GooglePlaceReview._hash_id([
                place_id, author, rating, text, int(fecha.timestamp())
            ])
            out.append(GooglePlaceReview(
                google_review_id=rid,
                autor_nombre=author,
                autor_foto_url=photo_url,
                calificacion=rating,
                comentario=text or None,
                fecha_google=fecha,
                autor_url=author_url,
            ))
        return out

    def get_place(self, place_id: str) -> Optional[GooglePlace]:
        details = self.get_place_details(place_id)
        if not details:
            return None
        reviews = self._reviews_from_place_dict(details, place_id)
        rating = details.get('rating')
        rating_d = Decimal(str(rating)) if rating is not None else None
        lat = lon = None
        if self.use_new_api or 'displayName' in details or 'formattedAddress' in details:
            loc_raw = details.get('location') or {}
            loc = loc_raw.get('latLng') if isinstance(loc_raw.get('latLng'), dict) else loc_raw
            if 'latitude' in loc:
                lat = Decimal(str(loc['latitude']))
            if 'longitude' in loc:
                lon = Decimal(str(loc['longitude']))
            address = details.get('formattedAddress') or details.get('formatted_address')
            types = details.get('types') or []
            rubro = details.get('primaryType') or (types[0] if types else None)
            comuna = None
            for comp in details.get('addressComponents') or []:
                types_comp = comp.get('types') or []
                if 'locality' in types_comp or 'administrative_area_level_3' in types_comp:
                    comuna = (comp.get('shortText') or comp.get('longText') or comp.get('text') or None)
                    break
            disp = details.get('displayName')
            nombre = disp.get('text') if isinstance(disp, dict) else (details.get('name') or '')
            total = details.get('userRatingCount') if details.get('userRatingCount') is not None else details.get('user_ratings_total')
        else:
            geo = (details.get('geometry') or {}).get('location') or {}
            if 'lat' in geo:
                lat = Decimal(str(geo['lat']))
            if 'lng' in geo:
                lon = Decimal(str(geo['lng']))
            address = details.get('formatted_address')
            types = details.get('types') or []
            rubro = types[0] if types else None
            comuna = None
            nombre = details.get('name') or ''
            total = details.get('user_ratings_total')
        return GooglePlace(
            place_id=place_id,
            nombre=nombre,
            direccion=address,
            rating=rating_d,
            numero_opiniones=int(total) if total is not None else None,
            latitud=lat,
            longitud=lon,
            rubro_google=rubro,
            comuna=comuna,
            opiniones=reviews,
        )


class GoogleMapsUrlResolver:
    """
    Resuelve un link de Google Maps entregado por el usuario (corto o largo) a un `place_id` válido.
    Incluye validación estricta anti-SSRF (solo dominios oficiales de Google Maps).
    """

    RE_PLACE_ID = re.compile(r'(?:placeid=|place_id=|!1s)(ChIJ[A-Za-z0-9_-]{10,})', re.IGNORECASE)
    RE_PLACE_NAME = re.compile(r'/maps/place/([^/?@#]+)', re.IGNORECASE)
    RE_COORDS_DATA = re.compile(r'!3d(-?\d+\.\d+)!4d(-?\d+\.\d+)')
    RE_COORDS_AT = re.compile(r'@(-?\d+\.\d+),(-?\d+\.\d+)')

    @classmethod
    def validar_url_google(cls, raw_url: str) -> str:
        url = (raw_url or '').strip()
        if not url:
            raise GooglePlacesClientError('Debes ingresar un enlace de Google Maps.')
        if not url.startswith(('https://', 'http://')):
            url = 'https://' + url
        parsed = urllib.parse.urlparse(url)
        host = (parsed.hostname or '').lower()
        if parsed.scheme not in ('https', 'http') or host not in ALLOWED_GOOGLE_MAPS_HOSTS:
            raise GooglePlacesClientError(
                'El enlace debe ser una URL oficial de Google Maps '
                '(ej: https://maps.app.goo.gl/... o https://www.google.com/maps/place/...).'
            )
        return url

    @classmethod
    def expandir_url(cls, url: str) -> str:
        parsed = urllib.parse.urlparse(url)
        host = (parsed.hostname or '').lower()
        if host not in ('maps.app.goo.gl', 'goo.gl', 'g.page', 'www.g.page', 'g.co'):
            return url
        try:
            import urllib.request as _urllib_req
            req = _urllib_req.Request(url, headers={'User-Agent': 'ClientBeat-MapsResolver/1.0'})
            with _urllib_req.urlopen(req, timeout=8) as resp:
                final_url = resp.geturl() or url
            final_host = (urllib.parse.urlparse(final_url).hostname or '').lower()
            if final_host in ALLOWED_GOOGLE_MAPS_HOSTS:
                return final_url
            return url
        except Exception as e:
            logger.warning('No se pudo expandir link corto de Google Maps (%s): %s', url, e)
            return url

    @classmethod
    def parsear_componentes(cls, url: str) -> Dict[str, Any]:
        direct_pid = None
        m_pid = cls.RE_PLACE_ID.search(url)
        if m_pid:
            direct_pid = m_pid.group(1)

        nombre = None
        m_name = cls.RE_PLACE_NAME.search(url)
        if m_name:
            nombre = urllib.parse.unquote_plus(m_name.group(1)).strip()

        if not nombre:
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
            q_val = (qs.get('q') or qs.get('query') or [None])[0]
            if q_val and not q_val.startswith('place_id:'):
                nombre = q_val.strip()
            elif q_val and q_val.startswith('place_id:'):
                direct_pid = q_val.replace('place_id:', '').strip()

        lat = lng = None
        m_coords = cls.RE_COORDS_DATA.search(url) or cls.RE_COORDS_AT.search(url)
        if m_coords:
            try:
                lat = float(m_coords.group(1))
                lng = float(m_coords.group(2))
            except ValueError:
                lat = lng = None

        return {
            'place_id': direct_pid,
            'nombre': nombre,
            'lat': lat,
            'lng': lng,
            'url_canonica': url,
        }

    @classmethod
    def resolver_place_id(
        cls,
        raw_url: str,
        client: GooglePlacesClient,
        fallback_query: Optional[str] = None,
    ) -> Tuple[str, Dict[str, Any]]:
        url_valida = cls.validar_url_google(raw_url)
        url_final = cls.expandir_url(url_valida)
        info = cls.parsear_componentes(url_final)

        if info['place_id']:
            return info['place_id'], info

        query = info['nombre'] or fallback_query
        if not query:
            raise GooglePlacesClientError(
                'No pudimos identificar el nombre del local en ese link. '
                'Asegúrate de copiar el enlace directo del perfil del negocio en Google Maps.'
            )

        resultados = client.search_places_text(
            query=query,
            max_results=3,
            lat=info['lat'],
            lng=info['lng'],
            radius_m=250.0,
        )
        if not resultados:
            raise GooglePlacesClientError(
                f'No encontramos un perfil en Google Places para "{query}". Verifica el link de Google Maps.'
            )
        top = resultados[0]
        pid = top.get('id') or top.get('place_id')
        if not pid:
            raise GooglePlacesClientError('Google Places no devolvió un Place ID válido para ese enlace.')
        info['place_id'] = pid
        return pid, info


class MockGooglePlacesClient(GooglePlacesClient):
    COMUNAS_COMPETENCIA = [
        'Providencia', 'Las Condes', 'Santiago', 'Ñuñoa', 'La Florida',
        'Viña del Mar', 'Valparaíso', 'Rancagua',
    ]

    NOMBRES_AUTORES = [
        'María González', 'Juan Pérez', 'Camila Rojas', 'Sebastián Muñoz',
        'Francisca Soto', 'Matías López', 'Valentina Fernández', 'Andrés Díaz',
        'Consuelo Martínez', 'Felipe Araya', 'Antonia Paredes', 'Diego Cordero',
    ]

    COMENTARIOS_POOL = {
        5: [
            'Excelente atención y muy buena comida. Volveré sin dudar.',
            'Todo espectacular, desde la atención hasta el café. 100% recomendable.',
            'Mi lugar favorito. El personal siempre amable y los productos son de primera.',
            'Muy buena experiencia. Limpio, ordenado y rápido. 10/10.',
        ],
        4: [
            'Muy buena opción. Precios justos y atención amable. Un par de detalles pero en general bien.',
            'Buen servicio y calidad. A veces hay que esperar un poco pero vale la pena.',
            'Agradable sorpresa. Recomendado para pasar el rato.',
        ],
        3: [
            'Normal. Ni bueno ni malo. Puede mejorar en algunos detalles.',
            'Regular. El precio está bien pero la atención fue mixta.',
            'Estuvo bien, esperaba un poco más por lo que cobran.',
        ],
        2: [
            'No cumplió mis expectativas. Demoró mucho y el pedido llegó incompleto.',
            'Mala atención. La comida era justita. No creo volver.',
            'Falta de limpieza y personal poco amable.',
        ],
        1: [
            'Pésima experiencia. Tuve que reclamar por todo. No lo recomiendo.',
            'Terrible. Pedí algo y me trajeron otra cosa. La atención fue pésima.',
            'No volvería jamás. El producto fue malo y sin solución.',
        ],
    }

    NOMBRES_LOCALES_SUFIJOS = [
        'Express', 'Premium', 'Del Valle', 'Plaza', 'Central', 'Avenida',
        'El Parque', 'Vitacura', 'Providencia', 'Centro', 'Sur', 'Norte',
    ]

    @property
    def MOCK_BASE_DATETIME(self):
        from datetime import timezone as dt_timezone
        return datetime(2026, 8, 30, 12, 0, 0, tzinfo=dt_timezone.utc)

    def __init__(self, *args, **kwargs):
        super().__init__(api_key='MOCK-KEY', *args, **kwargs)
        self._rng = random.Random(20260830)
        logger.info('[MOCK Google Places] iniciado. Respuestas fake determinísticas. Seed=20260830')

    # --------- override public methods ---------
    def search_places_text(self, query: str, language: str = 'es-CL', region_code: str = 'CL', max_results: int = 10, lat: Optional[float] = None, lng: Optional[float] = None, radius_m: float = 250.0, **kwargs) -> List[Dict[str, Any]]:
        time.sleep(0.08)
        base = [w.capitalize() for w in (query or '').split()[:3]] or ['Local', 'Demo']
        rubro_part = ' '.join(base)
        self._rng.seed(int(hashlib.sha1(query.encode('utf-8')).hexdigest()[:8], 16) % (2**32), version=2)
        results = []
        n = min(max_results, 8)
        for i in range(n):
            sufijo = self.NOMBRES_LOCALES_SUFIJOS[i % len(self.NOMBRES_LOCALES_SUFIJOS)]
            comuna = self.COMUNAS_COMPETENCIA[i % len(self.COMUNAS_COMPETENCIA)]
            place_id = f'CH-{hashlib.sha1(f"{rubro_part}{sufijo}{i}".encode()).hexdigest()[:18].upper()}'
            rating = round(self._rng.uniform(3.1, 4.9), 1)
            reviews_count = self._rng.randint(8, 520)
            results.append({
                'name': f'{rubro_part} {sufijo}',
                'id': place_id,
                'place_id': place_id,
                'formattedAddress': f'{self._rng.randint(10, 9999)} Av. Principal, {comuna}, Chile',
                'rating': rating,
                'user_ratings_total': reviews_count,
                'types': [rubro_part.lower().split()[0] if rubro_part else 'restaurant', 'establishment'],
            })
        return results

    def get_place_details(self, place_id: str, language: str = 'es-CL') -> Optional[Dict[str, Any]]:
        time.sleep(0.05)
        self._rng.seed(int(hashlib.sha1(place_id.encode()).hexdigest()[:8], 16) % (2**32))
        nombre = self._generate_name_from_place(place_id)
        comuna = self._rng.choice(self.COMUNAS_COMPETENCIA)
        rating = round(self._rng.uniform(3.0, 4.9), 1)
        reviews_count = self._rng.randint(10, 600)
        lat = Decimal('-33.') + Decimal(self._rng.randint(40000, 46000)) / Decimal('100000')
        lon = Decimal('-70.') + Decimal(self._rng.randint(50000, 70000)) / Decimal('100000')
        reviews = self._generate_mock_reviews(place_id, reviews_count)
        return {
            'name': nombre,
            'place_id': place_id,
            'id': place_id,
            'formattedAddress': f'{self._rng.randint(50, 9999)} Calle Demo, {comuna}, Chile',
            'rating': rating,
            'user_ratings_total': reviews_count,
            'types': ['restaurant', 'food', 'point_of_interest', 'establishment'],
            'reviews': reviews,
            'geometry': {
                'location': {'lat': float(lat), 'lng': float(lon)},
            },
            'location': {'latLng': {'latitude': float(lat), 'longitude': float(lon)}},
            'addressComponents': [
                {'types': ['locality'], 'shortText': comuna, 'text': comuna},
                {'types': ['country'], 'shortText': 'CL', 'text': 'Chile'},
            ],
        }

    def _generate_name_from_place(self, place_id: str) -> str:
        options = ['Café', 'Restaurant', 'Bistrô', 'Pastelería', 'Deli', 'Pub', 'Food & Co', 'La Casona']
        idx = int(hashlib.sha1(place_id.encode()).hexdigest()[:6], 16) % len(options)
        suf = self.NOMBRES_LOCALES_SUFIJOS[(idx + 1) % len(self.NOMBRES_LOCALES_SUFIJOS)]
        return f'{options[idx]} {suf}'

    def _generate_mock_reviews(self, place_id: str, total_google_reviews: int) -> List[Dict[str, Any]]:
        self._rng.seed(int(hashlib.sha1(('r-' + place_id).encode('utf-8')).hexdigest()[:8], 16) % (2**32))
        num_reviews = min(max(5, min(int(total_google_reviews * 0.08) + self._rng.randint(2, 5), 20)), 20)
        dist = [5] * 60 + [4] * 25 + [3] * 8 + [2] * 5 + [1] * 2
        reviews = []
        for i in range(num_reviews):
            author = self._rng.choice(self.NOMBRES_AUTORES)
            rating = self._rng.choice(dist)
            text_pool = self.COMENTARIOS_POOL.get(rating, [])
            text = self._rng.choice(text_pool) if text_pool else ''
            dias = self._rng.randint(0, 210)
            fecha = self.MOCK_BASE_DATETIME - timedelta(days=dias, hours=self._rng.randint(0, 23), minutes=self._rng.randint(0, 59))
            author_photo_hash = hashlib.sha1(author.encode()).hexdigest()[:8]
            reviews.append({
                'author_name': author,
                'author_url': f'https://maps.google.com/maps/contrib/{self._rng.randint(10**15, 10**17 - 1)}',
                'profile_photo_url': f'https://i.pravatar.cc/120?img={(i % 70) + 1}&u={author_photo_hash}',
                'language': 'es',
                'original_language': 'es',
                'rating': rating,
                'relative_time_description': f'hace {dias} días',
                'text': text,
                'time': int(fecha.timestamp()),
                'translated': False,
            })
        reviews.sort(key=lambda r: r['time'], reverse=True)
        return reviews


def get_google_places_client() -> GooglePlacesClient:
    if settings.USE_MOCK_GOOGLE_PLACES:
        return MockGooglePlacesClient()
    return GooglePlacesClient()

import re
import unicodedata
from typing import Any, Dict, List, Optional, Tuple

from apps.encuestas.models import EmocionCSATChoices, MotivoEvaluacionChoices
from apps.reputation.services import AnalizadorSentimientoSimple


def _norm(texto: Optional[str]) -> str:
    """Normaliza a minúsculas sin tildes para coincidencias robustas en español."""
    if not texto:
        return ''
    nfkd = unicodedata.normalize('NFKD', str(texto).lower())
    return ''.join(c for c in nfkd if not unicodedata.combining(c))


# Mapeo explícito desde las 4 casillas del formulario QR hacia las dimensiones canónicas del rubro
MOTIVO_QR_A_DIMENSION: Dict[str, str] = {
    MotivoEvaluacionChoices.SERVICIO_CLIENTE: 'ATENCION',
    MotivoEvaluacionChoices.CALIDAD_PRODUCTOS: 'PRODUCTO',
    MotivoEvaluacionChoices.CALIDAD_PRECIO: 'PRODUCTO',
    MotivoEvaluacionChoices.AMBIENTE: 'ESPACIO',
}

MOTIVO_QR_ATRIBUTO_BASE: Dict[str, str] = {
    MotivoEvaluacionChoices.SERVICIO_CLIENTE: 'Servicio al cliente',
    MotivoEvaluacionChoices.CALIDAD_PRODUCTOS: 'Calidad de productos',
    MotivoEvaluacionChoices.CALIDAD_PRECIO: 'Relación calidad-precio',
    MotivoEvaluacionChoices.AMBIENTE: 'Ambiente del local',
}

ORDEN_DIMENSIONES = ('PRODUCTO', 'ATENCION', 'LIMPIEZA', 'ESPACIO')

DIMENSIONES_BASE: Dict[str, Dict[str, Any]] = {
    'PRODUCTO': {
        'key': 'PRODUCTO',
        'nombre': 'Calidad de Producto / Servicio',
        'icono': 'fa-mug-hot',
        'color': 'amber',
        'keywords': [
            'producto', 'calidad', 'precio', 'valor', 'caro', 'cara', 'barato', 'economico',
            'variedad', 'stock', 'disponible', 'resultado', 'trabajo', 'servicio tecnico',
            'comida', 'bebida', 'cafe', 'plato', 'sabor', 'rico', 'delicioso', 'fresco',
            'frio', 'desabrido', 'porcion', 'cantidad', 'carta', 'menu', 'presentacion',
            'tratamiento', 'corte', 'clase', 'equipo', 'maquina', 'entrega', 'pedido',
        ],
    },
    'ATENCION': {
        'key': 'ATENCION',
        'nombre': 'Atención al Cliente',
        'icono': 'fa-user-tie',
        'color': 'cbblue',
        'keywords': [
            'atencion', 'personal', 'trato', 'amable', 'amabilidad', 'cordial', 'simpatico',
            'rapido', 'rapidez', 'velocidad', 'espera', 'demora', 'demoro', 'lento', 'fila',
            'caja', 'pago', 'cuenta', 'horario', 'empleado', 'vendedor', 'mesero', 'mesera',
            'garzon', 'mozo', 'barista', 'recepcion', 'asesor', 'profesional', 'grosero',
            'pesima atencion', 'mala atencion', 'mal atendido', 'atendieron', 'atender',
        ],
    },
    'LIMPIEZA': {
        'key': 'LIMPIEZA',
        'nombre': 'Limpieza e Higiene',
        'icono': 'fa-soap',
        'color': 'emerald',
        'keywords': [
            'limpio', 'limpia', 'limpieza', 'aseo', 'higiene', 'higienico', 'bano', 'banos',
            'sanitario', 'aseado', 'sucio', 'sucia', 'suciedad', 'basura', 'mancha', 'olor',
            'mal olor', 'desinfectado', 'impecable', 'polvo', 'piso', 'vajilla', 'utensilios',
        ],
    },
    'ESPACIO': {
        'key': 'ESPACIO',
        'nombre': 'Espacio y Ambiente',
        'icono': 'fa-couch',
        'color': 'purple',
        'keywords': [
            'ambiente', 'espacio', 'lugar', 'instalaciones', 'musica', 'ruido', 'ruidoso',
            'tranquilo', 'decoracion', 'iluminacion', 'luz', 'temperatura', 'calor', 'aire',
            'climatizacion', 'acogedor', 'comodo', 'incomodo', 'mobiliario', 'mesa', 'silla',
            'asiento', 'estacionamiento', 'ubicacion', 'acceso', 'terraza', 'local bonito',
        ],
    },
}

PALABRAS_NEGATIVAS_CLAUSULA = (
    'malo', 'mala', 'mal ', 'pesimo', 'pesima', 'horrible', 'terrible', 'sucio', 'sucia',
    'lento', 'lenta', 'demora', 'demoro', 'frio', 'fria', 'caro', 'cara', 'ruidoso',
    'incomodo', 'grosero', 'grosera', 'desabrido', 'falta', 'deficiente', 'pobre',
    'desorden', 'hediondo', 'mal olor', 'no me gusto', 'nunca mas', 'decepcion',
)
PALABRAS_POSITIVAS_CLAUSULA = (
    'bueno', 'buena', 'buen ', 'excelente', 'genial', 'rico', 'rica', 'delicioso',
    'limpio', 'limpia', 'impecable', 'amable', 'cordial', 'rapido', 'rapida', 'acogedor',
    'comodo', 'bonito', 'lindo', 'agradable', 'espectacular', 'recomiendo', '10/10',
    'muy bien', 'felicitaciones', 'encanto', 'maravilloso',
)

SEPARADOR_CLAUSULAS_RE = re.compile(
    r'\b(?:pero|sin embargo|aunque|salvo|excepto|eso si|por otro lado)\b|[.;!\n]+',
    re.IGNORECASE,
)


class AnalizadorCategoriasQR:
    """
    Motor unificado para clasificar respuestas QR (y consolidarlas con reseñas Google)
    según las dimensiones y atributos reales del rubro del negocio.
    """

    @classmethod
    def construir_config_rubro(cls, rubro: Any = None) -> Dict[str, Any]:
        """
        Construye en 1 consulta el mapa de dimensiones, etiquetas y atributos/sinónimos
        para el rubro del negocio, con fallback limpio para los 37 rubros del catálogo.
        """
        rubro_nombre = getattr(rubro, 'nombre', None) or 'General'
        tipo_oferta = getattr(rubro, 'tipo_oferta', 'MIXTO') or 'MIXTO'
        tipo_canal = getattr(rubro, 'tipo_canal', 'LOCAL_FISICO') or 'LOCAL_FISICO'

        dims: Dict[str, Dict[str, Any]] = {}
        for key in ORDEN_DIMENSIONES:
            base = DIMENSIONES_BASE[key]
            nombre_default = base['nombre']
            if key == 'PRODUCTO' and tipo_oferta == 'SERVICIO':
                nombre_default = 'Calidad del Servicio'
            elif key == 'ESPACIO' and tipo_canal == 'RUBRO_ONLINE':
                nombre_default = 'Experiencia Digital / Plataforma'
            dims[key] = {
                'key': key,
                'nombre': base['nombre'],
                'nombre_rubro': nombre_default,
                'descripcion': '',
                'icono': base['icono'],
                'color': base['color'],
                'keywords_norm': [_norm(kw) for kw in base['keywords']],
                'atributos': [],  # List[Tuple[nombre_original, List[kw_norm]]]
                'atributos_ejemplos': [],
            }

        if rubro is not None and hasattr(rubro, 'dimensiones'):
            for rd in rubro.dimensiones.prefetch_related('atributos').all():
                target_key = rd.tipo if rd.tipo in dims else 'PRODUCTO'
                d_entry = dims[target_key]
                if rd.tipo in dims and rd.nombre:
                    d_entry['nombre_rubro'] = rd.nombre
                if rd.descripcion:
                    d_entry['descripcion'] = rd.descripcion
                for attr in rd.atributos.all():
                    attr_kws = [_norm(attr.nombre)]
                    if isinstance(attr.sinonimos, list):
                        attr_kws.extend(_norm(s) for s in attr.sinonimos if s)
                    attr_kws = [k for k in attr_kws if len(k) >= 3]
                    d_entry['atributos'].append((attr.nombre, attr_kws))
                    d_entry['keywords_norm'].extend(attr_kws)
                    if len(d_entry['atributos_ejemplos']) < 5:
                        d_entry['atributos_ejemplos'].append(attr.nombre)

        for key, d_entry in dims.items():
            d_entry['keywords_norm'] = list(dict.fromkeys(k for k in d_entry['keywords_norm'] if k))
            if not d_entry['atributos_ejemplos']:
                ejemplos_fallback = {
                    'PRODUCTO': ['Calidad general', 'Relación calidad-precio', 'Variedad y presentación'],
                    'ATENCION': ['Amabilidad del personal', 'Rapidez en atención', 'Resolución de dudas'],
                    'LIMPIEZA': ['Limpieza de instalaciones', 'Higiene de baños', 'Orden general'],
                    'ESPACIO': ['Comodidad y ambiente', 'Música e iluminación', 'Climatización'],
                }
                d_entry['atributos_ejemplos'] = ejemplos_fallback[key]

        return {
            'rubro_id': getattr(rubro, 'id', None),
            'rubro_nombre': rubro_nombre,
            'dimensiones': dims,
        }

    @classmethod
    def _polaridad_desde_puntajes(
        cls,
        nps_puntaje: Optional[int],
        csat_puntaje: Optional[int],
        csat_emocion: Optional[str],
    ) -> str:
        """Determina POSITIVO / NEUTRO / NEGATIVO desde CSAT y NPS de la respuesta QR."""
        if csat_puntaje is not None:
            if csat_puntaje >= 7:
                return 'POSITIVO'
            if csat_puntaje <= 4:
                return 'NEGATIVO'
            return 'NEUTRO'
        if csat_emocion:
            if csat_emocion in (EmocionCSATChoices.MUY_FELIZ, EmocionCSATChoices.FELIZ):
                return 'POSITIVO'
            if csat_emocion in (EmocionCSATChoices.INSATISFECHO, EmocionCSATChoices.MUY_INSATISFECHO):
                return 'NEGATIVO'
            if csat_emocion == EmocionCSATChoices.NEUTRAL:
                return 'NEUTRO'
        if nps_puntaje is not None:
            if nps_puntaje >= 9:
                return 'POSITIVO'
            if nps_puntaje <= 6:
                return 'NEGATIVO'
            return 'NEUTRO'
        return 'NEUTRO'

    @classmethod
    def _polaridad_clausula(cls, clausula_raw: str, polaridad_default: str) -> str:
        """Evalúa la polaridad específica de un fragmento/oración para soportar comentarios mixtos."""
        sent_dicc, _ = AnalizadorSentimientoSimple.analizar(clausula_raw)
        if sent_dicc in ('POSITIVO', 'NEGATIVO'):
            return sent_dicc
        c_norm = _norm(clausula_raw)
        tiene_neg = any(w in c_norm for w in PALABRAS_NEGATIVAS_CLAUSULA)
        tiene_pos = any(w in c_norm for w in PALABRAS_POSITIVAS_CLAUSULA)
        if tiene_neg and not tiene_pos:
            return 'NEGATIVO'
        if tiene_pos and not tiene_neg:
            return 'POSITIVO'
        return polaridad_default

    @classmethod
    def detectar_dimensiones_en_texto(
        cls,
        texto: Optional[str],
        rubro_cfg: Dict[str, Any],
        polaridad_base: str = 'NEUTRO',
    ) -> Tuple[Dict[str, str], List[str]]:
        """
        Analiza un texto por cláusulas y retorna:
        - dict {dimension_key: polaridad_en_esa_dimension}
        - lista de atributos del rubro detectados
        """
        if not texto or not str(texto).strip():
            return {}, []

        dims_cfg = rubro_cfg['dimensiones']
        dim_polaridad: Dict[str, str] = {}
        atributos_detectados: List[str] = []

        clausulas = [c.strip() for c in SEPARADOR_CLAUSULAS_RE.split(str(texto)) if c and c.strip()]
        if not clausulas:
            clausulas = [str(texto).strip()]

        for cl in clausulas:
            cl_norm = _norm(cl)
            if not cl_norm:
                continue
            pol_cl = cls._polaridad_clausula(cl, polaridad_base)
            for dim_key, d_info in dims_cfg.items():
                matched_this_clause = False
                for attr_nombre, attr_kws in d_info['atributos']:
                    if any(kw in cl_norm for kw in attr_kws):
                        matched_this_clause = True
                        if attr_nombre not in atributos_detectados:
                            atributos_detectados.append(attr_nombre)
                if not matched_this_clause and any(kw in cl_norm for kw in d_info['keywords_norm']):
                    matched_this_clause = True

                if matched_this_clause:
                    # Si ya había una mención previa en otra cláusula, prioriza hallazgo negativo para alertas/mejora
                    prev = dim_polaridad.get(dim_key)
                    if prev != 'NEGATIVO':
                        dim_polaridad[dim_key] = pol_cl

        return dim_polaridad, atributos_detectados

    @classmethod
    def analizar_respuesta(
        cls,
        respuesta: Any,
        rubro_cfg: Optional[Dict[str, Any]] = None,
        usar_cache_metadata: bool = True,
    ) -> Dict[str, Any]:
        """
        Clasifica una RespuestaEncuesta combinando:
        1) Casilla motivo_evaluacion mapeada internamente a las dimensiones del rubro
        2) Comentario libre + atributos/sinónimos del rubro + sentimiento por cláusula
        3) Preguntas adicionales personalizadas (respuestas_custom en metadata)
        """
        meta = respuesta.metadata if isinstance(getattr(respuesta, 'metadata', None), dict) else {}
        if rubro_cfg is None:
            local = getattr(respuesta, 'local', None)
            negocio = getattr(local, 'negocio', None) if local else None
            rubro = getattr(negocio, 'rubro', None) if negocio else None
            rubro_cfg = cls.construir_config_rubro(rubro)

        if usar_cache_metadata and isinstance(meta.get('analisis_categorias'), dict):
            cached = meta['analisis_categorias']
            if cached.get('version') == 1 and cached.get('rubro_id') == rubro_cfg.get('rubro_id'):
                return cached

        dims_cfg = rubro_cfg['dimensiones']
        polaridad_puntaje = cls._polaridad_desde_puntajes(
            getattr(respuesta, 'nps_puntaje', None),
            getattr(respuesta, 'csat_puntaje', None),
            getattr(respuesta, 'csat_emocion', None),
        )

        comentario = getattr(respuesta, 'comentario', None) or ''
        sent_texto, score_sent = AnalizadorSentimientoSimple.analizar(comentario)

        dim_polaridad: Dict[str, str] = {}
        atributos: List[str] = []

        # 1. Mapeo interno directo desde motivo_evaluacion (las 4 casillas del QR)
        motivo_key = getattr(respuesta, 'motivo_evaluacion', None) or ''
        motivo_dim = MOTIVO_QR_A_DIMENSION.get(motivo_key)
        if motivo_dim:
            dim_polaridad[motivo_dim] = polaridad_puntaje
            attr_motivo = MOTIVO_QR_ATRIBUTO_BASE.get(motivo_key)
            if attr_motivo:
                atributos.append(attr_motivo)

        # 2. Detección enriquecida sobre el comentario libre (soporta hallazgos mixtos en otras dimensiones)
        pol_base_texto = sent_texto if sent_texto in ('POSITIVO', 'NEGATIVO') else polaridad_puntaje
        dims_texto, attrs_texto = cls.detectar_dimensiones_en_texto(comentario, rubro_cfg, pol_base_texto)
        for d_key, d_pol in dims_texto.items():
            if d_key not in dim_polaridad or d_pol == 'NEGATIVO':
                dim_polaridad[d_key] = d_pol
        for a in attrs_texto:
            if a not in atributos:
                atributos.append(a)

        # 3. Evaluación de preguntas extra personalizadas (respuestas_custom)
        resp_custom = meta.get('respuestas_custom') if isinstance(meta.get('respuestas_custom'), dict) else {}
        for q_label, q_val in resp_custom.items():
            if q_val is None or str(q_val).strip() == '':
                continue
            q_pol = polaridad_puntaje
            texto_analizar = f"{q_label}"
            try:
                star_val = int(q_val)
                q_pol = 'POSITIVO' if star_val >= 4 else ('NEUTRO' if star_val == 3 else 'NEGATIVO')
            except (ValueError, TypeError):
                val_up = str(q_val).strip().upper()
                if val_up == 'SI':
                    q_pol = 'POSITIVO'
                elif val_up == 'NO':
                    q_pol = 'NEGATIVO'
                else:
                    texto_analizar = f"{q_label}. {q_val}"
                    q_pol = cls._polaridad_clausula(str(q_val), polaridad_puntaje)

            dims_q, attrs_q = cls.detectar_dimensiones_en_texto(texto_analizar, rubro_cfg, q_pol)
            for d_key, d_pol in dims_q.items():
                if d_key not in dim_polaridad or d_pol == 'NEGATIVO':
                    dim_polaridad[d_key] = q_pol if texto_analizar == f"{q_label}" else d_pol
            for a in attrs_q:
                if a not in atributos:
                    atributos.append(a)

        dimensiones_keys = [k for k in ORDEN_DIMENSIONES if k in dim_polaridad]
        dimensiones_labels = [dims_cfg[k]['nombre_rubro'] for k in dimensiones_keys]

        return {
            'version': 1,
            'rubro_id': rubro_cfg.get('rubro_id'),
            'rubro_nombre': rubro_cfg.get('rubro_nombre', 'General'),
            'motivo_key': motivo_key or None,
            'motivo_dimension': motivo_dim,
            'motivo_dimension_label': dims_cfg[motivo_dim]['nombre_rubro'] if motivo_dim else None,
            'dimensiones': dimensiones_keys,
            'dimensiones_labels': dimensiones_labels,
            'dimensiones_polaridad': {k: dim_polaridad[k] for k in dimensiones_keys},
            'atributos_detectados': atributos[:6],
            'sentimiento_texto': sent_texto,
            'score_sentimiento': float(score_sent) if score_sent is not None else None,
            'polaridad_global': polaridad_puntaje,
        }

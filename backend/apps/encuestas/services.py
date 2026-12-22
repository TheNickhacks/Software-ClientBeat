from typing import Any, Dict, List, Optional, Tuple

from apps.encuestas.models import EmocionCSATChoices, MotivoEvaluacionChoices

# Definición oficial y única de los motivos seleccionables en la encuesta QR
MOTIVOS_QR_ORDENADOS: List[Tuple[str, str, str, str]] = [
    (MotivoEvaluacionChoices.SERVICIO_CLIENTE, 'Servicio al cliente', 'fa-user-tie', 'blue'),
    (MotivoEvaluacionChoices.CALIDAD_PRODUCTOS, 'Calidad de productos', 'fa-gem', 'purple'),
    (MotivoEvaluacionChoices.CALIDAD_PRECIO, 'Relación calidad-precio', 'fa-scale-balanced', 'emerald'),
    (MotivoEvaluacionChoices.AMBIENTE, 'Ambiente', 'fa-couch', 'amber'),
]

MOTIVOS_QR_MAP: Dict[str, Dict[str, str]] = {
    key: {'key': key, 'label': label, 'icon': icon, 'color': color}
    for key, label, icon, color in MOTIVOS_QR_ORDENADOS
}

# Equivalencia determinista solo para respuestas antiguas que guardaron csat_emocion antes de existir csat_puntaje (0-10)
EMOCION_LEGACY_A_PUNTAJE_10: Dict[str, int] = {
    EmocionCSATChoices.MUY_FELIZ: 10,
    EmocionCSATChoices.FELIZ: 8,
    EmocionCSATChoices.NEUTRAL: 5,
    EmocionCSATChoices.INSATISFECHO: 3,
    EmocionCSATChoices.MUY_INSATISFECHO: 1,
}

EMOCION_LABELS: Dict[str, str] = {
    EmocionCSATChoices.MUY_FELIZ: 'Muy Feliz',
    EmocionCSATChoices.FELIZ: 'Feliz',
    EmocionCSATChoices.NEUTRAL: 'Neutral',
    EmocionCSATChoices.INSATISFECHO: 'Insatisfecho',
    EmocionCSATChoices.MUY_INSATISFECHO: 'Muy Insatisfecho',
}


def sincronizar_emocion_desde_puntaje(csat_puntaje: Optional[int]) -> Optional[str]:
    """Deriva la categoría de emoción CSAT de forma determinista desde el puntaje 0-10."""
    if csat_puntaje is None:
        return None
    if csat_puntaje >= 9:
        return EmocionCSATChoices.MUY_FELIZ
    if csat_puntaje >= 7:
        return EmocionCSATChoices.FELIZ
    if csat_puntaje >= 5:
        return EmocionCSATChoices.NEUTRAL
    if csat_puntaje >= 3:
        return EmocionCSATChoices.INSATISFECHO
    return EmocionCSATChoices.MUY_INSATISFECHO


def clasificar_nps_puntaje(nps_puntaje: Optional[int]) -> Optional[str]:
    """Clasifica NPS 0-10 en Promotor (9-10), Pasivo (7-8) o Detractor (0-6)."""
    if nps_puntaje is None:
        return None
    if nps_puntaje >= 9:
        return 'Promotor'
    if nps_puntaje >= 7:
        return 'Pasivo'
    return 'Detractor'


def identificar_cliente_qr(respuesta: Any) -> Tuple[str, bool]:
    """
    Determina de forma unificada para Dashboard y Excel si la respuesta es Anónima o Identificada.
    Si es_anonima=True o no dejó nombre ni correo, se clasifica siempre como Anónimo.
    """
    if getattr(respuesta, 'es_anonima', False):
        return 'Anónimo', True
    meta = respuesta.metadata if isinstance(getattr(respuesta, 'metadata', None), dict) else {}
    nombre = (meta.get('nombre') or meta.get('autor') or meta.get('cliente') or '').strip()
    email = (getattr(respuesta, 'email_opcional', None) or '').strip()
    if not nombre and email:
        nombre = email.split('@')[0]
    if not nombre:
        return 'Anónimo', True
    return nombre, False


def clasificar_respuesta_qr(respuesta: Any) -> Dict[str, Any]:
    """
    Fuente ÚNICA de verdad para clasificar cualquier RespuestaEncuesta (nueva o antigua),
    basada exclusivamente en los campos respondidos por la persona en la encuesta QR.
    No inventa categorías ni atributos a partir de suposiciones sobre el texto.
    """
    nps_val = getattr(respuesta, 'nps_puntaje', None)
    nps_cat = clasificar_nps_puntaje(nps_val)

    csat_pts = getattr(respuesta, 'csat_puntaje', None)
    csat_emo = getattr(respuesta, 'csat_emocion', None) or None

    # Compatibilidad bidireccional entre respuestas nuevas (csat_puntaje 0-10) y antiguas (solo csat_emocion)
    if csat_pts is not None:
        csat_emo_efectiva = sincronizar_emocion_desde_puntaje(csat_pts)
        csat_pts_efectivo = int(csat_pts)
        csat_es_legacy = False
    elif csat_emo in EMOCION_LEGACY_A_PUNTAJE_10:
        csat_emo_efectiva = csat_emo
        csat_pts_efectivo = EMOCION_LEGACY_A_PUNTAJE_10[csat_emo]
        csat_es_legacy = True
    else:
        csat_emo_efectiva = None
        csat_pts_efectivo = None
        csat_es_legacy = False

    # Bucket de satisfacción CSAT (Satisfactorio / Pasivo / Insatisfecho)
    if csat_pts_efectivo is not None:
        if csat_pts_efectivo >= 7:
            csat_bucket = 'satisfactorio'
            polaridad = 'POSITIVO'
        elif csat_pts_efectivo >= 5:
            csat_bucket = 'pasivos'
            polaridad = 'NEUTRO'
        else:
            csat_bucket = 'insatisfechos'
            polaridad = 'NEGATIVO'
    elif nps_val is not None:
        # Solo si una encuesta antigua desactivó CSAT y únicamente preguntó NPS
        if nps_val >= 9:
            csat_bucket = 'satisfactorio'
            polaridad = 'POSITIVO'
        elif nps_val >= 7:
            csat_bucket = 'pasivos'
            polaridad = 'NEUTRO'
        else:
            csat_bucket = 'insatisfechos'
            polaridad = 'NEGATIVO'
    else:
        csat_bucket = None
        polaridad = None

    motivo_raw = (getattr(respuesta, 'motivo_evaluacion', None) or '').strip()
    motivo_info = MOTIVOS_QR_MAP.get(motivo_raw)
    motivo_key = motivo_info['key'] if motivo_info else None
    motivo_label = motivo_info['label'] if motivo_info else None

    nombre_cliente, es_anonimo = identificar_cliente_qr(respuesta)

    csat_grupo_map = {
        'satisfactorio': 'SATISFACTORIO',
        'pasivos': 'PASIVO',
        'insatisfechos': 'INSATISFECHO',
    }

    return {
        'nps_puntaje': nps_val,
        'nps_categoria': nps_cat or 'Sin dato',
        'csat_puntaje': csat_pts,
        'csat_puntaje_efectivo': csat_pts_efectivo,
        'csat_tiene_valor': csat_pts_efectivo is not None,
        'csat_es_legacy': csat_es_legacy,
        'csat_emocion': csat_emo_efectiva,
        'csat_emocion_label': EMOCION_LABELS.get(csat_emo_efectiva) if csat_emo_efectiva else None,
        'csat_bucket': csat_bucket,
        'csat_grupo': csat_grupo_map.get(csat_bucket),
        'polaridad': polaridad,
        'tiene_motivo': bool(motivo_key),
        'motivo_key': motivo_key,
        'motivo_label': motivo_label,
        'motivo_icon': motivo_info['icon'] if motivo_info else 'fa-tag',
        'motivo_color': motivo_info['color'] if motivo_info else 'slate',
        'nombre_cliente': nombre_cliente,
        'es_cliente_anonimo': es_anonimo,
    }


def consolidar_encuestas_qr(respuestas_iterable) -> Dict[str, Any]:
    """
    Calcula en una sola pasada todos los indicadores, promedios, distribuciones y motivos
    a partir de las respuestas reales filtradas.
    Excluye cualquier motivo con 0 respuestas ('solo lo evaluado').
    """
    respuestas = list(respuestas_iterable)
    total = len(respuestas)

    nps_vals: List[int] = []
    promotores = pasivos = detractores = 0

    csat_vals_10: List[int] = []
    muy_feliz = feliz = neutral = insatisfecho = muy_insatisfecho = 0

    motivos_acc: Dict[str, Dict[str, Any]] = {
        key: {
            'key': key,
            'label': label,
            'icon': icon,
            'color': color,
            'count': 0,
            'satisfactorio': 0,
            'pasivos': 0,
            'insatisfechos': 0,
            'pos': 0,
            'neu': 0,
            'neg': 0,
            'csat_sum': 0.0,
            'csat_n': 0,
            'nps_sum': 0.0,
            'nps_n': 0,
        }
        for key, label, icon, color in MOTIVOS_QR_ORDENADOS
    }
    sin_motivo_count = 0
    clasificadas: List[Any] = []

    for r in respuestas:
        info = clasificar_respuesta_qr(r)
        r.qr_info = info
        r.nombre_cliente = info['nombre_cliente']
        r.es_cliente_anonimo = info['es_cliente_anonimo']
        clasificadas.append(r)

        if info['nps_puntaje'] is not None:
            nv = int(info['nps_puntaje'])
            nps_vals.append(nv)
            if nv >= 9:
                promotores += 1
            elif nv >= 7:
                pasivos += 1
            else:
                detractores += 1

        if info['csat_emocion'] is not None:
            emo = info['csat_emocion']
            if emo == EmocionCSATChoices.MUY_FELIZ:
                muy_feliz += 1
            elif emo == EmocionCSATChoices.FELIZ:
                feliz += 1
            elif emo == EmocionCSATChoices.NEUTRAL:
                neutral += 1
            elif emo == EmocionCSATChoices.INSATISFECHO:
                insatisfecho += 1
            elif emo == EmocionCSATChoices.MUY_INSATISFECHO:
                muy_insatisfecho += 1

        if info['csat_puntaje_efectivo'] is not None:
            csat_vals_10.append(info['csat_puntaje_efectivo'])

        m_key = info['motivo_key']
        if m_key and m_key in motivos_acc:
            m_entry = motivos_acc[m_key]
            m_entry['count'] += 1
            bucket = info['csat_bucket']
            if bucket == 'satisfactorio':
                m_entry['satisfactorio'] += 1
                m_entry['pos'] += 1
            elif bucket == 'insatisfechos':
                m_entry['insatisfechos'] += 1
                m_entry['neg'] += 1
            elif bucket == 'pasivos':
                m_entry['pasivos'] += 1
                m_entry['neu'] += 1

            if info['csat_puntaje_efectivo'] is not None:
                m_entry['csat_sum'] += info['csat_puntaje_efectivo']
                m_entry['csat_n'] += 1
            if info['nps_puntaje'] is not None:
                m_entry['nps_sum'] += int(info['nps_puntaje'])
                m_entry['nps_n'] += 1
        else:
            sin_motivo_count += 1

    total_nps = len(nps_vals)
    promedio_nps = round(sum(nps_vals) / total_nps, 1) if total_nps > 0 else None
    nps_score = round(100.0 * (promotores - detractores) / total_nps) if total_nps > 0 else None
    nps_score_exact = round(100.0 * (promotores - detractores) / total_nps, 1) if total_nps > 0 else None

    if nps_score is None:
        nps_badge = 'Sin evaluaciones'
        nps_color = 'slate'
    elif nps_score >= 50:
        nps_badge = 'Excelente'
        nps_color = 'emerald'
    elif nps_score >= 0:
        nps_badge = 'Bueno'
        nps_color = 'amber'
    else:
        nps_badge = 'Crítico'
        nps_color = 'rose'

    csat_total = muy_feliz + feliz + neutral + insatisfecho + muy_insatisfecho
    csat_satisfechos = muy_feliz + feliz
    csat_insatisfechos = insatisfecho + muy_insatisfecho
    csat_pct = round(100.0 * csat_satisfechos / csat_total, 1) if csat_total > 0 else None
    csat_pct_int = round(csat_pct) if csat_pct is not None else None
    promedio_csat_10 = round(sum(csat_vals_10) / len(csat_vals_10), 1) if csat_vals_10 else None
    csat_escala_5 = round(promedio_csat_10 / 2.0, 2) if promedio_csat_10 is not None else None

    # Solo incluir motivos realmente evaluados (count > 0)
    total_con_motivo = sum(m['count'] for m in motivos_acc.values())
    motivos_evaluados: List[Dict[str, Any]] = []
    for key, _, _, _ in MOTIVOS_QR_ORDENADOS:
        m = motivos_acc[key]
        cnt = m['count']
        if cnt <= 0:
            continue
        pct_motivo = round(100.0 * cnt / total_con_motivo, 1) if total_con_motivo > 0 else 0.0
        pct_sat = round(100.0 * m['satisfactorio'] / cnt, 1)
        pct_pas = round(100.0 * m['pasivos'] / cnt, 1)
        pct_ins = round(100.0 * m['insatisfechos'] / cnt, 1)
        motivos_evaluados.append({
            'key': m['key'],
            'nombre': m['label'],
            'label': m['label'],
            'icono': m['icon'],
            'icon': m['icon'],
            'color': m['color'],
            'count': cnt,
            'total': cnt,
            'pct': pct_motivo,
            'satisfactorio': m['satisfactorio'],
            'pasivos': m['pasivos'],
            'insatisfechos': m['insatisfechos'],
            'pos': m['pos'],
            'neu': m['neu'],
            'neg': m['neg'],
            'pct_satisfactorio': pct_sat,
            'pct_pasivos': pct_pas,
            'pct_insatisfechos': pct_ins,
            'pct_pos': pct_sat,
            'pct_neg': pct_ins,
            'csat_promedio_10': round(m['csat_sum'] / m['csat_n'], 1) if m['csat_n'] > 0 else None,
            'nps_promedio_10': round(m['nps_sum'] / m['nps_n'], 1) if m['nps_n'] > 0 else None,
        })

    return {
        'tiene_datos': total > 0,
        'total': total,
        'respuestas_clasificadas': clasificadas,
        # NPS
        'tiene_nps': total_nps > 0,
        'total_nps': total_nps,
        'promedio_nps': promedio_nps,
        'nps_score': nps_score,
        'nps_score_exact': nps_score_exact,
        'nps_badge': nps_badge,
        'nps_color': nps_color,
        'promotores': promotores,
        'pasivos': pasivos,
        'detractores': detractores,
        'promotores_pct': round(100.0 * promotores / total_nps, 1) if total_nps > 0 else 0.0,
        'pasivos_pct': round(100.0 * pasivos / total_nps, 1) if total_nps > 0 else 0.0,
        'detractores_pct': round(100.0 * detractores / total_nps, 1) if total_nps > 0 else 0.0,
        # CSAT
        'tiene_csat': csat_total > 0,
        'csat_total': csat_total,
        'promedio_csat_10': promedio_csat_10,
        'csat_escala_5': csat_escala_5,
        'csat_satisfechos': csat_satisfechos,
        'csat_insatisfechos': csat_insatisfechos,
        'csat_pct': csat_pct,
        'csat_pct_int': csat_pct_int,
        'muy_feliz': muy_feliz,
        'feliz': feliz,
        'neutral': neutral,
        'insatisfecho': insatisfecho,
        'muy_insatisfecho': muy_insatisfecho,
        'muy_feliz_pct': round(100.0 * muy_feliz / csat_total, 1) if csat_total > 0 else 0.0,
        'feliz_pct': round(100.0 * feliz / csat_total, 1) if csat_total > 0 else 0.0,
        'neutral_pct': round(100.0 * neutral / csat_total, 1) if csat_total > 0 else 0.0,
        'insatisfecho_pct': round(100.0 * insatisfecho / csat_total, 1) if csat_total > 0 else 0.0,
        'muy_insatisfecho_pct': round(100.0 * muy_insatisfecho / csat_total, 1) if csat_total > 0 else 0.0,
        # Motivos evaluados (solo count > 0)
        'tiene_motivos': len(motivos_evaluados) > 0,
        'total_con_motivo': total_con_motivo,
        'sin_motivo_count': sin_motivo_count,
        'motivos_evaluados': motivos_evaluados,
    }

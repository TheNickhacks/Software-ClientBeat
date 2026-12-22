from types import SimpleNamespace
from django.conf import settings
from django.test import SimpleTestCase

from apps.encuestas.services import (
    clasificar_respuesta_qr,
    consolidar_encuestas_qr,
    sincronizar_emocion_desde_puntaje,
)
from apps.reputation.google_client import GoogleMapsUrlResolver


class EncuestasConsolidacionTests(SimpleTestCase):
    def _mock_respuesta(
        self,
        nps=10,
        csat_puntaje=10,
        csat_emocion='MUY_FELIZ',
        motivo='AMBIENTE',
        es_anonimo=True,
        nombre='',
        email='',
        comentario='',
        metadata=None,
    ):
        meta = dict(metadata or {})
        if nombre and 'nombre' not in meta:
            meta['nombre'] = nombre
        return SimpleNamespace(
            nps_puntaje=nps,
            csat_puntaje=csat_puntaje,
            csat_emocion=csat_emocion,
            motivo_evaluacion=motivo,
            es_anonima=es_anonimo,
            email_opcional=email,
            comentario=comentario,
            metadata=meta,
        )

    def test_solo_motivos_evaluados_aparecen_y_coinciden_con_listado(self):
        respuestas = [
            self._mock_respuesta(nps=10, csat_puntaje=10, motivo='AMBIENTE'),
            self._mock_respuesta(nps=9, csat_puntaje=9, motivo='CALIDAD_PRECIO'),
            self._mock_respuesta(nps=3, csat_puntaje=4, motivo='CALIDAD_PRODUCTOS'),
            self._mock_respuesta(nps=3, csat_puntaje=4, motivo='CALIDAD_PRODUCTOS'),
            self._mock_respuesta(nps=3, csat_puntaje=4, motivo='CALIDAD_PRODUCTOS'),
        ]
        res = consolidar_encuestas_qr(respuestas)
        self.assertTrue(res['tiene_datos'])
        self.assertEqual(res['total'], 5)
        self.assertEqual(res['nps_score'], -20)
        self.assertEqual(res['promedio_nps'], 5.6)
        self.assertEqual(res['csat_pct'], 40.0)
        self.assertEqual(res['promedio_csat_10'], 6.2)

        # 'Servicio al cliente' tiene 0 respuestas -> no debe aparecer
        keys_mostrados = [m['key'] for m in res['motivos_evaluados']]
        self.assertNotIn('SERVICIO_CLIENTE', keys_mostrados)
        self.assertEqual(keys_mostrados, ['CALIDAD_PRODUCTOS', 'CALIDAD_PRECIO', 'AMBIENTE'])

        # Conteo superior vs listado inferior clasificado debe coincidir 1 a 1
        conteo_superior = {m['label']: m['count'] for m in res['motivos_evaluados']}
        conteo_listado = {}
        for r in res['respuestas_clasificadas']:
            lbl = r.qr_info['motivo_label']
            conteo_listado[lbl] = conteo_listado.get(lbl, 0) + 1
        self.assertEqual(conteo_superior, conteo_listado)

    def test_respuesta_antigua_sin_puntaje_ignora_metadata_obsoleta(self):
        legacy = self._mock_respuesta(
            nps=8,
            csat_puntaje=None,
            csat_emocion='FELIZ',
            motivo='SERVICIO_CLIENTE',
            es_anonimo=False,
            nombre='Ana',
            metadata={'analisis_categorias': {'dimensiones': ['AMBIENTE']}},
        )
        info = clasificar_respuesta_qr(legacy)
        self.assertEqual(info['motivo_key'], 'SERVICIO_CLIENTE')
        self.assertEqual(info['motivo_label'], 'Servicio al cliente')
        self.assertEqual(info['csat_puntaje_efectivo'], 8)
        self.assertEqual(info['csat_grupo'], 'SATISFACTORIO')
        self.assertEqual(info['nps_categoria'], 'Pasivo')
        self.assertEqual(info['nombre_cliente'], 'Ana')

    def test_estado_vacio_sin_evaluaciones(self):
        res = consolidar_encuestas_qr([])
        self.assertFalse(res['tiene_datos'])
        self.assertIsNone(res['nps_score'])
        self.assertIsNone(res['csat_pct'])
        self.assertEqual(res['motivos_evaluados'], [])
        self.assertEqual(res['nps_badge'], 'Sin evaluaciones')

    def test_sincronizar_emocion_desde_puntaje(self):
        self.assertEqual(sincronizar_emocion_desde_puntaje(10), 'MUY_FELIZ')
        self.assertEqual(sincronizar_emocion_desde_puntaje(8), 'FELIZ')
        self.assertEqual(sincronizar_emocion_desde_puntaje(5), 'NEUTRAL')
        self.assertEqual(sincronizar_emocion_desde_puntaje(4), 'INSATISFECHO')
        self.assertEqual(sincronizar_emocion_desde_puntaje(1), 'MUY_INSATISFECHO')

    def test_google_places_mock_desactivado_y_extraccion_url(self):
        self.assertFalse(getattr(settings, 'USE_MOCK_GOOGLE_PLACES', True))
        parsed = GoogleMapsUrlResolver.parsear_componentes(
            'https://www.google.com/maps/place/Restaurante+Ejemplo/@-34.170,-70.740,17z/data=!3m1!4b1?place_id=ChIJN1t_tDeuEmsRUsoyG83frY4',
        )
        self.assertEqual(parsed['place_id'], 'ChIJN1t_tDeuEmsRUsoyG83frY4')

    def test_formulario_qr_no_incluye_campo_email_encuestado(self):
        from apps.encuestas.forms import RespuestaEncuestaPublicaForm
        form = RespuestaEncuestaPublicaForm()
        self.assertNotIn('email_opcional', form.fields)
        self.assertNotIn('es_anonima', form.fields)

    def test_validacion_enlaces_google_maps_duenos(self):
        # Enlaces cortos maps.app.goo.gl, g.page y enlaces largos google.com/maps
        for link in (
            'https://maps.app.goo.gl/AbCdEf12345',
            'https://g.page/r/CQ123456789/review',
            'https://www.google.com/maps/place/Mi+Local/@-34.17,-70.74,17z',
        ):
            validado = GoogleMapsUrlResolver.validar_url_google(link)
            self.assertTrue(validado.startswith('https://'))

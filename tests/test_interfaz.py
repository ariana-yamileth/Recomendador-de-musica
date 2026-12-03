"""Comprobaciones rápidas de index.html (la prueba completa en un DOM real es tests/test_interfaz_e2e.py)."""
import re

from tests.conftest import RAIZ

HTML = (RAIZ / "app/static/index.html").read_text(encoding="utf-8")


def test_no_depende_de_servicios_externos():
    assert not re.search(r'(?:src|href)="https?://', HTML)
    assert "fonts.googleapis" not in HTML


def test_la_explicacion_del_recomendador_refleja_el_codigo_actual():
    assert "calificación ≥ 4" in HTML
    assert "(resumen antes del lookup)" in HTML      # genero_por_ciudad agrupa antes del $lookup


def test_la_interfaz_consume_todos_los_endpoints_de_lectura_y_escritura_utiles():
    usados = set(re.findall(r"/api/[a-z-]+", HTML))
    assert {"/api/reproducciones", "/api/artistas", "/api/generos", "/api/salud", "/api/canciones",
            "/api/recomendaciones", "/api/tambien-escucharon", "/api/artistas-relacionados",
            "/api/genero-por-ciudad", "/api/top-canciones", "/api/usuarios", "/api/demo-validacion"} <= usados


def test_el_html_generado_no_lleva_javascript_en_atributos_de_las_tablas():
    """Las acciones de las tablas usan data-* y un solo listener (delegación), no onclick con datos."""
    plantillas = re.findall(r"data-accion=", HTML)
    assert len(plantillas) >= 6
    assert not re.search(r"onclick=\"(?:editar|borrar|escuchar|verTambien)", HTML)


def test_accesibilidad_basica_en_el_marcado():
    assert 'class="saltar" href="#contenido"' in HTML and 'role="status"' in HTML
    assert 'aria-live="polite"' in HTML and "role=\"tab\"" in HTML and "tabpanel" in HTML
    assert "prefers-reduced-motion" in HTML

"""Actividad 6 (P4): pruebas de caracterización del historial.

Fijan el comportamiento observable de la API ANTES de la reingeniería, para comprobar
después que la refactorización no lo cambia. Complementan las pruebas de HU-M03 y HU-M05
con lo que aquellas no fijaban: mensajes exactos, orden de las validaciones, estructura
completa de la respuesta, filtros vacíos, autenticación y el código compartido con el
detalle de una auditoría y con la exportación CSV.
"""
import pytest

from app.database import db
from tests.test_hu_m03_filtro_historial import crear_auditoria, nueva_cuenta

MSJ_TIENDA = "Tienda no encontrada."
MSJ_INVERTIDO = "La fecha inicial no puede ser posterior a la fecha final."


def msj_fecha(valor):
    return f"La fecha «{valor}» no es válida. Usa el formato AAAA-MM-DD."


@pytest.fixture
def tienda(cliente, sesion):
    """Tienda con tres auditorías en fechas conocidas (SEO 60, 70 y 80)."""
    tid = cliente.post("/api/tiendas", json={"nombre": "Caracterización", "url": "https://books.toscrape.com"},
                       headers=sesion).json()["id"]
    ids = [crear_auditoria(tid, f, seo=s) for f, s in
           [("2026-11-01 09:00:00", 60), ("2026-11-10 08:00:00", 70), ("2026-11-20 23:59:59", 80)]]
    return tid, ids


def get_historial(cliente, headers, tid, **params):
    return cliente.get(f"/api/tiendas/{tid}/auditorias", params=params, headers=headers)


# ------------------------------------------------------ estructura de la respuesta
def test_estructura_completa_de_la_respuesta(cliente, sesion, tienda):
    tid, ids = tienda
    d = get_historial(cliente, sesion, tid).json()
    assert list(d) == ["tienda", "auditorias", "total", "filtro"]
    assert d["tienda"]["id"] == tid and d["tienda"]["nombre"] == "Caracterización"
    assert d["total"] == 3
    assert d["filtro"] == {"desde": None, "hasta": None}
    primera = d["auditorias"][0]
    assert list(primera) == ["id", "codigo", "url", "fecha", "rendimiento", "seo", "lcp_s", "parcial", "variacion"]
    assert [a["id"] for a in d["auditorias"]] == list(reversed(ids))


def test_variacion_exacta_y_nula_en_la_mas_antigua(cliente, sesion, tienda):
    tid, ids = tienda
    auds = get_historial(cliente, sesion, tid).json()["auditorias"]
    codigos = {a["id"]: a["codigo"] for a in auds}
    assert auds[0]["variacion"] == {"codigo_anterior": codigos[ids[1]], "rendimiento": 0, "seo": 10}
    assert auds[1]["variacion"] == {"codigo_anterior": codigos[ids[0]], "rendimiento": 0, "seo": 10}
    assert auds[2]["variacion"] is None


def test_variacion_con_puntaje_ausente_queda_nula(cliente, sesion, tienda):
    tid, ids = tienda
    with db.sesion() as c:
        c.execute("UPDATE auditorias SET rendimiento = NULL WHERE id = ?", (ids[2],))
    v = get_historial(cliente, sesion, tid).json()["auditorias"][0]["variacion"]
    assert v["rendimiento"] is None and v["seo"] == 10


# ------------------------------------------------------------- filtros y errores
@pytest.mark.parametrize("vacio", ["", "   "])
def test_filtro_vacio_equivale_a_sin_limite(cliente, sesion, tienda, vacio):
    d = get_historial(cliente, sesion, tienda[0], desde=vacio, hasta=vacio).json()
    assert len(d["auditorias"]) == 3 and d["filtro"] == {"desde": None, "hasta": None}


def test_fecha_con_espacios_se_acepta(cliente, sesion, tienda):
    d = get_historial(cliente, sesion, tienda[0], desde=" 2026-11-10 ").json()
    assert d["filtro"]["desde"] == "2026-11-10" and len(d["auditorias"]) == 2


@pytest.mark.parametrize("valor", ["2026-11-31", "ayer"])
def test_mensaje_exacto_de_fecha_invalida(cliente, sesion, tienda, valor):
    r = get_historial(cliente, sesion, tienda[0], hasta=valor)
    assert (r.status_code, r.json()) == (422, {"detail": msj_fecha(valor)})


def test_mensaje_exacto_de_intervalo_invertido(cliente, sesion, tienda):
    r = get_historial(cliente, sesion, tienda[0], desde="2026-11-20", hasta="2026-11-01")
    assert (r.status_code, r.json()) == (422, {"detail": MSJ_INVERTIDO})


def test_primero_se_valida_la_tienda_y_despues_las_fechas(cliente, tienda):
    """Una cuenta ajena recibe 404 aunque además envíe fechas inválidas."""
    r = get_historial(cliente, nueva_cuenta(cliente), tienda[0], desde="ayer")
    assert (r.status_code, r.json()) == (404, {"detail": MSJ_TIENDA})


def test_tienda_inexistente(cliente, sesion):
    r = get_historial(cliente, sesion, 999999)
    assert (r.status_code, r.json()) == (404, {"detail": MSJ_TIENDA})


def test_sin_autenticacion_se_rechaza(cliente, tienda):
    assert cliente.get(f"/api/tiendas/{tienda[0]}/auditorias").status_code == 401


# --------------------------------------------- código compartido con otras rutas
def test_detalle_de_auditoria_conserva_su_variacion(cliente, sesion, tienda):
    tid, ids = tienda
    d = cliente.get(f"/api/auditorias/{ids[1]}", headers=sesion).json()
    anterior = cliente.get(f"/api/auditorias/{ids[0]}", headers=sesion).json()
    assert d["variacion"] == {"codigo_anterior": anterior["codigo"], "rendimiento": 0, "seo": 10}
    assert anterior["variacion"] is None


def test_csv_comparte_los_mensajes_de_validacion(cliente, sesion, tienda):
    url = "/api/exportar/auditorias.csv"
    r = cliente.get(url, params={"desde": "ayer"}, headers=sesion)
    assert (r.status_code, r.json()) == (422, {"detail": msj_fecha("ayer")})
    r = cliente.get(url, params={"desde": "2026-11-20", "hasta": "2026-11-01"}, headers=sesion)
    assert (r.status_code, r.json()) == (422, {"detail": MSJ_INVERTIDO})
    r = cliente.get(url, params={"tienda_id": tienda[0], "desde": "2026-11-10", "hasta": "2026-11-20"}, headers=sesion)
    assert r.status_code == 200 and len(r.content.decode("utf-8-sig").strip().splitlines()) == 3   # encabezado + 2

"""Actividad 6 (P5/P6): pruebas directas del servicio de historial extraído.

Usan repositorios simulados en memoria: no levantan la API ni la base de datos, lo que
era imposible mientras la lógica vivía dentro de la ruta HTTP.
"""
import ast
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Optional

import pytest

from app.services import historial_auditorias as mod
from app.services.historial_auditorias import (
    FiltroInvalido, IntervaloFechas, ServicioHistorial, TiendaNoEncontrada, calcular_variacion,
    interpretar_fecha, interpretar_intervalo,
)


@dataclass
class AuditoriaFalsa:
    id: int
    codigo: str
    fecha: str
    rendimiento: Optional[int]
    seo: Optional[int]

    def resumen(self):
        return {"id": self.id, "codigo": self.codigo, "fecha": self.fecha,
                "rendimiento": self.rendimiento, "seo": self.seo}


class TiendaFalsa:
    def __init__(self, id_):
        self.id = id_

    def a_dict(self):
        return {"id": self.id}


class TiendasFalsas:
    def __init__(self, propias):
        self.propias = propias          # {(usuario_id, tienda_id)}

    def obtener(self, usuario_id, tienda_id):
        return TiendaFalsa(tienda_id) if (usuario_id, tienda_id) in self.propias else None


class AuditoriasFalsas:
    def __init__(self, auditorias):
        self.auditorias = sorted(auditorias, key=lambda a: a.fecha, reverse=True)
        self.consultas = []

    def listar_por_tienda(self, tienda_id, desde: Optional[date] = None, hasta: Optional[date] = None):
        self.consultas.append((desde, hasta))
        return [a for a in self.auditorias
                if (desde is None or a.fecha[:10] >= desde.isoformat())
                and (hasta is None or a.fecha[:10] <= hasta.isoformat())]


@pytest.fixture
def servicio():
    auds = [AuditoriaFalsa(1, "AUD-1", "2026-11-01 09:00:00", 50, 60),
            AuditoriaFalsa(2, "AUD-2", "2026-11-10 08:00:00", 55, 70),
            AuditoriaFalsa(3, "AUD-3", "2026-11-20 23:59:59", None, 80)]
    return ServicioHistorial(TiendasFalsas({(7, 1)}), AuditoriasFalsas(auds))


# ----------------------------------------------------------------- fechas
def test_interpretar_fecha_valida_vacia_y_con_espacios():
    assert interpretar_fecha("2026-11-10") == date(2026, 11, 10)
    assert interpretar_fecha(" 2026-11-10 ") == date(2026, 11, 10)
    assert interpretar_fecha(None) is None and interpretar_fecha("  ") is None


@pytest.mark.parametrize("valor", ["2026-13-01", "20-11-2026", "ayer", "2026-11-31"])
def test_interpretar_fecha_invalida(valor):
    with pytest.raises(FiltroInvalido, match="AAAA-MM-DD"):
        interpretar_fecha(valor)


def test_intervalo_invertido_e_intervalo_valido():
    with pytest.raises(FiltroInvalido, match="posterior"):
        interpretar_intervalo("2026-11-20", "2026-11-01")
    i = interpretar_intervalo("2026-11-01", "2026-11-20")
    assert i.activo and i.a_dict() == {"desde": "2026-11-01", "hasta": "2026-11-20"}
    assert not IntervaloFechas().activo


# --------------------------------------------------------------- variación
def test_calcular_variacion():
    a, b = AuditoriaFalsa(2, "AUD-2", "", 55, 70), AuditoriaFalsa(1, "AUD-1", "", 50, 60)
    assert calcular_variacion(a, b) == {"codigo_anterior": "AUD-1", "rendimiento": 5, "seo": 10}
    assert calcular_variacion(a, None) is None
    assert calcular_variacion(AuditoriaFalsa(3, "", "", None, 80), a)["rendimiento"] is None


# ----------------------------------------------------------------- servicio
def test_consultar_sin_filtro(servicio):
    d = servicio.consultar(7, 1)
    assert [a["id"] for a in d["auditorias"]] == [3, 2, 1]
    assert d["total"] == 3 and d["filtro"] == {"desde": None, "hasta": None}
    assert servicio.auditorias.consultas == [(None, None)]      # sin filtro, una sola consulta


def test_consultar_con_limites_inclusivos_y_variacion_real(servicio):
    d = servicio.consultar(7, 1, desde="2026-11-20", hasta="2026-11-20")
    assert [a["id"] for a in d["auditorias"]] == [3]
    assert d["auditorias"][0]["variacion"]["seo"] == 10        # contra la del 10/nov, fuera del filtro
    assert d["total"] == 3


def test_consultar_sin_coincidencias(servicio):
    d = servicio.consultar(7, 1, desde="2026-10-01", hasta="2026-10-31")
    assert d["auditorias"] == [] and d["total"] == 3


def test_tienda_ajena_se_rechaza_antes_que_las_fechas(servicio):
    with pytest.raises(TiendaNoEncontrada, match="Tienda no encontrada."):
        servicio.consultar(99, 1, desde="ayer")
    assert servicio.auditorias.consultas == []                 # no consulta auditorías ajenas


# -------------------------------------------------------------- estructura
def test_el_servicio_no_depende_de_fastapi():
    arbol = ast.parse(Path(mod.__file__).read_text(encoding="utf-8"))
    modulos = {n.module for n in ast.walk(arbol) if isinstance(n, ast.ImportFrom)}
    modulos |= {a.name for n in ast.walk(arbol) if isinstance(n, ast.Import) for a in n.names}
    assert not any(m and (m.startswith("fastapi") or m.startswith("starlette")) for m in modulos)
    assert "HTTPException" not in Path(mod.__file__).read_text(encoding="utf-8")

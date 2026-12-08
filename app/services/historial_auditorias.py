"""Servicio de aplicación del historial de auditorías.

Reingeniería de la Actividad 6: la lógica que antes estaba dentro de la ruta HTTP
`historial` (app/api.py) se concentra aquí. Este módulo no depende de FastAPI:
recibe los repositorios como dependencias, devuelve datos y señala los problemas con
excepciones propias, que la capa HTTP traduce a respuestas 404 o 422.
"""
import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Optional

FECHA_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class ErrorHistorial(Exception):
    """Error de aplicación del historial; el mensaje se puede mostrar al usuario."""


class TiendaNoEncontrada(ErrorHistorial):
    def __init__(self):
        super().__init__("Tienda no encontrada.")


class FiltroInvalido(ErrorHistorial):
    pass


@dataclass(frozen=True)
class IntervaloFechas:
    desde: Optional[date] = None
    hasta: Optional[date] = None

    @property
    def activo(self) -> bool:
        return self.desde is not None or self.hasta is not None

    def a_dict(self) -> dict:
        return {"desde": self.desde.isoformat() if self.desde else None,
                "hasta": self.hasta.isoformat() if self.hasta else None}


def interpretar_fecha(valor: Optional[str]) -> Optional[date]:
    """Convierte un texto AAAA-MM-DD; vacío o ausente equivale a sin límite."""
    if valor is None or not valor.strip():
        return None
    valor = valor.strip()
    try:
        if not FECHA_RE.match(valor):
            raise ValueError
        return datetime.strptime(valor, "%Y-%m-%d").date()
    except ValueError:
        raise FiltroInvalido(f"La fecha «{valor}» no es válida. Usa el formato AAAA-MM-DD.") from None


def interpretar_intervalo(desde: Optional[str], hasta: Optional[str]) -> IntervaloFechas:
    """Interpreta ambos límites (inclusivos) y rechaza intervalos invertidos."""
    intervalo = IntervaloFechas(interpretar_fecha(desde), interpretar_fecha(hasta))
    if intervalo.desde and intervalo.hasta and intervalo.desde > intervalo.hasta:
        raise FiltroInvalido("La fecha inicial no puede ser posterior a la fecha final.")
    return intervalo


def calcular_variacion(actual, previa) -> Optional[dict]:
    """Diferencia de rendimiento y SEO contra la auditoría anterior; None si no hay anterior."""
    if not previa:
        return None

    def dif(x, y):
        return (x - y) if x is not None and y is not None else None

    return {"codigo_anterior": previa.codigo, "rendimiento": dif(actual.rendimiento, previa.rendimiento),
            "seo": dif(actual.seo, previa.seo)}


class ServicioHistorial:
    """Consulta y prepara el historial de una tienda del usuario."""

    def __init__(self, tiendas, auditorias):
        self.tiendas = tiendas
        self.auditorias = auditorias

    def consultar(self, usuario_id: int, tienda_id: int, desde: Optional[str] = None,
                  hasta: Optional[str] = None) -> dict:
        # Se conserva el orden original: primero la propiedad de la tienda, después las fechas.
        tienda = self.tiendas.obtener(usuario_id, tienda_id)
        if not tienda:
            raise TiendaNoEncontrada()
        intervalo = interpretar_intervalo(desde, hasta)

        # La variación se calcula sobre el historial completo, para que cada auditoría se compare
        # con su anterior real aunque esa quede fuera del filtro.
        completo = self.auditorias.listar_por_tienda(tienda_id)
        variaciones = {a.id: calcular_variacion(a, completo[i + 1] if i + 1 < len(completo) else None)
                       for i, a in enumerate(completo)}
        filtradas = (self.auditorias.listar_por_tienda(tienda_id, intervalo.desde, intervalo.hasta)
                     if intervalo.activo else completo)
        return {
            "tienda": tienda.a_dict(),
            "auditorias": [{**a.resumen(), "variacion": variaciones[a.id]} for a in filtradas],
            "total": len(completo),
            "filtro": intervalo.a_dict(),
        }

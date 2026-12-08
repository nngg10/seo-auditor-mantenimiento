# Reingeniería del procesamiento del historial (Actividad 6)

Técnica: reingeniería mediante refactorización (SWEBOK v3.0, cap. 5, sección 4.2).
Objetivo: separar la lógica de consulta y preparación del historial de la capa HTTP
sin cambiar el comportamiento observable de la API.

## Origen (antes)

La función de ruta `historial` en `app/api.py` (líneas 187-209 en `develop`, commit `747e442`) concentra:

| Responsabilidad | Dónde está |
|---|---|
| Recibir parámetros HTTP y autenticar | `historial()` en `app/api.py` |
| Comprobar que la tienda pertenece al usuario | `historial()` |
| Interpretar fechas `AAAA-MM-DD` | `_fecha_filtro()` en `app/api.py`, que lanza `HTTPException` |
| Rechazar intervalos invertidos | `historial()` y, duplicado, `exportar_csv()` |
| Calcular la variación contra la auditoría anterior real | `historial()` y `_variacion()`, que también usa `_detalle()` |
| Armar la respuesta | `historial()` |

Problemas estructurales: la lógica de aplicación depende de `HTTPException` (FastAPI), la validación
del intervalo está duplicada y la única forma de probar el historial es a través de la API.

## Destino (después)

```mermaid
flowchart LR
    subgraph HTTP["app/api.py (capa HTTP)"]
        R1["GET /api/tiendas/{id}/auditorias"]
        R2["GET /api/exportar/auditorias.csv"]
        R3["_detalle() de una auditoría"]
    end
    subgraph S["app/services/historial_auditorias.py (sin FastAPI)"]
        SH["ServicioHistorial.consultar()"]
        II["interpretar_intervalo()"]
        CV["calcular_variacion()"]
        E["TiendaNoEncontrada / FiltroInvalido"]
    end
    subgraph D["app/models.py (datos)"]
        TR["TiendaRepositorio"]
        AR["AuditoriaRepositorio"]
    end
    R1 -->|delega| SH
    R2 -->|valida fechas| II
    R3 -->|variación| CV
    SH --> II
    SH --> CV
    SH --> TR
    SH --> AR
    E -.->|la ruta traduce a 404 / 422| R1
```

### Contrato del servicio

- `ServicioHistorial(tiendas, auditorias)`: recibe los repositorios como dependencias explícitas.
- `consultar(usuario_id, tienda_id, desde=None, hasta=None) -> dict`: devuelve `tienda`, `auditorias`,
  `total` y `filtro` con la misma estructura que la API respondía antes.
- `interpretar_intervalo(desde, hasta) -> IntervaloFechas`: fechas opcionales e inclusivas; un texto vacío
  equivale a sin límite.
- `calcular_variacion(actual, previa) -> dict | None`: diferencia de rendimiento y SEO contra la anterior.
- Errores de aplicación: `TiendaNoEncontrada` (la ruta responde 404) y `FiltroInvalido` (la ruta responde 422),
  con los mismos mensajes que antes.

### Se conserva sin cambios

Rutas, parámetros, estructura de las respuestas, códigos y mensajes de error, orden de las validaciones
(primero la tienda y después las fechas), límites inclusivos, variación contra la anterior real,
autenticación y aislamiento entre cuentas.

### Fuera del alcance

Base de datos, interfaz, filtros nuevos, autenticación y proveedores externos.

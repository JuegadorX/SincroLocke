"""SOT (strength of team): un número al estilo ELO con lo fuerte que es un equipo, solo por sus estadísticas."""
import json, math, os

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "web", "generaciones.json"), encoding="utf8") as f:
    _G = json.load(f)
# Las formas que cambian las estadísticas. Mismo orden que en el juego: PS, Ataque, Defensa, Velocidad, At. Esp., Def. Esp.
_ROTOM = [50, 65, 107, 86, 105, 107]
_FORMAS = {(386, 1): [50, 180, 20, 150, 180, 20], (386, 2): [50, 70, 160, 90, 70, 160], (386, 3): [50, 95, 90, 180, 95, 90],
           (413, 1): [60, 79, 105, 36, 59, 85], (413, 2): [60, 69, 95, 36, 69, 95], **{(479, i): _ROTOM for i in range(1, 6)},
           (487, 1): [150, 120, 100, 90, 120, 100], (492, 1): [100, 103, 75, 127, 120, 75]}
SHEDINJA = 292


def estadisticas(m, gen):
    """Las seis de verdad, con su nivel, IV, EV y naturaleza. `gen`: de qué generación son las estadísticas base de su ROM."""
    base = _FORMAS.get((m["especie"], m["forma"])) or _G["cambios"].get(str(gen), {}).get("stats", {}).get(str(m["especie"])) or _G["stats"][m["especie"]]
    n, sube, baja = m["nivel"], m["naturaleza"] // 5 + 1, m["naturaleza"] % 5 + 1
    r = [(2 * b + iv + ev // 4) * n // 100 for b, iv, ev in zip(base, m["ivs"], m["evs"])]
    r = [1 if m["especie"] == SHEDINJA else r[0] + n + 10] + [x + 5 for x in r[1:]]
    if sube != baja:
        r[sube], r[baja] = r[sube] * 110 // 100, r[baja] * 90 // 100
    return r


def vivos(estado, muertos):
    """Los del equipo que pueden combatir: ni huevos ni muertos."""
    return [m for m in (estado or {}).get("equipo", []) if not m["huevo"] and m["uid"] not in muertos]


def sot(mons, gen):
    """Un equipo recién empezado ronda los 1000 puntos, y con el doble de estadísticas se tienen 241 más. Sin nadie vivo, None."""
    return round(800 * math.log10(sum(sum(estadisticas(m, gen)) for m in mons)) - 500) if mons else None

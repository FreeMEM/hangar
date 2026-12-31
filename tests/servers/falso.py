"""Servidor falso de la API de Hangar para los tests del Amiga: respuestas fijas en Latin-1.

python3 falso.py PUERTO [DIRECTORIO]: además sirve los ficheros de DIRECTORIO (los .lha de las pruebas).
"""
import http.server
import os
import sys
import urllib.parse
from pathlib import Path

PUERTO = int(sys.argv[1])
FICHEROS = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).parent / "ficheros"
B = f"http://127.0.0.1:{PUERTO}"
EXTRA_FICHA = ""

LISTA = ("LISTA\t2\t0\t50\n"
         "4050\tTuneFinder\t1.5\tcomm/misc\t88064\t2026-11-02\t0\tSearch and play online radio stations\n"
         "61412\tmodplayer\t\tmus/play\t75776\t\t0\tMOD Player 2.2\n")
FICHA = ("FICHA\nid\t4050\nfuente\taminet\nnombre\tTuneFinder\nversion\t1.5\ncajon\tcomm/misc\ntamano\t88064\n"
         "fecha\t2026-11-02\ncorto\tSearch and play online radio stations\nautor\tMarcin\n"
         "arquitectura\tm68k-amigaos >= 3.0\nrequiere\tTCP/IP stack\nweb\t\n"
         f"descarga\t{B}/comm/misc/TuneFinder.lha\n{EXTRA_FICHA}\n"
         "Short:        Search and play online radio stations\nAuthor: Marcin\n\nTexto del readme.\nFin.\n")


ESTADO_COMUNIDAD = {}

# El repositorio de punta a punta (tests/punta.py): paquetes .lha de verdad, hechos al arrancar, con su SHA-256 y sus
# fichas firmadas. A pide b, B pide c >= 1.0; T llega con un SHA-256 que no cuadra; K tiene Config y Assigns.
import hashlib as _hashlib
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import lha as _lha
def _paquete(nombre, ficheros):
    datos = b"".join(_lha.entry(n, d, 1700000000, True) for n, d in ficheros) + b"\0"
    return datos
PUNTA = {}
PUNTA_V2 = {}      # nombre en minúsculas -> la entrada del formato 2 (repositorio main)
def _punta(ident, nombre, version, ficheros, extra="", sha_malo=False, v2=""):
    d = _paquete(nombre, ficheros)
    sha = _hashlib.sha256(d).hexdigest()
    if sha_malo:
        sha = "0" * 64
    PUNTA[ident] = (nombre, version, d, sha, extra)
    # lo mismo en el formato 2: la única forma de instalar desde el 0.13.2
    PUNTA_V2[nombre.lower()] = (f"Name: {nombre.lower()}\nVersion: {version}\nRelease: 1\nId: 9{ident}\n"
                                f"Url: {B}/punta/{ident}.lha\nSize: {len(d)}\nSha256: {sha}\n{v2}")
_hunk = b"\0\0\x03\xf3" + b"programa " * 20
_punta("7001", "A", "1.0", [("A/A", _hunk + b"A"), ("A/A.info", b"icono A")], "requiere\tpkg:b\nnec\tpaquete\tb\t\t7002\n",
       v2="Requires: pkg:b\n")
_punta("7002", "B", "1.0", [("B/B", _hunk + b"B")], "requiere\tpkg:c >= 1.0\nnec\tpaquete\tc\t>= 1.0\t7003\n",
       v2="Requires: pkg:c >= 1.0\n")
_punta("7041", "Corto", "1.0", [("Corto/Corto", _hunk + b"Corto")])
_punta("7003", "C", "1.2", [("C/C", _hunk + b"C")])
_punta("7004", "T", "1.0", [("T/T", _hunk + b"T")], sha_malo=True)
_punta("7005", "K", "1.0", [("K/K", _hunk + b"K"), ("K/K.prefs", b"ajustes de fabrica")], "config\tK/K.prefs\nasigna\tKAS: K\n",
       v2="Config: K/K.prefs\nAssigns: KAS: K\n")
GRAFO = {
    "5001": ("A", "1.0", [("paquete", "b", "", 5002), ("paquete", "c", "", 5003)]),
    "5002": ("B", "1.0", [("paquete", "c", ">= 2.0", 5003)]),
    "5003": ("C", "2.1", []),
    "5004": ("D", "1.0", [("paquete", "e", "", 5005)]),
    "5005": ("E", "1.0", [("paquete", "d", "", 5004)]),
    "5006": ("F", "1.0", [("lib", "rara.library", "3", 0), ("sistema", "AmigaOS 4", "", 0)]),
}
# la clave de prueba de las firmas (en el cliente, clave_hangar y clave_hangar_id la cambian en el test)
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
CLAVE = Ed25519PrivateKey.from_private_bytes(bytes([3]) * 32)
CLAVE_ID = "prueba0000000000"


# El formato 2 (tests/test_api2.dash): respuestas firmadas con la etiqueta, el Nonce y la Query de la petición
import hashlib
from cryptography.hazmat.primitives import serialization as _ser
_PUB2 = CLAVE.public_key().public_bytes(_ser.Encoding.Raw, _ser.PublicFormat.Raw)
CLAVE2_ID = hashlib.sha256(_PUB2).hexdigest()[:16]
# El fichero keys (docs/FORMATO_PAQUETES.md, 5): firmado por la raíz de prueba (5); vale la clave de siempre (3) y la
# nueva (6); la 7 está y está anulada. "rot" responde con la 6 y "anulada" con la 7.
RAIZ = Ed25519PrivateKey.from_private_bytes(bytes([5]) * 32)
RAIZ_PUB = RAIZ.public_key().public_bytes(_ser.Encoding.Raw, _ser.PublicFormat.Raw).hex()
CLAVE_NUEVA = Ed25519PrivateKey.from_private_bytes(bytes([6]) * 32)
CLAVE_MALA = Ed25519PrivateKey.from_private_bytes(bytes([7]) * 32)


def _pub_id(k):
    pub = k.public_key().public_bytes(_ser.Encoding.Raw, _ser.PublicFormat.Raw)
    return pub.hex(), hashlib.sha256(pub).hexdigest()[:16]


def keys(repo):
    lineas = ["PKG-KEYS 2", f"Repository: {repo}", "Serial: 2", "Expires: 2036-01-01T00:00:00Z"]
    for k in (CLAVE, CLAVE_NUEVA, CLAVE_MALA):
        h, i = _pub_id(k)
        lineas.append(f"Key: response {i} {h}")
    lineas.append(f"Revoked: {_pub_id(CLAVE_MALA)[1]}")
    texto = ("\n".join(lineas) + "\n").encode()
    firma = RAIZ.sign(b"PKG-KEYS-2" + bytes([0]) + texto).hex()
    return texto, f"ed25519 {_pub_id(RAIZ)[1]} {firma}\n".encode()


REPO2 = {
    "aminet": {
        "tunefinder": "Name: tunefinder\nVersion: 1.6\nRelease: 1\nId: 11\nUrl: http://x/TuneFinder.lha\nSize: 100\n"
                      "Sha256: aa\nRequires: reqtools.library 38\nShort: Radio por internet, café\n",
        "reqtoolsusr": "Name: reqtoolsusr\nVersion: 38.1\nRelease: 1\nId: 12\nUrl: http://x/R.lha\nSize: 90\n"
                       "Sha256: bb\nProvides: reqtools.library 38\n",
    },
    "main": {"sintonia": "Name: sintonia\nVersion: 1.0\nEpoch: 1\nRelease: 2\nId: 21\nUrl: http://x/S.lha\nSize: 5\nSha256: cc\n"},
}

# El repositorio de punta a punta del formato 2 (tests/punta2.py): paquetes que solo se instalan con las respuestas 2.
# ident: (repo, nombre, versión, ficheros, campos de más). La ficha del API 1 dice pkg y repo.
PUNTA2 = {}
PUNTA2_NUEVA = {}      # lo que da "updates": uu 1.1
PUNTA2_VIEJAS = {}     # versiones de antes, que solo salen en "versions" (VUELVE, tests/punta11.py)


def _punta2(ident, repo, nombre, version, ficheros, extra="", nueva=False, antes="", vieja=False):
    d = _paquete(nombre, ficheros)
    sha = _hashlib.sha256(d).hexdigest()
    e = (f"Name: {nombre}\nVersion: {version}\nRelease: 1\nId: 9{ident}\n{antes}Url: {B}/punta2/{ident}.lha\nSize: {len(d)}\n"
         f"Sha256: {sha}\n{extra}")
    if nueva:
        PUNTA2_NUEVA[nombre] = (repo, e, d, ident)
    elif vieja:
        PUNTA2[ident] = (repo, nombre, version, d, e)
        PUNTA2_VIEJAS.setdefault(nombre, []).append(e)
    else:
        PUNTA2[ident] = (repo, nombre, version, d, e)
        REPO2.setdefault(repo, {})[nombre] = e


_punta2("8001", "main", "xprog", "1.0", [("X/X.020", b"hunk 020"), ("X/X.000", b"hunk 000")],
        "Requires: pkg:yy | pkg:ww\nRecommends: pkg:rr\nVariant: X/X = X/X.020; 68020\nVariant: X/X = X/X.000\n")
_punta2("8002", "aminet", "yy", "1.0", [("Y/Y", b"yy")])
_punta2("8003", "main", "ww", "1.0", [("W/W", b"ww")])
_punta2("8004", "main", "rr", "1.0", [("R/R", b"rr")])
_punta2("8005", "aminet", "foo12", "1.2", [("F12/F", b"f12")], "Author: Ana\nUploader: ana@example.org\n")
_punta2("8006", "aminet", "foo13", "1.3", [("F13/F", b"f13")],
        "Author: Ana\nUploader: ana@example.org\nReplaces: util/misc/foo12.lha\n")
_punta2("8007", "main", "malo", "1.0", [("M/M", b"malo")])
_punta2("8008", "main", "uu", "1.0", [("U/U", b"uu 1.0")])
_punta2("8009", "main", "uu", "1.1", [("U/U", b"uu 1.1")], nueva=True)
_punta2("8011", "main", "rot", "1.0", [("ROT/R", b"rot")])
_punta2("8012", "main", "anulada", "1.0", [("AN/A", b"an")])
_punta2("8013", "main", "gordo", "1.0", [("G/G", b"gordo")], "Installed-Size: 5000000\n")
# falta memoria (2026-12-05): gordor dice ocupar 2930 KB, y con MEMORIA=3000 no caben en RAM: dejando 1 MB libre
_punta2("8060", "main", "gordor", "1.0", [("GR/GR", b"gordor")], "Installed-Size: 3000000\n")
_punta2("8014", "main", "adiv", "1.0", [("ADIV/A", b"adiv")], "Declared: no\nRequires: pkg:noexiste\n")
_punta2("8067", "main", "pidecpu", "1.0", [("PC/A", b"cpu")], "Requires: 68060\n")   # OFRECE dice qué le falta a la máquina
_punta2("8010", "main", "zz", "1.0", [("U/U", b"zz pisa a uu")])
# con su guion de Installer declarado (como Trasfondo): desde el Shell con SI no se lanza (se quedaría esperando a que
# alguien conteste a su ventana; lo vio distro32, 2026-12-07)
_punta2("8061", "main", "conguion", "1.0", [("CG/CG", b"cg"), ("CG/Instalar", b'(welcome)\n(exit)\n')],
        "Install: installer CG/Instalar\n")
# ADOPTA (tests/punta9.py): lo puso en el disco otro instalador, a su manera: el programa en su sitio, el leeme en
# otro cajón, la librería en LIBS:, sus ajustes cambiados y sin el icono
_punta2("8062", "main", "adoptame", "1.0", [("AD/AD", b"programa ad"), ("AD/AD.info", b"icono ad"),
                                            ("AD/Docs/leeme", b"leeme de ad"),
                                            ("AD/Libs/adoptame.library", b"lib de adoptame"),
                                            ("AD/Prefs", b"ajustes de fabrica")], "Config: AD/Prefs\n")
# VUELVE (tests/punta11.py): la 1.1 es un cajón con su asignación y su arranque; la 1.0, sin nada de eso. Volver a
# la 1.0 la instala con su manifiesto, no con el de la 1.1 (con Trasfondo 2.11.6 a 2.11.5, 2026-12-08)
_punta2("8064", "main", "vv", "1.1", [("VV/VV", b"vv 1.1"), ("VV/Arrancar", b"echo vv")],
        "Install: drawer VV\nAssigns: VVDIR: VV\nStartup: Run >NIL: Execute VVDIR:Arrancar\n")
_punta2("8065", "main", "vv", "1.0", [("VV/VV", b"vv 1.0")], "Install: drawer VV\n", vieja=True)
# Remove (tests/punta12.py, petición 16): al quitar qq se ejecuta su Quitar (con su asignación, que no está puesta
# porque no se ha reiniciado), que borra lo que dejó fuera; y Falla, que acaba mal: se dice y se quita igual
_punta2("8068", "main", "asig", "1.0", [("AS/A", b"asig")], "Install: drawer AS\nAssigns: ASDIR: AS\n")
_punta2("8066", "main", "qq", "1.0", [("QQ/QQ", b"qq"), ("QQ/Quitar", b"Delete RAM:WBS/QQ.info QUIET\n"),
                                      ("QQ/Falla", b"Copy RAM:NoHayNada RAM:Otro\n")],
        "Install: drawer QQ\nAssigns: QQDIR: QQ\nRemove: Execute QQDIR:Quitar\nRemove: Execute QQ/Falla\n")
# C4 (tests/punta10.py): lo escrito se relee; con ESCRIBE_MAL=N el fichero N sale estropeado y se deshace todo
_punta2("8063", "main", "fragil", "1.0", [("FR/FR", b"programa fragil"), ("FR/fragil.library", b"lib fragil")],
        "Install: system LIBS:fragil.library\n")
# C6 (tests/punta21.py): "¿qué hay de nuevo para mi sistema?" (system). c6nueva trae una c6prueba.library más nueva que
# la suelta del disco; c6ret, una c6retenida.library que el usuario ha retenido (no se instala)
def _c6lib(nombre, version):
    return b"\0\0\x03\xf3libreria\0" + f"$VER: {nombre} {version} (1.12.26)".encode() + b"\0"
_punta2("8070", "main", "c6nueva", "2.5", [("C6/C6", b"c6"), ("C6/c6prueba.library", _c6lib("c6prueba.library", "2.5"))],
        "Install: system LIBS:c6prueba.library\n")
_punta2("8071", "main", "c6ret", "1.5", [("C6R/C6R", b"c6r"), ("C6R/c6retenida.library", _c6lib("c6retenida.library", "1.5"))],
        "Install: system LIBS:c6retenida.library\n")
SISTEMA_PEDIDO = []    # las líneas que mandó el Amiga en la última pregunta system
# Url repetible (P6a): el primer sitio no lo tiene (404), el segundo da otra cosa (SHA-256 distinto), el tercero vale
_punta2("8015", "main", "espejo", "1.0", [("ESP/E", b"espejo")], antes=f"Url: {B}/punta2/9999.lha\nUrl: {B}/punta2/roto.lha\n")
# Lo que se pone en el sistema (tests/punta3.py): dos programas con la misma librería en LIBS: y uno con otra
_punta2("8016", "main", "conlib1", "1.0", [("CL1/CL1", b"cl1"), ("CL1/hangarprueba.library", b"lib de conlib1")],
        "Install: system LIBS:hangarprueba.library\n")
_punta2("8017", "main", "conlib2", "1.0", [("CL2/CL2", b"cl2"), ("CL2/hangarprueba.library", b"lib de conlib2")],
        "Install: system LIBS:hangarprueba.library\n")
_punta2("8018", "main", "conlib3", "1.0", [("CL3/CL3", b"cl3"), ("CL3/hangarprueba3.library", b"lib de conlib3")],
        "Install: system LIBS:hangarprueba3.library\n")
# Una librería en varias versiones para elegir (Choice, tests/punta4.py; como IconLib, lo contó Oskis R.P): la de
# serie, la de 68000 y una con sufijo en Bonus; la 1.1 llega por "updates"
def _varlib(compilacion):
    lib = lambda marca: b"\0\0\x03\xf3libreria\0" + f"vprueba 1.0 (1.1.26) #{compilacion} {marca}".encode() + b"\0"
    return [("VL/VL", b"programa"), ("VL/Libs/vprueba.library", lib("STD")), ("VL/Libs/68000/vprueba.library", lib("K68")),
            ("VL/Bonus/vprueba.library_HB", lib("HB"))]
_VARLIB = ("Choice: LIBS:vprueba.library = VL/Libs/vprueba.library\nChoice: LIBS:vprueba.library = VL/Libs/68000/vprueba.library\n"
           "Choice: LIBS:vprueba.library = VL/Bonus/vprueba.library_HB\n")
_punta2("8019", "main", "varlib", "1.0", _varlib(10), _VARLIB)
_punta2("8020", "main", "varlib", "1.1", _varlib(11), _VARLIB, nueva=True)

# Actualizar en tanda (tests/punta5.py, lo pidió el usuario el 2026-11-28): cinco instalados con versión nueva. tgordo
# es grande y llega despacio (para ver la ventana de progreso), tlib pone una librería en LIBS:, tconf tiene ajustes
# del usuario, tdep necesita uno nuevo (tnuevo) y tmal llega con un SHA-256 que no cuadra (falla y se deshace solo él)
import random as _random
_azar = _random.Random(5)
_GORDO = bytes(_azar.getrandbits(8) for _ in range(240000))
_TLIB = lambda v: b"\0\0\x03\xf3" + f"$VER: hangartanda.library {v} (1.11.26)".encode() + b"\0" + bytes(200)
_punta2("8030", "main", "tgordo", "1.0", [("TG/TG", b"gordo 1.0")])
_punta2("8031", "main", "tgordo", "1.1", [("TG/TG", b"gordo 1.1"), ("TG/Datos", _GORDO)], nueva=True)
_punta2("8032", "main", "tlib", "1.0", [("TL/TL", b"tl 1.0"), ("TL/hangartanda.library", _TLIB("1.0"))],
        "Install: system LIBS:hangartanda.library\nProvides: hangartanda.library 1.0\n")
_punta2("8033", "main", "tlib", "1.1", [("TL/TL", b"tl 1.1"), ("TL/hangartanda.library", _TLIB("1.1"))],
        "Install: system LIBS:hangartanda.library\nProvides: hangartanda.library 1.1\n", nueva=True)
_punta2("8034", "main", "tconf", "1.0", [("TC/TC", b"tc 1.0"), ("TC/TC.prefs", b"de fabrica 1.0")], "Config: TC/TC.prefs\n")
_punta2("8035", "main", "tconf", "1.1", [("TC/TC", b"tc 1.1"), ("TC/TC.prefs", b"de fabrica 1.1")], "Config: TC/TC.prefs\n",
        nueva=True)
_punta2("8036", "main", "tdep", "1.0", [("TD/TD", b"td 1.0")])
_punta2("8037", "main", "tdep", "1.1", [("TD/TD", b"td 1.1")], "Requires: pkg:tnuevo\n", nueva=True)
_punta2("8038", "main", "tnuevo", "1.0", [("TN/TN", b"tn 1.0")])
_punta2("8039", "main", "tmal", "1.0", [("TM/TM", b"tm 1.0")])
_punta2("8040", "main", "tmal", "1.1", [("TM/TM", b"tm 1.1")], nueva=True)
# el 1.1 de tmal se sirve cambiado: mismo tamaño, otro SHA-256
TANDA_ROTO = {"8040"}
# y el de tgordo, despacio (unos 10 s)
TANDA_LENTO = {"8031"}

# FALSO_HANGAR=2 (tests/punta18.py): un Hangar más nuevo que cualquiera, y la copia vieja de Aminet, que sale antes al buscar
if os.environ.get("FALSO_HANGAR") == "2":
    _punta2("8111", "aminet", "hangar", "0.24.0", [("Hangar/Hangar", _hunk + b"el de Aminet")])
    _punta2("8109", "main", "hangar", "99.0", [("Hangar/Hangar", _hunk + b"el otro Hangar")])

# Mi equipo (tests/punta6.py y test_equipo, idea de Israel Ortuño): lo que propone el servicio. eqlib pone una librería
# en LIBS: y necesita eqdep; eqdos no pide nada; eq000 es solo para un 68000 y eqmui solo sin MUI (en el A1200 con
# MUI no salen); eqnada no está en el repositorio (se queda fuera, y se dice)
_EQLIB = b"\0\0\x03\xf3$VER: hangareq.library 1.0 (28.11.26)\0" + bytes(200)
_punta2("8050", "main", "eqlib", "1.0", [("EQL/EQL", b"eqlib 1.0"), ("EQL/hangareq.library", _EQLIB)],
        "Install: system LIBS:hangareq.library\nProvides: hangareq.library 1.0\nRequires: pkg:eqdep\n")
_punta2("8051", "main", "eqdep", "1.0", [("EQD/EQD", b"eqdep 1.0")])
_punta2("8052", "main", "eqdos", "1.0", [("EQ2/EQ2", b"eqdos 1.0")])
EQUIPO = ("EQUIPO\t5\n"
          "eqlib\tEqLib\t1.0\tweb\t68020\thangareq.library 1\tUna librería de prueba\n"
          "eqdos\tEqDos\t1.0\traro\t\tpkg:eqdos\tEl segundo, sin motivo conocido\n"
          "eq000\tEq000\t1.0\tarchivos\tno 68020\tpkg:eq000\tSolo para 68000\n"
          "eqmui\tEqMui\t1.0\tmui\t\tMUI 3.8\tSolo sin MUI\n"
          "eqnada\tEqNada\t1.0\tsonido\t\tpkg:eqnada\tNo está en el repositorio\n")

# Lo de Aminet que su autor publica también en Hangar (tests/test_autor.dash, lo contó Ferrán García): Trasfondo, del
# mismo autor y verificado, pasa a main; mcp no (en main es de otro autor) y fantasma tampoco (su autor no está
# verificado). id: (fuente, nombre, versión, autor, verificado)
FICHAS_AUTOR = {
    "6101": ("aminet", "Trasfondo", "2.9.13", "FreeMEM", False),
    "6102": ("github", "Trasfondo", "2.11.0", "FreeMEM <hola@freemem.space>", True),
    "6103": ("aminet", "MCP", "13.76", "Jorg Sixt", False),
    "6104": ("github", "MCP", "1.49", "Otro", True),
    "6105": ("aminet", "Fantasma", "1.0", "Ana", False),
    "6106": ("github", "Fantasma", "2.0", "Ana", False),
    "6107": ("aminet", "IconPrueba_46.4", "46.4.605", "Peter Keunecke", False),
    "6108": ("aminet", "Lupa", "1.1.12", "Pancho Manera / Pal-N Studios", False),
    "6109": ("github", "Lupa", "1.1.9", "Pal-N Studios", True),
}
# lo que la de IconPrueba pone en el sistema (Choice), como IconLib
ELIGE_AUTOR = {"6107": "elige\tLIBS:iconprueba.library = IconPrueba_46.4/Libs/iconprueba.library\n"
                       "elige\tLIBS:iconprueba.library = IconPrueba_46.4/Libs/68000/iconprueba.library\n"}
# en el índice, las dos (la de Aminet si también la publica su autor), con el número de su versión, no el del catálogo
# (como el servicio: /ficha-pkg las encuentra por su nombre)
_gemelos = {_n for _f, _n, _v, _a, _ver in FICHAS_AUTOR.values() if _f == "github"}
for _i, (_f, _n, _v, _a, _ver) in FICHAS_AUTOR.items():
    if _f == "github" or _n in _gemelos:
        REPO2["main" if _f == "github" else "aminet"][_n.lower()] = (
            f"Name: {_n.lower()}\nVersion: {_v}\nRelease: 1\nId: 9{_i}\nUrl: http://x/{_n}.lha\n"
            f"Size: 5\nSha256: cc\nAuthor: {_a}\n")


def respuesta2(ruta, cuerpo_post=None):
    """La respuesta del formato 2 a una ruta /pkg/v2/<repo>/<arq>/<acción>?..., y su firma"""
    u = urllib.parse.urlparse(ruta)
    q = urllib.parse.parse_qs(u.query)
    _, _, _, repo, arq, accion = u.path.split("/", 5)
    nombre = q.get("name", q.get("what", q.get("q", [""])))[0]
    nonce = q.get("nonce", [""])[0]
    serial = 5 if nombre == "viejo" else 100
    query = ruta + (" " + hashlib.sha256(cuerpo_post).hexdigest() if cuerpo_post is not None else "")
    if nombre == "otrononce":
        nonce = "f" * 24
    texto = (f"PKG-RESPONSE 2\nRepository: {'main' if nombre == 'otrorepo' else repo}\nArchitecture: {arq}\n"
             f"Serial: {serial}\nQuery: {query}\nNonce: {nonce}\n")
    entradas = dict(REPO2.get(repo, {}))
    if repo == "main":
        entradas.update(PUNTA_V2)
    if accion == "package":
        # los nombres de los casos malos (tocado, otrononce...) dan tunefinder
        especiales = ("tocado", "otrononce", "viejo", "otrorepo")
        elegidas = [entradas[n] for n in ((nombre, "tunefinder") if nombre in especiales else (nombre,)) if n in entradas][:1]
    elif accion == "provides":
        elegidas = [e for e in entradas.values() if "Provides: " + nombre in e]
    elif accion == "versions":
        elegidas = [e for k, e in entradas.items() if k == nombre] + PUNTA2_VIEJAS.get(nombre, [])
    elif accion == "updates":
        elegidas = []
        for l in cuerpo_post.decode("latin-1").splitlines():
            w = l.split()
            if w and w[0] in PUNTA2_NUEVA and PUNTA2_NUEVA[w[0]][0] == repo:
                elegidas.append(PUNTA2_NUEVA[w[0]][1])
            elif w and w[0] in entradas:
                elegidas.append(entradas[w[0]])
    elif accion == "identify":
        # como /amiga/v1/reconocer, tras la cabecera
        elegidas = []
        texto += "\n"
        for l in cuerpo_post.decode("latin-1").splitlines():
            p = l.split("\t")
            if p[0].lower() == "tunefinder" and p[1:2] == ["100"]:
                texto += f"{p[0]}\tnueva\t4050\tTuneFinder\t1.4\t1.5\tTuneFinder/TuneFinder\n"
            else:
                texto += f"{p[0]}\tdesconocido\t\t\t\t\t\n"
    elif accion == "system":
        # como el servicio (src/mi_sistema.rs): nombre, dueño, de, versión instalada, estado, la del catálogo, id,
        # paquete, pkg y propio (si ese paquete es el de la librería o solo la lleva dentro: c6otra); c6muda, sin
        # propio, como contestaba el servicio antes de tener esa columna
        elegidas = []
        texto += "\n"
        SISTEMA_PEDIDO[:] = cuerpo_post.decode("latin-1").splitlines()
        nuevas = {"c6prueba.library": ("desconocido", "", "2.5", "98070", "C6Nueva", "c6nueva", "si"),
                  "c6retenida.library": ("desconocido", "", "1.5", "98071", "C6Ret", "c6ret", "si"),
                  "c6otra.library": ("desconocido", "", "3.0", "98072", "C6Prog", "c6prog", "no"),
                  "c6muda.library": ("desconocido", "", "4.0", "98072", "C6Prog", "c6prog", None),
                  "asl.library": ("so", "3.1", "48.1", "5", "asl48", "asl48", "si")}
        for l in SISTEMA_PEDIDO:
            p = l.split("\t")
            if p[0] in nuevas:
                d, de, nv, i, paq, pkg, propio = nuevas[p[0]]
                texto += f"{p[0]}\t{d}\t{de}\t{p[3]}\tnueva\t{nv}\t{i}\t{paq}\t{pkg}" + ("\n" if propio is None else f"\t{propio}\n")
            else:
                texto += f"{p[0]}\tdesconocido\t\t{p[3]}\tsin-datos\t\t\t\t\t\n"
    else:
        elegidas = list(REPO2.get(repo, {}).values())   # buscar: sin las de punta a punta
    for e in elegidas:
        texto += "\n" + e
    datos = texto.encode("utf-8")
    k = {"rot": CLAVE_NUEVA, "anulada": CLAVE_MALA}.get(nombre, CLAVE)
    firma = f"{_pub_id(k)[1]} {k.sign(b'PKG-RESPONSE-2' + bytes([0]) + datos).hex()}"
    if nombre == "tocado":
        datos = datos.replace(b"1.6", b"1.7")
    if nombre == "malo":
        datos = datos.replace(b"Version: 1.0", b"Version: 9.9")
    return datos, firma


# Un GitHub falso para las fuentes propias (tests/punta8.py): /gh/repos/<autor>/<repo>/releases como la API de GitHub.
# Ferran/Lupa2: un borrador y una "nightly" (se saltan) delante de la v1.0, con un .lha de PPC y otro de 68k (vale el
# de 68k) y su "digest"; en cuanto se baja la 1.0, sale la v1.1. Ferran/SinHuella: un .lha sin "digest" (el Amiga
# calcula la huella). FALSO_REGISTRO=fichero: cada ruta pedida, una por línea (que al servicio no se le pregunte).
import json as _json
GH = {"lupa2": "1.0"}
def _gh_lha(nombre, version):
    return _paquete(nombre, [(f"{nombre}/{nombre}", _hunk + nombre.encode() + version.encode()),
                             (f"{nombre}/{nombre}.info", b"icono " + version.encode()), (f"{nombre}.info", b"cajon")])
GH_LHA = {f"Lupa2-68k-{v}.lha": _gh_lha("Lupa2", v) for v in ("1.0", "1.1")}
GH_LHA["SinHuella.lha"] = _gh_lha("SinHuella", "2")
GH_LHA["Grande.lha"] = _gh_lha("Grande", "1")
def _gh_asset(nombre, digest=True):
    d = GH_LHA.get(nombre, b"x" * 10)
    a = {"name": nombre, "size": len(d), "browser_download_url": f"{B}/gh/dl/{nombre}"}
    if digest:
        a["digest"] = "sha256:" + _hashlib.sha256(d).hexdigest()
    return a
def gh_releases(autor, repo):
    if (autor, repo) == ("Ferran", "Lupa2"):
        v = GH["lupa2"]
        return [{"tag_name": "v9.9", "draft": True, "assets": [_gh_asset(f"Lupa2-68k-{v}.lha")]},
                {"tag_name": "nightly", "draft": False, "assets": [_gh_asset(f"Lupa2-68k-{v}.lha")]},
                # de prueba y sin versión, como la "nightly-builds" de YAM: se salta (su .lha no existe)
                {"tag_name": "nightly-builds", "prerelease": True, "draft": False, "published_at": "2020-12-27T14:58:26Z",
                 "assets": [_gh_asset("Lupa2-68k-noche.lha")]},
                {"tag_name": "v3.0b1", "prerelease": True, "draft": False, "assets": [_gh_asset("Lupa2-68k-3.0b1.lha")]},
                {"tag_name": f"v{v}", "draft": False, "published_at": "2026-12-01T10:00:00Z",
                 "assets": [_gh_asset("lupa2-src.zip"), _gh_asset("Lupa2-PPC.lha"), _gh_asset(f"Lupa2-68k-{v}.lha")]}]
    if (autor, repo) == ("Ferran", "Grande"):
        return [{"tag_name": "v1", "draft": False, "assets": [_gh_asset("Grande.lha")]}]
    if (autor, repo) == ("Ferran", "SinHuella"):
        return [{"tag_name": "release-2", "draft": False, "assets": [_gh_asset("SinHuella.lha", digest=False)]}]
    return None


class Manejador(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    # Respuestas cortadas (tests/test_cortada.dash): con /corta1 delante de la ruta, cada consulta llega a medias la primera
    # vez y entera la segunda; con /corta9, siempre a medias; con /calla1, la primera se queda a medias sin cerrar.
    # FALSO_CORTA=1: todo lo que no es una descarga, como /corta1 (tests/punta18.py). /cuantas/RUTA: las veces que se pidió
    VISTAS = {}

    def quitar_modo(self):
        self.modo = "corta1" if os.environ.get("FALSO_CORTA") else ""
        for m in ("corta1", "corta9", "calla1"):
            if self.path.startswith(f"/{m}/"):
                self.modo, self.path = m, self.path[len(m) + 1:]
        if not self.path.startswith("/cuantas/"):
            clave = f"{self.command} {self.path}"
            self.VISTAS[clave] = self.VISTAS.get(clave, 0) + 1
            self.primera = self.VISTAS[clave] == 1

    def responder(self, codigo, texto, tipo="text/plain; charset=iso-8859-1", firma=None, firma2=None):
        datos = texto.encode("latin-1") if isinstance(texto, str) else texto
        entero = len(datos)
        a_medias = self.modo == "corta9" or (self.modo and self.primera)
        if a_medias and entero > 1 and tipo.startswith(("text/", "application/json")):
            datos = datos[:entero // 2]
            self.close_connection = True
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        if firma is not None:
            self.send_header("X-Hangar-Firma", firma)
        if firma2 is not None:
            self.send_header("X-Pkg-Signature", firma2)
        self.send_header("Content-Length", str(entero))
        self.end_headers()
        self.wfile.write(datos)
        if len(datos) < entero and self.modo == "calla1":
            import time
            self.wfile.flush()
            time.sleep(8)

    def despacio(self, datos):
        import time
        self.send_response(200)
        self.send_header("Content-Type", "application/x-lha")
        self.send_header("Content-Length", str(len(datos)))
        self.end_headers()
        for i in range(0, len(datos), 8192):
            self.wfile.write(datos[i:i + 8192])
            self.wfile.flush()
            time.sleep(0.3)

    def do_GET(self):
        self.quitar_modo()
        if self.path.startswith("/cuantas/"):
            self.modo = ""
            return self.responder(200, str(sum(n for c, n in self.VISTAS.items() if self.path[8:] in c)))
        # FALSO_LENTO=N: cada petición GET tarda N segundos (tests/punta7.py: la red no congela la ventana)
        if os.environ.get("FALSO_LENTO"):
            import time
            time.sleep(float(os.environ["FALSO_LENTO"]))
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        if os.environ.get("FALSO_REGISTRO"):
            with open(os.environ["FALSO_REGISTRO"], "a") as reg:
                reg.write("GET " + self.path + "\n")
        if u.path.startswith("/gh/repos/") and u.path.endswith("/releases"):
            partes = u.path.split("/")
            r = gh_releases(partes[3], partes[4])
            if r is None:
                return self.responder(404, '{"message":"Not Found"}', "application/json")
            return self.responder(200, _json.dumps(r), "application/json; charset=utf-8")
        if u.path.startswith("/gh/dl/") and u.path[7:] in GH_LHA:
            if u.path[7:] == "Lupa2-68k-1.0.lha":
                GH["lupa2"] = "1.1"
            return self.responder(200, GH_LHA[u.path[7:]], "application/octet-stream")
        if u.path.startswith("/repo/") and u.path.endswith(("/keys", "/keys.sig")):
            texto, firma = keys(u.path.split("/")[2])
            return self.responder(200, firma if u.path.endswith(".sig") else texto)
        if u.path.startswith("/pkg/v2/"):
            datos, firma = respuesta2(self.path)
            return self.responder(200, datos, "text/plain; charset=utf-8", firma2=firma)
        if u.path == "/amiga/v1/buscar" and q.get("q", [""])[0] in [v[1] for v in PUNTA2.values()]:
            n = q["q"][0]
            filas = [f"{k}\t{v[1]}\t{v[2]}\tutil/misc\t{len(v[3])}\t2026-11-14\t0\tPaquete {v[1]}\n" for k, v in PUNTA2.items() if v[1] == n]
            return self.responder(200, f"LISTA\t{len(filas)}\t0\t50\n" + "".join(filas))
        if u.path.startswith("/amiga/v1/ficha/") and u.path[-4:] in PUNTA2:
            repo, nombre, version, d, e = PUNTA2[u.path[-4:]]
            # como el servicio (src/api_amiga.rs): el manifiesto de la última versión, con el arranque partido por ";"
            man = ""
            if nombre == "vv":
                man = "instala\tdrawer VV\nasigna\tVVDIR: VV\narranque\tRun >NIL: Execute VVDIR:Arrancar\n"
            t = (f"FICHA\nid\t{u.path[-4:]}\nfuente\taminet\nnombre\t{nombre}\nversion\t{version}\ncajon\tutil/misc\n"
                 f"tamano\t{len(d)}\ndescarga\t{B}/punta2/{u.path[-4:]}.lha\n{EXTRA_FICHA}{man}pkg\t{nombre}\nrepo\t{repo}\n\nTexto\n")
            return self.responder(200, t)
        if u.path.startswith("/punta2/"):
            ident = u.path[8:12]
            if ident == "roto":
                # del mismo tamaño que el bueno y otro contenido: lo pilla el SHA-256, no el tamaño
                bueno = PUNTA2["8015"][3]
                return self.responder(200, bytes(b ^ 0x5A for b in bueno), "application/x-lha")
            if ident == "9999":
                return self.responder(404, "no está")
            for repo, e, d, i in PUNTA2_NUEVA.values():
                if i == ident:
                    if ident in TANDA_ROTO:
                        d = bytes(b ^ 0x5A for b in d)
                    if ident in TANDA_LENTO:
                        return self.despacio(d)
                    return self.responder(200, d, "application/x-lha")
            if ident in PUNTA2:
                return self.responder(200, PUNTA2[ident][3], "application/x-lha")
        # uno que está, pero el servidor corta al pedir su ficha (punta19): la conexión se cierra sin contestar
        if u.path == "/amiga/v1/buscar" and q.get("q", [""])[0].lower() == "sinficha":
            return self.responder(200, "LISTA\t1\t0\t50\n7042\tSinFicha\t1.0\tutil/misc\t9\t2026-12-26\t0\tUno\n")
        if u.path == "/amiga/v1/ficha/7042":
            self.close_connection = True
            return self.connection.close()
        # uno que en el catálogo se llama de otra forma que en su manifiesto (punta18): la búsqueda no da el nombre exacto
        if u.path == "/amiga/v1/buscar" and q.get("q", [""])[0].lower() == "corto":
            return self.responder(200, "LISTA\t1\t0\t50\n7041\tCorto - El programa largo\t1.0\tutil/misc\t9\t2026-12-26\t0\tUno\n")
        if u.path == "/amiga/v1/buscar" and q.get("q", [""])[0] in ("nohay", "../ficha/7041", "7041cosa"):
            return self.responder(200, "LISTA\t0\t0\t50\n")
        if u.path.startswith("/amiga/v1/ficha-pkg/"):
            v = u.path.split("/")
            if v[4] == "main" and v[5] == "corto":
                u = urllib.parse.urlparse("/amiga/v1/ficha/7041")
        if u.path == "/amiga/v1/buscar" and q.get("q", [""])[0] in [v[0] for v in PUNTA.values()]:
            n = q["q"][0]
            filas = [f"{k}\t{v[0]}\t{v[1]}\tutil/misc\t{len(v[2])}\t2026-11-10\t0\tPaquete {v[0]}\n" for k, v in PUNTA.items() if v[0] == n]
            return self.responder(200, f"LISTA\t{len(filas)}\t0\t50\n" + "".join(filas))
        # (las capturas de lo de Ferrán García: la ficha de Míos por su repositorio, buscar Trasfondo y una librería
        # que va a LIBS: como IconLib)
        if u.path.startswith("/amiga/v1/ficha-pkg/"):
            _, _, _, _, repo, nombre = u.path.split("/", 5)
            for i, (f, n, v, a, ver) in FICHAS_AUTOR.items():
                if n.lower() == nombre and (f == "aminet") == (repo == "aminet"):
                    u = urllib.parse.urlparse(f"/amiga/v1/ficha/{i}")
                    break
        if u.path == "/amiga/v1/buscar" and q.get("q", [""])[0].lower() in [v[1].lower() for v in FICHAS_AUTOR.values()]:
            n = q["q"][0].lower()
            filas = [f"{k}\t{v[1]}\t{v[2]}\tutil/moni\t5\t2026-11-25\t0\t{'De su autor' if v[0] == 'github' else 'De Aminet'}\n"
                     for k, v in FICHAS_AUTOR.items() if v[1].lower() == n]
            return self.responder(200, f"LISTA\t{len(filas)}\t0\t50\n" + "".join(filas))
        if u.path.startswith("/amiga/v1/ficha/") and u.path[-4:] in FICHAS_AUTOR:
            ident = u.path[-4:]
            fuente, nombre, version, autor, verificado = FICHAS_AUTOR[ident]
            t = (f"FICHA\nid\t{ident}\nfuente\t{fuente}\nnombre\t{nombre}\nversion\t{version}\ncajon\tutil/moni\n"
                 f"tamano\t5\nautor\t{autor}\ndescarga\t{B}/x.lha\n{EXTRA_FICHA}pkg\t{nombre.lower()}\n"
                 f"repo\t{'aminet' if fuente == 'aminet' else 'main'}\n" + ("verificado\tsi\n" if verificado else "")
                 + ELIGE_AUTOR.get(ident, "") + "\nTexto\n")
            return self.responder(200, t)
        if u.path.startswith("/amiga/v1/ficha/") and u.path[-4:] in PUNTA:
            ident = u.path[-4:]
            nombre, version, d, sha, extra = PUNTA[ident]
            t = (f"FICHA\nid\t{ident}\nfuente\thangar\nnombre\t{nombre}\nversion\t{version}\ncajon\tutil/misc\n"
                 f"tamano\t{len(d)}\ndescarga\t{B}/punta/{ident}.lha\n{EXTRA_FICHA}paquete\t{nombre.lower()}\nrelease\t1\n"
                 f"pkg\t{nombre.lower()}\nrepo\tmain\n"
                 f"sha256\t{sha}\ntamano_fichero\t{len(d)}\n{extra}\nTexto de {nombre}\n")
            datos = t.encode("latin-1")
            return self.responder(200, datos, firma=f"{CLAVE_ID} {CLAVE.sign(datos).hex()}")
        if u.path.startswith("/punta/") and u.path[7:11] in PUNTA:
            return self.responder(200, PUNTA[u.path[7:11]][2], "application/x-lha")
        if u.path == "/amiga/v1/buscar":
            if q.get("q") == ["noexiste"]:       # como el de verdad: lo que no hay es una lista vacía, no un error (punta9)
                return self.responder(200, "LISTA\t0\t0\t50\n")
            # comprueba que la búsqueda llega en UTF-8 bien codificada
            if q.get("q") != ["player ñ"]:
                return self.responder(400, f"ERROR\tq rara: {q.get('q')}\n")
            return self.responder(200, LISTA)
        if u.path in ("/amiga/v1/novedades", "/amiga/v1/autores", "/amiga/v1/todo") or u.path.startswith("/amiga/v1/categoria/"):
            return self.responder(200, LISTA)
        if u.path == "/amiga/v1/equipo":
            return self.responder(200, EQUIPO)
        if u.path == "/amiga/v1/categorias":
            return self.responder(200, "CATEGORIAS\t2\ncomm/misc\t1\nmus/play\t1\n")
        if u.path == "/amiga/v1/ficha/4050":
            return self.responder(200, FICHA)
        # la ficha firmada con la clave de prueba (tests/test_api.dash), una tocada por el camino y otra sin firma
        if u.path in ("/amiga/v1/ficha/4060", "/amiga/v1/ficha/4061", "/amiga/v1/ficha/4062"):
            datos = FICHA.replace("id\t4050", "id\t" + u.path[-4:]).encode("latin-1")
            firma = f"{CLAVE_ID} {CLAVE.sign(datos).hex()}"
            if u.path.endswith("4061"):
                datos = datos.replace(b"1.5", b"1.6")
            return self.responder(200, datos, firma=None if u.path.endswith("4062") else firma)
        # un grafo de dependencias (tests/test_dependencias.dash): A pide b y c, B pide c >= 2.0, D y E se piden
        # entre sí (un ciclo), F pide algo que no trae nadie
        if u.path.startswith("/amiga/v1/ficha/50") and u.path[-4:] in GRAFO:
            ident = u.path[-4:]
            nombre, version, necs = GRAFO[ident]
            t = f"FICHA\nid\t{ident}\nfuente\taminet\nnombre\t{nombre}\nversion\t{version}\ncajon\tutil/misc\ntamano\t100\n"
            t += f"descarga\t{B}/x.lha\n{EXTRA_FICHA}"
            for tipo, valor, ver, paq in necs:
                t += f"nec\t{tipo}\t{valor}\t{ver}\t{paq}\n"
            return self.responder(200, t + "\nTexto\n")
        if u.path == "/amiga/v1/historial/4050":
            datos = ("HISTORIAL\t2\n1.5\t1\t88064\taa11\t2026-11-02\t" + B + "/comm/misc/TuneFinder.lha\n"
                     "  Requires: TCP/IP\n1.4\t2\t80000\tbb22\t2026-10-01\t" + B + "/viejo/TuneFinder.lha\n").encode("latin-1")
            return self.responder(200, datos, firma=f"{CLAVE_ID} {CLAVE.sign(datos).hex()}")
        # lo de la comunidad (tests/test_comunidad.dash): con el token tok123, la nota propia y "si"
        con_token = self.headers.get("X-Hangar-Token") == "tok123"
        puede = "-"
        if u.path == "/amiga/v1/valoracion/4050":
            return self.responder(200, "VALORACION\t12\t43\t4\tsi\n" if con_token else f"VALORACION\t12\t43\t0\t{puede}\n")
        if u.path == "/amiga/v1/comentarios/4050":
            pag = int(q.get("pag", ["0"])[0])
            t = f"COMENTARIOS\t21\t{pag}\t20\t{puede}\n"
            for k in ([20 - i for i in range(20)] if pag == 0 else [0]):
                mio = "si" if con_token and k == 20 else "no"
                t += f"{900 + k}\tEva Peña\t2026-11-{10 + k % 10:02d} 10:{k:02d} UTC\t{mio}\n Comentario {k} en España\n"
                if k == 0:
                    t += " con dos líneas\n \n y una en blanco\n"
            return self.responder(200, t)
        if u.path == "/amiga/v1/comentarios/4051":
            t = ESTADO_COMUNIDAD.get("comentario", "")
            return self.responder(200, "COMENTARIOS\t1\t0\t20\tsi\n1\tYo\t2026-11-27 10:00 UTC\tsi\n" + "".join(" " + l + "\n" for l in t.split("\n")))
        if u.path == "/amiga/v1/capturas/4050":
            return self.responder(200, f"CAPTURAS\t2\t{puede}\t{1 if con_token else 0}\n501\t160\t128\t\n502\t160\t100\tEva Peña\t502-0123456789abcdef\n")
        if u.path == "/amiga/v1/recibida":
            d = ESTADO_COMUNIDAD.get("captura", b"")
            return self.responder(200, f"RECIBIDA\t{len(d)}\t{_hashlib.sha256(d).hexdigest()}\t{ESTADO_COMUNIDAD.get('tipo', '')}\n")
        if u.path.startswith("/amiga/v1/ficha/"):
            return self.responder(404, "ERROR\tno existe\n")
        f = FICHEROS / u.path.lstrip("/")
        if f.is_file():
            return self.responder(200, f.read_bytes(), "application/octet-stream")
        self.responder(404, "ERROR\tno existe\n")

    def do_POST(self):
        self.quitar_modo()
        n = int(self.headers.get("Content-Length", 0))
        crudo = self.rfile.read(n)
        if os.environ.get("FALSO_REGISTRO"):
            with open(os.environ["FALSO_REGISTRO"], "a") as reg:
                reg.write("POST " + self.path + "\n" + crudo.decode("latin-1") + "\n")
        if self.path.startswith("/pkg/v2/"):
            datos, firma = respuesta2(self.path, crudo)
            return self.responder(200, datos, "text/plain; charset=utf-8", firma2=firma)
        cuerpo = crudo.decode("latin-1")
        if self.path == "/amiga/v1/versiones":
            out = []
            for l in cuerpo.splitlines():
                nombre, _, ver = l.partition("\t")
                if nombre.lower() == "tunefinder":
                    out.append(f"{nombre}\t{ver}\tnueva\t4050\t1.5")
                else:
                    out.append(f"{nombre}\t{ver}\tdesconocido\t\t")
            return self.responder(200, f"VERSIONES\t{len(out)}\n" + "".join(o + "\n" for o in out))
        if self.path == "/amiga/v1/reconocer":
            out = []
            for l in cuerpo.splitlines():
                p = l.split("\t")
                if p[0].lower() == "tunefinder" and p[1] == "100":
                    out.append(f"{p[0]}\tnueva\t4050\tTuneFinder\t1.4\t1.5")
                else:
                    out.append(f"{p[0]}\tdesconocido\t\t\t\t")
            return self.responder(200, f"RECONOCER\t{len(out)}\n" + "".join(o + "\n" for o in out))
        self.responder(404, "ERROR\tno existe\n")


http.server.ThreadingHTTPServer(("127.0.0.1", PUERTO), Manejador).serve_forever()

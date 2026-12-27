#!/usr/bin/env python3
"""El descompresor de src/lha.dash con la memoria vigilada, en el PC (sin emulador): sus funciones usan peek y poke, que
en el Amiga no comprueban nada. Aquí se pasan a Python tal como están en el fichero, cada acceso se mira contra lo
reservado, y se le dan los .lha de prueba, enteros y estropeados.

    python3 tests/lha_vigilado.py [vueltas]        # 3000 si no se dice
"""
import random
import re
import sys
from pathlib import Path

R = Path(__file__).resolve().parent.parent
FUENTE = (R / "src" / "lha.dash").read_text(encoding="utf-8")
FUNCIONES = ["_lha_ceros", "_lha_preparar", "_lha_ventana", "_lha_byte", "_lha_rellenar", "_lha_mira", "_lha_llenar", "_lha_bits",
             "_lha_tabla", "_lha_leer_pt", "_lha_leer_c", "_lha_empezar_bloque", "_lha_volcar", "_lha_cursor",
             "_lha_descomprimir", "_lha_crc_mas"]


class Fuera(Exception):
    pass


MEM = {}          # dirección del principio: bytearray
SIGUIENTE = [0x100000]


def buffer_alloc(n):
    p = SIGUIENTE[0]
    SIGUIENTE[0] += n + 0x10000      # un hueco entre reservas: salirse de una no cae en otra
    MEM[p] = bytearray(n)
    return p


def _sitio(a, n):
    for p, m in MEM.items():
        if p <= a and a + n <= p + len(m):
            return m, a - p
    raise Fuera(f"acceso de {n} en {a:#x}")


def _lee(n):
    def f(a):
        m, i = _sitio(a, n)
        return int.from_bytes(m[i:i + n], "big")
    return f


def _escribe(n):
    def f(a, v):
        m, i = _sitio(a, n)
        m[i:i + n] = (v & ((1 << 8 * n) - 1)).to_bytes(n, "big")
    return f


def w32(v):
    v &= 0xFFFFFFFF
    return v - (1 << 32) if v >> 31 else v


def a_python(nombre, globales):
    m = re.search(rf"^func {nombre}\((.*?)\)(?: -> \S+)?\n(.*?)^end\n", FUENTE, re.S | re.M)
    args = ", ".join(a.split(":")[0].strip() for a in m[1].split(",") if a.strip())
    out = [f"def {nombre}({args}):", f"    global {', '.join(globales)}"]
    for linea in m[2].split("\n"):
        l = re.sub(r"\s+#.*$", "", linea) if not linea.strip().startswith("#") else ""
        t = l.strip()
        if not t or t == "end":
            continue
        sangria = l[:len(l) - len(l.lstrip())]
        t = re.sub(r"^var (\w+): [^=]+= ", r"\1 = ", t)
        for a, b in (("true", "True"), ("false", "False"), ("nil", "None"), ("Int", "int")):
            t = re.sub(rf"\b{a}\b", b, t)
        t = t.replace(".push(", ".append(")
        x = re.match(r"for (\w+) in \((.+)\.\.(.+)\)$", t)
        if x:
            t = f"for {x[1]} in range({x[2]}, ({x[3]}) + 1):"
        elif re.match(r"(if|elif|while) |else$", t):
            t += ":"
        x = re.match(r"(\w+) = (.+)$", t)
        if x:
            t = f"{x[1]} = w32({x[2]})" if x[1] in ("acum", "_l_acum") else t
        out.append(sangria + t)
    return "\n".join(out) + "\n"


def maquina():
    g = {"buffer_alloc": buffer_alloc, "w32": w32, "peek_byte": _lee(1), "peek_word": _lee(2), "peek_long": _lee(4),
         "poke_byte": _escribe(1), "poke_word": _escribe(2), "poke_long": _escribe(4), "buffer_get_byte": lambda b, i: _lee(1)(b + i),
         "pv_parte": lambda a, b: None, "latido": lambda: None, "pv_cancelado": False}

    def buffer_fill(b, d, n, v):
        m, i = _sitio(b + d, n)
        m[i:i + n] = bytes([v]) * n

    def file_seek(fd, p, modo):
        g["_pos"] = p
        return 0

    def file_read(fd, b, n):
        d = g["_datos"][g["_pos"]:g["_pos"] + n]
        m, i = _sitio(b, len(d))
        m[i:i + len(d)] = d
        return len(d)

    def file_write(fd, b, n):
        m, i = _sitio(b, n)
        g["_salida"] += m[i:i + n]
        return n
    g.update(buffer_fill=buffer_fill, file_seek=file_seek, file_read=file_read, file_write=file_write)
    for n, v in re.findall(r"^const (_LHA_\w+) = (\d+)", FUENTE, re.M):
        g[n] = int(v)
    globales = []
    for n, v in re.findall(r"^var (_l_\w+): \w+ = (\w+)", FUENTE, re.M):
        g[n] = {"nil": None, "false": False, "true": True}.get(v, 0)
        globales.append(n)
    for f in FUNCIONES:
        exec(a_python(f, globales), g)
    return g


def descomprime(g, datos, original, dicbit):
    MEM.clear()
    g.update(_l_tablas=None, _datos=datos, _salida=bytearray(), _l_total=len(datos), _l_vlen=0, _l_base=0, _l_crc=0, _l_escrito_mal=False)
    g["_l_ent"] = buffer_alloc(g["_LHA_VENT"])
    g["_l_sal"] = buffer_alloc(g["_LHA_ANILLO"])
    g["_lha_preparar"]()
    bien = g["_lha_descomprimir"](0, len(datos), original, dicbit)
    return bien, bytes(g["_salida"]), g["_l_crc"]


def ficheros(lha):
    """(datos comprimidos, tamaño, dicbit, crc) de cada -lh5/6/7- de un .lha de nivel 0 de tools/lha.py o de nivel 2"""
    d, p = lha.read_bytes(), 0
    while p + 22 < len(d) and d[p]:
        metodo, comp, orig, nivel = d[p + 2:p + 7], int.from_bytes(d[p + 7:p + 11], "little"), int.from_bytes(d[p + 11:p + 15], "little"), d[p + 20]
        if nivel == 2:
            ini, crc = p + int.from_bytes(d[p:p + 2], "little"), int.from_bytes(d[p + 21:p + 23], "little")
        else:
            ini, n = p + d[p] + 2, d[p + 21]
            crc = int.from_bytes(d[p + 22 + n:p + 24 + n], "little")
        if metodo in (b"-lh5-", b"-lh6-", b"-lh7-"):
            yield d[ini:ini + comp], orig, {53: 13, 54: 15, 55: 16}[metodo[3]], crc
        p = ini + comp


def main():
    vueltas = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
    g, casos, mal = maquina(), [], 0
    for n in ("n0lh5", "n2lh5", "n2lh6", "n2lh7"):
        for datos, orig, dic, crc in ficheros(R / "tests" / "servers" / "ficheros" / "prueba" / f"{n}.lha"):
            if not orig:
                continue
            bien, salida, c = descomprime(g, datos, orig, dic)
            if not bien or len(salida) != orig or c != crc:
                print(f"FALLO {n}: el bueno no sale ({bien}, {len(salida)} de {orig})")
                mal += 1
            casos.append((datos, orig, dic))
    print(len(casos), "ficheros buenos")
    # unos largos que suman justo el doble de lo que cabe (al azar casi nunca sale): los códigos de 13 bits caerían fuera
    descomprime(g, b"\0", 0, 13)
    for i, l in enumerate([13] * 8 + [1, 1, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10]):
        g["poke_byte"](g["_l_c_len"] + i, l)
    g["_l_mal"] = False
    try:
        g["_lha_tabla"](20, g["_l_c_len"], 12, g["_l_c_table"])
        fuera = not g["_l_mal"]
    except Fuera:
        fuera = True
    if fuera:
        print("FALLO: una tabla que suma de más se da por buena")
        mal += 1
    azar = random.Random(1)
    errores = 0
    for v in range(vueltas):
        datos, orig, dic = azar.choice(casos)
        d = bytearray(datos)
        if v % 3 == 0:
            d = bytearray(azar.randbytes(azar.randint(1, 400)))       # basura
        else:
            for _ in range(azar.randint(1, 4)):
                d[azar.randrange(min(len(d), 300))] = azar.randrange(256)
        try:
            bien, salida, _ = descomprime(g, bytes(d), min(orig, 3000), dic)
        except (Fuera, IndexError) as e:
            print(f"FALLO vuelta {v}: {type(e).__name__} {e}")
            mal += 1
            continue
        errores += not bien
    print(f"{vueltas} rotos: {errores} con error, {mal} fuera de su memoria")
    return 1 if mal else 0


if __name__ == "__main__":
    sys.exit(main())

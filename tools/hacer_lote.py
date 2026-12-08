#!/usr/bin/env python3
"""Hace un lote sin conexión de Hangar (docs/FORMATO_PAQUETES.md del servicio, 5, "El lote sin conexión"): para
instalar en un Amiga sin red con `Hangar INSTALA x SI LOTE=<cajón>`.

    tools/hacer_lote.py [--servidor URL] [--sin-dependencias] -o CAJÓN repo:nombre...

    tools/hacer_lote.py -o build/Lote main:orbita aminet:xadmaster

Por cada pieza pide `package?name=X` (con un nonce propio) y guarda la respuesta tal cual con su firma; luego, lo
que pida su Requires de tipo pkg: (y su Recommends), en los repositorios que se le dan. Baja cada paquete, comprueba
su tamaño y su SHA-256 contra la entrada y lo deja en Packages/. Trae también el keys de cada repositorio. No
comprueba las firmas: eso lo hace el Amiga.
"""
import argparse
import hashlib
import secrets
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ARQ = "m68k-amigaos"


def pedir(url):
    with urllib.request.urlopen(url, timeout=120) as r:
        return r.read(), r.headers


def entradas(cuerpo):
    """Las entradas de una respuesta: bloques tras la cabecera, campo: valor (repetibles en lista)"""
    for bloque in cuerpo.decode("utf-8").split("\n\n")[1:]:
        e = {}
        for l in bloque.splitlines():
            if ":" in l:
                k, v = l.split(":", 1)
                e.setdefault(k.strip(), []).append(v.strip())
        if "Name" in e:
            yield e


def nombres_pkg(campo):
    """Los nombres de los pkg: de un Requires o Recommends ("pkg:a | pkg:b@main >= 1, OS 3.1")"""
    for el in campo.split(","):
        for alt in el.split("|"):
            t = alt.strip()
            if t.lower().startswith("pkg:"):
                n = t[4:].split()[0]
                yield n.split("@")[0].lower()


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--servidor", default="https://hangar.freemem.space")
    a.add_argument("--sin-dependencias", action="store_true")
    a.add_argument("-o", required=True, type=Path)
    a.add_argument("piezas", nargs="+")
    o = a.parse_args()
    for d in ("Keys", "Responses", "Packages"):
        (o.o / d).mkdir(parents=True, exist_ok=True)
    pendientes = [tuple(p.split(":", 1)) for p in o.piezas]
    pedidas = set(pendientes)
    repos = list(dict.fromkeys(r for r, _ in pendientes))
    for r in repos:
        texto, _ = pedir(f"{o.servidor}/repo/{r}/keys")
        firma, _ = pedir(f"{o.servidor}/repo/{r}/keys.sig")
        (o.o / "Keys" / r).write_bytes(texto)
        (o.o / "Keys" / f"{r}.sig").write_bytes(firma)
    hechos, fallos, n = set(), [], 0
    while pendientes:
        repo, nombre = pendientes.pop(0)
        if (repo, nombre) in hechos:
            continue
        hechos.add((repo, nombre))
        url = (f"{o.servidor}/pkg/v2/{repo}/{ARQ}/package?name={urllib.parse.quote(nombre)}"
               f"&nonce={secrets.token_hex(12)}")
        cuerpo, cab = pedir(url)
        es = [e for e in entradas(cuerpo) if e["Name"][0] == nombre]
        if not es:
            if (repo, nombre) in pedidas:        # una dependencia se busca en todos: basta con uno
                fallos.append(f"{repo}:{nombre}: no está")
            continue
        n += 1
        (o.o / "Responses" / f"r{n}").write_bytes(cuerpo)
        (o.o / "Responses" / f"r{n}.sig").write_text(cab["X-Pkg-Signature"] + "\n")
        e = es[0]
        bien = False
        for u in e.get("Url", []):
            fichero = Path(urllib.parse.urlparse(u).path).name
            destino = o.o / "Packages" / fichero
            if destino.exists() and hashlib.sha256(destino.read_bytes()).hexdigest() == e["Sha256"][0]:
                bien = True
                break
            try:
                datos, _ = pedir(u)
                time.sleep(1)                       # sin prisa con los servidores de Aminet
            except OSError as err:
                print(f"  {u}: {err}")
                continue
            if len(datos) != int(e["Size"][0]) or hashlib.sha256(datos).hexdigest() != e["Sha256"][0]:
                print(f"  {u}: no es lo firmado (tamaño o SHA-256)")
                continue
            destino.write_bytes(datos)
            bien = True
            break
        print(f"{repo}:{nombre} {e['Version'][0]}" + ("" if bien else "  SIN PAQUETE"))
        if not bien:
            fallos.append(f"{repo}:{nombre}: no se pudo bajar")
        if not o.sin_dependencias:
            for campo in ("Requires", "Recommends"):
                for v in e.get(campo, []):
                    for dep in nombres_pkg(v):
                        for r in repos:
                            pendientes.append((r, dep))
    if fallos:
        print("Falta:\n" + "\n".join(f"  {f}" for f in fallos))
    return 0


if __name__ == "__main__":
    sys.exit(main())

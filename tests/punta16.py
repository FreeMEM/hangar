#!/usr/bin/env python3
"""La orden OFRECE (docs/OFRECER.md): lo que marcó el usuario en la ventana de un Instalar nuestro, contra el servidor
falso y con MUI:

    flock /run/user/1000/dash-emu-red.lock python3 tests/punta16.py [--capturas CAJÓN]

1. "Hangar OFRECE a" abre su ventana, enseña lo que va a hacer (a, y b y c, que hacen falta) y lo instala al pulsar
   Empezar. 2. Con un Hangar ya abierto, "Hangar OFRECE k" no abre otro: se lo pide al que está. 3. "OFRECE t", con el
   .lha cambiado: no se instala. 4. "OFRECE noexiste": lo dice y no instala nada; "OFRECE
   pidecpu", que pide un 68060: dice qué falta. Y apunta en ENVARC: dónde está Hangar.
"""
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from punta6 import R, compilar, run_programs  # noqa: E402
from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402

PUERTO = 47140


def pub(n):
    return Ed25519PrivateKey.from_private_bytes(bytes([n]) * 32).public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()


def sola(destino):
    """Hangar de verdad, que solo pulsa Empezar (a los 4 s) y cierra tras el resumen o el aviso"""
    if destino.exists():
        shutil.rmtree(destino)
    destino.mkdir(parents=True)
    shutil.copytree(R / "src", destino / "src")
    shutil.copytree(R / "lib", destino / "lib")
    p = destino / "src" / "hangar.dash"
    s = p.read_text()

    def cambia(viejo, nuevo):
        nonlocal s
        assert s.count(viejo) == 1, viejo
        s = s.replace(viejo, nuevo)
    cambia("    # casi toda la pantalla: en 640 x 256 la lista, si no, enseña dos líneas\n"
           "    mui_window_size(w, 90, 90)\n    mui_window_modal(w)\n    mui_window_open(w)\n",
           "    mui_window_size(w, 90, 90)\n    mui_window_modal(w)\n    mui_window_open(w)\n"
           "    mui_timer(4000, ID_TD_EMPEZAR)\n    Print \"decisiones:\"\n    for t in ls\n        Print t\n    end\n")
    # cualquier pregunta o aviso: lo escribe, contesta lo último (Vale, No) y cierra
    m = re.search(r"\nfunc preguntar\((\w+): String, \w+: String\) -> Int\n", s)
    cambia(m.group(0), m.group(0) + f'    Print "dice:"\n    Print {m.group(1)}\n    cerrar_pedido = true\n    return 0\nend\n'
           + m.group(0).replace("preguntar(", "preguntar_de_verdad("))
    p.write_text(s)
    return p


def main():
    capturas = None
    if "--capturas" in sys.argv:
        capturas = Path(sys.argv[sys.argv.index("--capturas") + 1]).resolve()
        capturas.mkdir(parents=True, exist_ok=True)
    b = R / "build" / "punta16"
    b.mkdir(parents=True, exist_ok=True)
    compilar(R / "src" / "hangar.dash", b / "Hangar")
    compilar(R / "tests" / "punta" / "ver16.dash", b / "ver16")
    compilar(R / "tests" / "punta" / "dos16.dash", b / "dos16")
    compilar(sola(b / "sola"), b / "HangarSolo", autoclose=400)
    servidor = subprocess.Popen([sys.executable, str(R / "tests" / "servers" / "falso.py"), str(PUERTO)],
                                cwd=R / "tests" / "servers", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(2)
    pasos = [("HangarSolo", "OFRECE a"), ("ver16", ""), ("dos16", ""), ("ver16", ""), ("HangarSolo", "OFRECE t"),
             ("HangarSolo", "OFRECE noexiste"), ("HangarSolo", "OFRECE pidecpu"), ("Hangar", "LISTA")]
    if "--paso" in sys.argv:                    # uno solo (desde 0), para mirarlo
        pasos = [pasos[int(sys.argv[sys.argv.index("--paso") + 1])]]

    def en_disco(hd):
        for n in ("Hangar", "HangarSolo"):
            shutil.copy(b / n, hd / n)
        ss = hd / "S" / "Startup-Sequence"
        ls = ss.read_text(encoding="latin-1").splitlines()
        i = next(k for k, l in enumerate(ls) if l.startswith("DH0:p0"))
        ls[i:i] = [f"SetEnv Hangar/servidor http://127.0.0.1:{PUERTO}/amiga/v1",
                   f"SetEnv Hangar/clave prueba0000000000 {pub(3)}", f"SetEnv Hangar/raiz {pub(5)}",
                   "SetEnv Hangar/destino RAM:P/", "SetEnv Hangar/escaneado si"]
        ss.write_text("\n".join(ls) + "\n", encoding="latin-1")
    fotos = [(t, str(capturas / f"e{t:03d}.png")) for t in range(10, 120, 5)] if capturas else None
    try:
        res = run_programs([str(b / p) for p, _ in pasos], args=[a for _, a in pasos], timeout=100 if len(pasos) == 1 else 540,
                           system=os.environ.get("DASH_EMU_SYS_MUI"), on_disk=en_disco, screenshot=fotos,
                           extra_config="bsdsocket_library = 1\nuae_cpu_speed = max\nuae_cycle_exact = false\n")
    finally:
        servidor.terminate()
    salidas = [(r.output or "", r.rc) for r in res]
    for (p, a), (o, rc) in zip(pasos, salidas):
        print(f"=== {p} {a}  (rc {rc})\n{o.rstrip()}")
    esperado = [(0, ["decisiones:", "b 1.0 (hace falta)", "c 1.2 (hace falta)", "Instalados (1):"]),
                (1, ["recibos: a=1.0 b=1.0 c=1.2 k=(sin versión)", "disco: A=true K=false", "es: true"]),
                (2, ["segundo: rc 0", "decisiones:", "Instalados (1):"]),
                (3, ["recibos: a=1.0 b=1.0 c=1.2 k=1.0", "disco: A=true K=true"]),
                (4, ["dice:", "SHA"]), (5, ["dice:", "noexiste"]),
                (6, ["dice:", "pidecpu: necesita 68060"])]
    if len(pasos) == 1:
        return 0
    fallos = 0
    for i, textos in esperado:
        for t in textos:
            if t not in salidas[i][0]:
                print(f"FALLO paso {i} ({pasos[i][0]} {pasos[i][1]}): falta [{t}]")
                fallos += 1
    if "Instalados" in salidas[4][0] or "Instalados" in salidas[5][0] or "Instalados" in salidas[6][0]:
        print("FALLO: se instaló algo que no debía")
        fallos += 1
    print("TODO BIEN" if fallos == 0 else f"{fallos} FALLOS")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())

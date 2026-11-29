#!/usr/bin/env python3
"""Mi equipo (idea de Israel Ortuño, 2026-11-28), en un arranque del A1200 emulado con MUI, contra el servidor falso
(tests/servers/falso.py):

    flock /run/user/1000/dash-emu-red.lock python3 tests/punta6.py [--capturas CAJÓN]

Una copia de Hangar que se maneja sola abre Mi equipo (lo que hay y lo que propone el servidor), a los 10 s pulsa
"Instalar lo marcado...", y a los 12 s Empezar. eqlib (con su librería en LIBS: y eqdep, que necesita) y eqdos se
instalan; eq000 (solo 68000) y eqmui (solo sin MUI) no se proponen; eqnada no está en el repositorio y se queda fuera.
Con --capturas, una captura de la pantalla cada 5 s, desde los 10 s (la ventana de Mi equipo sale pronto y dura 10 s).
"""
import os
import re
import subprocess
import sys
import time
from pathlib import Path

R = Path(__file__).resolve().parent.parent
DASH = Path(os.environ.get("DASH", Path.home() / "Projects" / "FreeMEMLang"))
PUERTO = 47136
sys.path.insert(0, str(DASH / "tools"))
from emu_run import run_programs  # noqa: E402


def compilar(src, exe, autoclose=0):
    opciones = os.environ.get("HANGAR_DASH_OPCIONES", "").split()
    env = dict(os.environ, PYTHONPATH=str(DASH))
    if autoclose:
        env["DASH_TEST_AUTOCLOSE"] = str(autoclose)
    r = subprocess.run([sys.executable, str(DASH / "dash")] + opciones + [str(src), "-o", str(exe)], capture_output=True,
                       text=True, env=env)
    if r.returncode:
        sys.exit(f"{src}: no compila\n{r.stdout}{r.stderr}")


def ventana_sola(destino):
    """Una copia de Hangar que se maneja sola: Mi equipo, Instalar, Empezar y el resumen"""
    import shutil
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
    # al mirar versiones (el temporizador de 1,5 s del arranque; MUI tiene uno solo): Mi equipo
    cambia("        elif ev == ID_MIRAR\n",
           "        elif ev == ID_MIRAR\n            ventana_equipo()\n        elif ev == -12345\n")
    # su ventana: lo que enseña, por la salida, e Instalar a los 10 s
    cambia("    mui_window_open(w)\n    estado(\"\")\n",
           "    mui_window_open(w)\n    estado(\"\")\n    mui_timer(10000, ID_EQ_INSTALAR)\n"
           "    Print \"equipo:\"\n    Print t.que\n    Print t.hay\n    for r in props\n        Print \"propone: \" + _eq_linea_lista(r, true)\n    end\n")
    # la ventana de antes de empezar: Empezar a los 12 s
    cambia("    mui_set_enabled(bc, ds.length > 0)\n    # casi toda la pantalla: en 640 x 256 la lista, si no, enseña dos líneas\n"
           "    mui_window_size(w, 90, 90)\n    mui_window_modal(w)\n    mui_window_open(w)\n",
           "    mui_set_enabled(bc, ds.length > 0)\n    # casi toda la pantalla: en 640 x 256 la lista, si no, enseña dos líneas\n"
           "    mui_window_size(w, 90, 90)\n    mui_window_modal(w)\n    mui_window_open(w)\n"
           "    mui_timer(12000, ID_TD_EMPEZAR)\n    Print \"decisiones:\"\n    for t in ls\n        Print t\n    end\n")
    # el resumen: en una ventana que se cierra sola a los 8 s (Vale), y por la salida
    cambia('if preguntar(t, tr(1721, "_Deshacer toda la tanda|_Vale")) == 1',
           'if resumen_solo(t) == 1')
    cambia("\nMain\n", '''
func resumen_solo(t: String) -> Int
    Print "resumen:"
    Print t
    w = mui_window_begin("Hangar", 0)
        mui_text(t)
    mui_window_end()
    mui_window_modal(w)
    mui_window_open(w)
    mui_timer(8000, 99)
    ev = mui_wait_event()
    while ev != 99 and ev != -1
        ev = mui_wait_event()
    end
    mui_window_dispose(w)
    cerrar_pedido = true
    return 0
end

Main
''')
    p.write_text(s)
    return p


def main():
    capturas = None
    if "--capturas" in sys.argv:
        capturas = Path(sys.argv[sys.argv.index("--capturas") + 1]).resolve()
        capturas.mkdir(parents=True, exist_ok=True)
    b = R / "build" / "punta6"
    b.mkdir(parents=True, exist_ok=True)
    compilar(R / "src" / "hangar.dash", b / "Hangar")
    compilar(R / "tests" / "punta" / "ver6.dash", b / "ver6")
    compilar(ventana_sola(b / "sola"), b / "HangarSolo", autoclose=400)
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization
    publica = Ed25519PrivateKey.from_private_bytes(bytes([3]) * 32).public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    raiz = Ed25519PrivateKey.from_private_bytes(bytes([5]) * 32).public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    servidor = subprocess.Popen([sys.executable, str(R / "tests" / "servers" / "falso.py"), str(PUERTO)],
                                cwd=R / "tests" / "servers", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(2)
    pasos = [
        ("HangarSolo", ""),
        ("ver6", ""),
        ("Hangar", "LISTA"),
    ]

    def en_disco(hd):
        ss = hd / "S" / "Startup-Sequence"
        lineas = ss.read_text(encoding="latin-1").splitlines()
        i = next(k for k, l in enumerate(lineas) if l.startswith("DH0:p0"))
        lineas[i:i] = [f"SetEnv Hangar/servidor http://127.0.0.1:{PUERTO}/amiga/v1",
                       f"SetEnv Hangar/clave prueba0000000000 {publica}",
                       f"SetEnv Hangar/raiz {raiz}",
                       "SetEnv Hangar/destino RAM:P/",
                       "SetEnv Hangar/escaneado si"]
        ss.write_text("\n".join(lineas) + "\n", encoding="latin-1")

    fotos = None
    if capturas:
        fotos = [(t, str(capturas / f"e{t:03d}.png")) for t in range(10, 300, 5)]
    try:
        res = run_programs([str(b / p) for p, _ in pasos], args=[a for _, a in pasos], timeout=1500,
                           system=os.environ.get("DASH_EMU_SYS_MUI") or os.environ.get("DASH_EMU_SYS"),
                           extra_config="bsdsocket_library = 1\n", on_disk=en_disco, screenshot=fotos)
    finally:
        servidor.terminate()
    salidas = [(r.output or "", r.rc) for r in res]
    for (p, a), (o, rc) in zip(pasos, salidas):
        print(f"=== {p} {a}  (rc {rc})\n{o.rstrip()}")
    esperado = [
        (0, ["equipo:", "Procesador:", "68020", "propone: [x] EqLib 1.0: para webs seguras (https) y bajar por https",
             "propone: [x] EqDos 1.0: El segundo, sin motivo conocido", "propone: [x] EqNada 1.0",
             "decisiones:", "eqdep 1.0 (hace falta)", "eqlib: copiar a LIBS:hangareq.library",
             "Instalados (2):", "Sin tocar (1):", "eqnada: missing pkg eqnada"]),
        (1, ["recibos: eqlib=1.0 eqdep=1.0 eqdos=1.0 eqnada=(sin versión) eq000=(sin versión) eqmui=(sin versión)",
             "disco: EQL=eqlib 1.0 EQD=eqdep 1.0 EQ2=eqdos 1.0", "libs: [hangareq.library 1.0 (28.11.26)]"]),
    ]
    no_debe = [(0, ["EqMui", "Eq000"])]
    fallos = 0
    for i, textos in esperado:
        o, r = salidas[i]
        for t in textos:
            if t not in o:
                print(f"FALLO paso {i} ({pasos[i][0]} {pasos[i][1]}): falta [{t}]")
                fallos += 1
    for i, textos in no_debe:
        for t in textos:
            if t in salidas[i][0]:
                print(f"FALLO paso {i}: sobra [{t}]")
                fallos += 1
    print("TODO BIEN" if fallos == 0 else f"{fallos} FALLOS")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())

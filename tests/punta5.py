#!/usr/bin/env python3
"""Actualizar en tanda y la ventana de progreso (lo pidió el usuario, 2026-11-28), en un arranque del A1200 emulado
con MUI, contra el servidor falso (tests/servers/falso.py):

    flock /run/user/1000/dash-emu-red.lock python3 tests/punta5.py [--capturas CAJÓN]

Desde el Shell se instalan cinco programas (tgordo, tlib, tconf, tdep, tmal) y se cambian los ajustes de tconf. Luego
la ventana de Hangar (una copia que se maneja sola: abre Actualizar, pulsa "Actualizar (N)...", elige "poner
el nuevo" para los ajustes y Empezar a los 15 s, y el resumen se cierra solo): tgordo llega despacio (la ventana de
progreso), tlib pone su librería nueva en LIBS: (la de antes, como .old), tconf deja los ajustes del usuario como
.old, tdep trae tnuevo, y tmal llega roto (otro SHA-256): se deshace solo él y la tanda sigue. Con --capturas, una
captura de la pantalla cada 10 s, para mirarlas.
"""
import os
import re
import subprocess
import sys
import time
from pathlib import Path

R = Path(__file__).resolve().parent.parent
DASH = Path(os.environ.get("DASH", Path.home() / "Projects" / "FreeMEMLang"))
PUERTO = 47135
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
    """Una copia de Hangar que se maneja sola: Actualizar, la tanda, Empezar y el resumen"""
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
    # al mirar versiones (el temporizador de 1,5 s del arranque; MUI tiene uno solo): la lista de Actualizar y, a los
    # 4 s, "Actualizar (N)..."
    cambia("        elif ev == ID_MIRAR\n",
           "        elif ev == ID_MIRAR\n            consulta = \"u:\"\n            actualizaciones()\n"
           "            mui_timer(4000, ID_TANDA)\n        elif ev == -12345\n")
    # la ventana de antes de empezar: los ajustes, "poner el nuevo"; Empezar a los 15 s (que salga en una captura)
    cambia('cf + tr(1670, ": poner el nuevo (el tuyo, al lado como .old)"), true))',
           'cf + tr(1670, ": poner el nuevo (el tuyo, al lado como .old)"), false))')
    cambia("    mui_set_enabled(bc, ds.length > 0)\n    # casi toda la pantalla: en 640 x 256 la lista, si no, enseña dos líneas\n"
           "    mui_window_size(w, 90, 90)\n    mui_window_modal(w)\n    mui_window_open(w)\n",
           "    mui_set_enabled(bc, ds.length > 0)\n    # casi toda la pantalla: en 640 x 256 la lista, si no, enseña dos líneas\n"
           "    mui_window_size(w, 90, 90)\n    mui_window_modal(w)\n    mui_window_open(w)\n"
           "    mui_timer(15000, ID_TD_EMPEZAR)\n    Print \"decisiones:\"\n    for t in ls\n        Print t\n    end\n")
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
    # y Hangar se cierra solo (refrescar() arma luego su temporizador): lo de después (ver5) mira el disco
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
    b = R / "build" / "punta5"
    b.mkdir(parents=True, exist_ok=True)
    compilar(R / "src" / "hangar.dash", b / "Hangar")
    compilar(R / "tests" / "punta" / "ver5.dash", b / "ver5")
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
        ("Hangar", "INSTALA tgordo SI DESTINO=RAM:P/"),
        ("Hangar", "INSTALA tlib SI DESTINO=RAM:P/"),
        ("Hangar", "INSTALA tconf SI DESTINO=RAM:P/"),
        ("Hangar", "INSTALA tdep SI DESTINO=RAM:P/"),
        ("Hangar", "INSTALA tmal SI DESTINO=RAM:P/"),
        ("ver5", "prep"),
        ("ver5", ""),
        ("HangarSolo", ""),
        ("ver5", ""),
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
        fotos = [(t, str(capturas / f"t{t:03d}.png")) for t in range(60, 600, 10)]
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
        (6, ["recibos: tgordo=1.0 tlib=1.0 tconf=1.0 tdep=1.0 tnuevo=(sin versión) tmal=1.0",
             "libs: [hangartanda.library 1.0 (1.11.26)]", "ajustes: [mis ajustes] old [-] new [-]"]),
        (7, ["decisiones:", "tlib: copiar a LIBS:hangartanda.library (tienes la 1.0, y trae la 1.1)",
             "[ ] RAM:P/TC/TC.prefs: poner el nuevo (el tuyo, al lado como .old)", "Nuevo:", "tnuevo 1.0 (hace falta)",
             "Actualizados (4):", "tgordo 1.0 -> 1.1", "tdep 1.0 -> 1.1",
             "Fallaron, y se deshizo lo suyo (1):", "tmal: Lo bajado no es lo que firmó Hangar"]),
        (8, ["recibos: tgordo=1.1 tlib=1.1 tconf=1.1 tdep=1.1 tnuevo=1.0 tmal=1.0",
             "disco: TG=gordo 1.1 TL=tl 1.1 TC=tc 1.1 TD=td 1.1 TN=tn 1.0 TM=tm 1.0",
             "libs: [hangartanda.library 1.1 (1.11.26)] old [hangartanda.library 1.0 (1.11.26)]",
             "ajustes: [de fabrica 1.1] old [mis ajustes] new [-]"]),
    ]
    fallos = 0
    for i, textos in esperado:
        o, r = salidas[i]
        for t in textos:
            if t not in o:
                print(f"FALLO paso {i} ({pasos[i][0]} {pasos[i][1]}): falta [{t}]")
                fallos += 1
    print("TODO BIEN" if fallos == 0 else f"{fallos} FALLOS")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())

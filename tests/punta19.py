#!/usr/bin/env python3
"""Cuatro fallos vistos el 2026-12-26, contra el servidor falso (tests/servers/falso.py), en un arranque del
A1200 emulado:

    flock /run/user/1000/dash-emu-red.lock python3 tests/punta19.py

1. INSTALA y ADOPTA cuando el servicio no contesta: se dice eso, no que el paquete no existe o no está en el índice.
2. Una orden sin su nombre (ADOPTA, INSTALA, QUITA...) dice que falta.
3. En la ventana, con Míos a la vista: lo quitado sale de la lista y al deshacer vuelve. Una copia que se maneja sola.
4. Un nombre que empieza por cifra (7zdec) no es el número de una ficha: se instalaba otro programa.
(Lo de Libs/xad en el disco, está en tests/test_versiones.dash.)
"""
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

R = Path(__file__).resolve().parent.parent
DASH = Path(os.environ.get("DASH", Path.home() / "Projects" / "FreeMEMLang"))
PUERTO = 47149
sys.path.insert(0, str(DASH / "tools"))
from emu_run import run_programs  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402
from cryptography.hazmat.primitives import serialization  # noqa: E402


def compilar(src, exe):
    opciones = os.environ.get("HANGAR_DASH_OPCIONES", "").split()
    r = subprocess.run([sys.executable, str(DASH / "dash")] + opciones + [str(src), "-o", str(exe)], capture_output=True, text=True,
                       env=dict(os.environ, PYTHONPATH=str(DASH)))
    if r.returncode:
        sys.exit(f"{src}: no compila\n{r.stdout}{r.stderr}")


def pub(n):
    return Ed25519PrivateKey.from_private_bytes(bytes([n]) * 32).public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()


def sola(destino):
    """Hangar de verdad, que al abrir va a Míos, quita el primero, deshace y cierra; escribe la lista cada vez"""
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
    # a cualquier pregunta, que sí
    m = re.search(r"\nfunc preguntar\((\w+): String, \w+: String\) -> Int\n", s)
    cambia(m.group(0), "\nfunc prueba_lista(que: String)\n    t = que + \":\"\n    for p in actuales\n        t = t + \" \" + p.nombre\n"
           "    end\n    Print t + \" (\" + str_from_int(mui_list_count(w_lista), 10) + \")\"\n    Print \"titulo: \" + mui_get_text(w_ventana)\nend\n"
           + m.group(0) + "    return 1\nend\n" + m.group(0).replace("preguntar(", "preguntar_de_verdad("))
    cambia("    while abierta\n        ev = 0\n",
           "    consulta = \"i:\"\n    instalados()\n    prueba_lista(\"antes\")\n    mui_set_value(w_lista, 0)\n    ver_ficha(0)\n"
           "    desinstalar()\n    prueba_lista(\"quitado\")\n    deshacer_ultima()\n    prueba_lista(\"deshecho\")\n    abierta = false\n"
           "    while abierta\n        ev = 0\n")
    p.write_text(s)
    return p


def main():
    b = R / "build" / "punta19"
    b.mkdir(parents=True, exist_ok=True)
    compilar(R / "src" / "hangar.dash", b / "Hangar")
    compilar(sola(b / "sola"), b / "HangarSolo")
    servidor = subprocess.Popen([sys.executable, str(R / "tests" / "servers" / "falso.py"), str(PUERTO)],
                                cwd=R / "tests" / "servers", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.5)
    pasos = [
        ("Hangar", "INSTALA sinficha SI DESTINO=RAM:P/"),
        ("Hangar", "ADOPTA sinficha SI DESTINO=RAM:P/"),
        ("Hangar", "INSTALA nohay SI DESTINO=RAM:P/"),
        ("Hangar", "INSTALA 9999 SI DESTINO=RAM:P/"),
        ("Hangar", "INSTALA 7041cosa SI DESTINO=RAM:P/"),
        ("Hangar", "ADOPTA"),
        ("Hangar", "INSTALL SI DESTINO=RAM:P/"),
        ("Hangar", "QUITA"),
        ("Hangar", "BUSCA"),
        ("Hangar", "INSTALA A SI DESTINO=RAM:P/"),
        ("Hangar", "INSTALA K SI DESTINO=RAM:P/"),
        ("HangarSolo", ""),
    ]

    def en_disco(hd):
        ss = hd / "S" / "Startup-Sequence"
        lineas = ss.read_text(encoding="latin-1").splitlines()
        i = next(k for k, l in enumerate(lineas) if l.startswith("DH0:p0"))
        lineas[i:i] = [f"SetEnv Hangar/servidor http://127.0.0.1:{PUERTO}/amiga/v1",
                       f"SetEnv Hangar/clave prueba0000000000 {pub(3)}", f"SetEnv Hangar/raiz {pub(5)}",
                       "SetEnv Hangar/destino RAM:P/", "SetEnv Hangar/escaneado si"]
        ss.write_text("\n".join(lineas) + "\n", encoding="latin-1")

    try:
        res = run_programs([str(b / p) for p, _ in pasos], args=[a for _, a in pasos], timeout=900,
                           system=os.environ.get("DASH_EMU_SYS_MUI"), on_disk=en_disco,
                           extra_config="bsdsocket_library = 1\nuae_cpu_speed = max\nuae_cycle_exact = false\n")
    finally:
        servidor.terminate()
    salidas = [(r.output or "", r.rc) for r in res]
    for (p, a), (o, rc) in zip(pasos, salidas):
        print(f"=== {p} {a}  (rc {rc})\n{o.rstrip()}")
    # (textos que tienen que salir, y textos que no)
    esperado = [
        (0, 10, ["No se pudo preguntar a Hangar: "], ["índice firmado", "No hay ningún paquete"]),
        (1, 10, ["No se pudo preguntar a Hangar: "], ["índice firmado", "No hay ningún paquete"]),
        (2, 10, ["No hay ningún paquete que se llame nohay"], ["No se pudo preguntar"]),
        (3, 10, ["No hay ningún paquete que se llame 9999"], ["No se pudo preguntar"]),
        (4, 10, ["No hay ningún paquete que se llame 7041cosa"], ["Corto", "instalado en"]),
        (5, 10, ["Falta el nombre después de ADOPTA"], ["falta q"]),
        (6, 10, ["Falta el nombre después de INSTALL"], ["falta q"]),
        (7, 10, ["Falta el nombre después de QUITA"], ["no está instalado"]),
        (8, 10, ["Falta el texto después de BUSCA"], ["falta q"]),
        (9, 0, ["A 1.0 instalado en RAM:P/"], []),
        (10, 0, ["K 1.0 instalado en RAM:P/"], []),
        # con A se van b y c, que solo hacían falta para él
        (11, None, ["antes: A b c K (4)", "quitado: K (1)", "- A quitado, y 2 más", "deshecho: A b c K (4)", "- Deshecho: Quitar A"], []),
    ]
    fallos = 0
    for i, rc, si, no in esperado:
        o, r = salidas[i]
        for t in si:
            if t not in o:
                print(f"FALLO paso {i} ({pasos[i][1]}): falta [{t}]")
                fallos += 1
        for t in no:
            if t in o:
                print(f"FALLO paso {i} ({pasos[i][1]}): sobra [{t}]")
                fallos += 1
        if rc is not None and r != rc:
            print(f"FALLO paso {i} ({pasos[i][1]}): rc {r}, se esperaba {rc}")
            fallos += 1
    print("TODO BIEN" if fallos == 0 else f"{fallos} FALLOS")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""ADOPTA (petición 5 de distro32): apuntar en Hangar lo que puso en el disco otro instalador, desde el Shell, contra
el servidor falso (tests/servers/falso.py), en un arranque del A1200 emulado:

    flock /run/user/1000/dash-emu-red.lock python3 tests/punta9.py

Sin nada en el disco no apunta nada; sin SI dice lo que encontró y no apunta; con SI apunta lo encontrado (en su sitio,
en otro cajón por nombre y CRC, en LIBS:) y nada más; otra vez, ya lo está; VERIFICA lo da por bueno; QUITA borra lo
suyo y deja lo del sistema; con el programa cambiado (no cuadra con ninguna versión), no apunta nada.
"""
import os
import subprocess
import sys
import time
from pathlib import Path

R = Path(__file__).resolve().parent.parent
DASH = Path(os.environ.get("DASH", Path.home() / "Projects" / "FreeMEMLang"))
PUERTO = 47139
sys.path.insert(0, str(DASH / "tools"))
from emu_run import run_programs  # noqa: E402
sys.path.insert(0, str(R / "tests" / "servers"))


def compilar(src, exe):
    opciones = os.environ.get("HANGAR_DASH_OPCIONES", "").split()
    r = subprocess.run([sys.executable, str(DASH / "dash")] + opciones + [str(src), "-o", str(exe)], capture_output=True, text=True,
                       env=dict(os.environ, PYTHONPATH=str(DASH)))
    if r.returncode:
        sys.exit(f"{src}: no compila\n{r.stdout}{r.stderr}")


def main():
    b = R / "build" / "punta9"
    b.mkdir(parents=True, exist_ok=True)
    compilar(R / "src" / "hangar.dash", b / "Hangar")
    compilar(R / "tests" / "punta" / "ver9.dash", b / "ver9")
    # la clave pública de prueba del servidor falso
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization
    publica = Ed25519PrivateKey.from_private_bytes(bytes([3]) * 32).public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    raiz = Ed25519PrivateKey.from_private_bytes(bytes([5]) * 32).public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    servidor = subprocess.Popen([sys.executable, str(R / "tests" / "servers" / "falso.py"), str(PUERTO)],
                                cwd=R / "tests" / "servers", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.5)
    pasos = [
        ("Hangar", "ADOPTA adoptame SI DESTINO=RAM:Nada/"),
        ("ver9", "prep"),
        ("Hangar", "ADOPTA adoptame DESTINO=RAM:W/"),
        ("Hangar", "ADOPTA adoptame SI DESTINO=RAM:W"),
        ("ver9", ""),
        ("Hangar", "ADOPTA adoptame SI"),
        ("Hangar", "VERIFICA SI"),
        ("Hangar", "QUITA adoptame SI"),
        ("ver9", ""),
        ("Hangar", "ADOPTA noexiste SI"),
        ("ver9", "prep"),
        ("ver9", "cambia"),
        ("Hangar", "ADOPTA adoptame SI DESTINO=RAM:W/"),
        ("ver9", ""),
    ]

    def en_disco(hd):
        ss = hd / "S" / "Startup-Sequence"
        lineas = ss.read_text(encoding="latin-1").splitlines()
        i = next(k for k, l in enumerate(lineas) if l.startswith("DH0:p0"))
        lineas[i:i] = [f"SetEnv Hangar/servidor http://127.0.0.1:{PUERTO}/amiga/v1",
                       f"SetEnv Hangar/clave prueba0000000000 {publica}",
                       f"SetEnv Hangar/raiz {raiz}"]
        ss.write_text("\n".join(lineas) + "\n", encoding="latin-1")

    try:
        res = run_programs([str(b / p) for p, _ in pasos], args=[a for _, a in pasos], timeout=1500,
                           system=os.environ.get("DASH_EMU_SYS_MUI") or os.environ.get("DASH_EMU_SYS"),
                           extra_config="bsdsocket_library = 1\n", on_disk=en_disco)
    finally:
        servidor.terminate()
    salidas = [(r.output or "", r.rc) for r in res]
    for (p, a), (o, rc) in zip(pasos, salidas):
        print(f"=== {p} {a}  (rc {rc})\n{o.rstrip()}")
    esperado = [
        (0, 5, ["No hay nada de adoptame en RAM:Nada/"]),
        (1, None, ["preparado"]),
        (2, 5, ["adoptame 1.0: 4 ficheros suyos en el disco (1 en el sistema); no están: 1.",
                "Sin SI: No"]),
        (3, 0, ["adoptame apuntado en Hangar: 4 ficheros"]),
        (4, None, ["AD=si leeme=si prefs=si lib=si recibo 1.0 adoptado 4 en RAM:W/ lib=si leeme=si"]),
        (5, 0, ["adoptame ya está apuntado en Hangar"]),
        (6, 0, ["1 programa verificado: todo bien"]),
        (7, 0, ["adoptame quitado"]),
        (8, None, ["AD=no leeme=no prefs=no lib=si recibo=no"]),
        (9, 10, ["No hay ningún paquete que se llame noexiste"]),
        (12, 5, ["Lo que hay de adoptame no es igual a ninguna de sus últimas versiones (1 fichero distinto): no se apunta. Con INSTALA se pone la última encima."]),
        (13, None, ["AD=si leeme=si prefs=si lib=si recibo=no"]),
    ]
    fallos = 0
    for i, rc, textos in esperado:
        o, r = salidas[i]
        for t in textos:
            if t not in o:
                print(f"FALLO paso {i} ({pasos[i][1]}): falta [{t}]")
                fallos += 1
        if rc is not None and r != rc:
            print(f"FALLO paso {i} ({pasos[i][1]}): rc {r}, se esperaba {rc}")
            fallos += 1
    print("TODO BIEN" if fallos == 0 else f"{fallos} FALLOS")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())

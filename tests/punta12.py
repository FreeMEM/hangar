#!/usr/bin/env python3
"""Remove (petición 16 de distro32): al quitar un paquete se ejecutan sus órdenes Remove antes de borrar nada, con
sus asignaciones puestas; si una falla, se dice y se quita igual. Y su asignación no deja el cajón vacío y en uso, pero
las que el usuario u otro programa pusieron con el mismo nombre se quedan. Desde el Shell, contra el servidor falso, en un
arranque del A1200 emulado con un Workbench entero (C:Execute, C:Delete, C:Copy):

    flock /run/user/1000/dash-emu-red.lock python3 tests/punta12.py
"""
import os
import subprocess
import sys
import time
from pathlib import Path

R = Path(__file__).resolve().parent.parent
DASH = Path(os.environ.get("DASH", Path.home() / "Projects" / "FreeMEMLang"))
PUERTO = 47142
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
    b = R / "build" / "punta12"
    b.mkdir(parents=True, exist_ok=True)
    compilar(R / "src" / "hangar.dash", b / "Hangar")
    compilar(R / "tests" / "punta" / "ver12.dash", b / "ver12")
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
        ("ver12", "prep"),
        ("Hangar", "INSTALA qq SI DESTINO=RAM:Q/"),
        ("ver12", ""),
        ("Hangar", "QUITA qq SI"),
        ("ver12", ""),
        ("Hangar", "INSTALA asig SI DESTINO=RAM:Q/"),
        ("ver12", "suma"),
        ("Hangar", "QUITA asig SI"),
        ("ver12", "asig"),
        ("Hangar", "INSTALA asig SI DESTINO=RAM:Q/"),
        ("ver12", "ajena"),
        ("Hangar", "QUITA asig SI"),
        ("ver12", "asig"),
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
                           system=os.environ.get("DASH_EMU_SYS_COMPLETO") or os.environ.get("DASH_EMU_SYS"),
                           extra_config="bsdsocket_library = 1\n", on_disk=en_disco)
    finally:
        servidor.terminate()
    salidas = [(r.output or "", r.rc) for r in res]
    for (p, a), (o, rc) in zip(pasos, salidas):
        print(f"=== {p} {a}  (rc {rc})\n{o.rstrip()}")
    esperado = [
        (1, 0, ["qq 1.0 instalado"]),
        (2, None, ["icono=si qq=si recibo=si remove=2 cajon=si"]),
        (3, 0, ["Antes de quitar qq: Execute QQDIR:Quitar", 'Antes de quitar qq: Execute "RAM:Q/QQ/Falla"',
                'No salió bien (Execute "RAM:Q/QQ/Falla"): se quita igual', "qq quitado"]),
        (4, None, ["icono=no qq=no recibo=no remove=0 cajon=no"]),
        # su asignación no deja el cajón en uso, y de ASDIR: solo se quita su carpeta
        (6, None, ["antes: suyo=si otro=si"]),
        (7, 0, ["asig quitado"]),
        (8, None, ["queda: cajon=no otro=si"]),
        (10, None, ["antes: suyo=no otro=si"]),
        (11, 0, ["asig quitado"]),
        (12, None, ["queda: cajon=no otro=si"]),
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

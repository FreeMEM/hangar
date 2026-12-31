#!/usr/bin/env python3
"""QUITA con el programa en marcha (lo vio distro32 con Trasfondo, 2026-12-08), desde el Shell, contra el servidor
falso (tests/servers/falso.py), en un arranque del A1200 emulado con Workbench entero (C:Execute y C:Wait):

    DASH_EMU_SYS_COMPLETO=~/.cache/dash-emu/sys31completo flock /run/user/1000/dash-emu-red.lock python3 tests/punta15.py

Un guion en segundo plano espera a que exista el cajón de vv y entra en él (CD), como el PROGDIR: de un programa en
marcha. QUITA borra los ficheros, pero el cajón vacío no se puede borrar: lo dice y sale con 5 (antes, 0 y nada).
"""
import os
import subprocess
import sys
from pathlib import Path

R = Path(__file__).resolve().parent.parent
DASH = Path(os.environ.get("DASH", Path.home() / "Projects" / "FreeMEMLang"))
PUERTO = 47145
sys.path.insert(0, str(DASH / "tools"))
from emu_run import run_programs  # noqa: E402
sys.path.insert(0, str(R / "tests" / "servers"))
from arranca import arrancar  # noqa: E402


def compilar(src, exe):
    opciones = os.environ.get("HANGAR_DASH_OPCIONES", "").split()
    r = subprocess.run([sys.executable, str(DASH / "dash")] + opciones + [str(src), "-o", str(exe)], capture_output=True, text=True,
                       env=dict(os.environ, PYTHONPATH=str(DASH)))
    if r.returncode:
        sys.exit(f"{src}: no compila\n{r.stdout}{r.stderr}")


def main():
    b = R / "build" / "punta15"
    b.mkdir(parents=True, exist_ok=True)
    compilar(R / "src" / "hangar.dash", b / "Hangar")
    compilar(R / "tests" / "punta" / "espera.dash", b / "espera")
    sistema = os.environ.get("DASH_EMU_SYS_COMPLETO") or sys.exit("hace falta DASH_EMU_SYS_COMPLETO (Workbench entero)")
    # la clave pública de prueba del servidor falso
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization
    publica = Ed25519PrivateKey.from_private_bytes(bytes([3]) * 32).public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    raiz = Ed25519PrivateKey.from_private_bytes(bytes([5]) * 32).public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    servidor = arrancar(PUERTO)
    pasos = [
        ("Hangar", "INSTALA vv SI DESTINO=RAM:V/"),
        ("espera", ""),     # que "retener", que mira una vez por segundo, entre en el cajón antes de quitarlo
        ("Hangar", "QUITA vv SI"),
        ("Hangar", "LISTA"),
    ]

    def en_disco(hd):
        ss = hd / "S" / "Startup-Sequence"
        lineas = ss.read_text(encoding="latin-1").splitlines()
        i = next(k for k, l in enumerate(lineas) if l.startswith("DH0:p0"))
        lineas[i:i] = [f"SetEnv Hangar/servidor http://127.0.0.1:{PUERTO}/amiga/v1",
                       f"SetEnv Hangar/clave prueba0000000000 {publica}",
                       f"SetEnv Hangar/raiz {raiz}"]
        ss.write_text("\n".join(lineas) + "\n", encoding="latin-1")
        # el programa en marcha: entra en su cajón en cuanto existe y se queda
        (hd / "retener").write_text("Lab a\nIf EXISTS RAM:V/VV\n  CD RAM:V/VV\n  Wait 900\nEndIf\nWait 1\nSkip a BACK\n",
                                    encoding="latin-1")

    try:
        res = run_programs([str(b / p) for p, _ in pasos], args=[a for _, a in pasos], timeout=1500,
                           system=sistema, background=[(str(Path(sistema) / "C" / "Execute"), "DH0:retener")],
                           extra_config="bsdsocket_library = 1\nuae_cycle_exact = false\n", on_disk=en_disco)
    finally:
        servidor.terminate()
    salidas = [(r.output or "", r.rc) for r in res]
    for (p, a), (o, rc) in zip(pasos, salidas):
        print(f"=== {p} {a}  (rc {rc})\n{o.rstrip()}")
    esperado = [
        (0, 0, ["vv 1.1 instalado"]),
        (2, 5, ["vv quitado", "Queda en uso, vacío (bórralo tras reiniciar): RAM:V/VV"]),
        (3, 0, []),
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
    if "vv 1.1" in salidas[3][0]:
        print("FALLO paso 3: vv sigue en la lista")
        fallos += 1
    print("TODO BIEN" if fallos == 0 else f"{fallos} FALLOS")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())

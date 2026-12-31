#!/usr/bin/env python3
"""INSTALA por el nombre del manifiesto cuando en el catálogo se llama de otra forma (Dash: "dash-lang"), e INSTALA hangar
(el de su autor, no la copia vieja de Aminet, que sale antes al buscar), desde el Shell,
contra el servidor falso (tests/servers/falso.py), en un arranque del A1200 emulado:

    flock /run/user/1000/dash-emu-red.lock python3 tests/punta18.py
"""
import os
import subprocess
import sys
from pathlib import Path

R = Path(__file__).resolve().parent.parent
DASH = Path(os.environ.get("DASH", Path.home() / "Projects" / "FreeMEMLang"))
PUERTO = 47148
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
    b = R / "build" / "punta18"
    b.mkdir(parents=True, exist_ok=True)
    compilar(R / "src" / "hangar.dash", b / "Hangar")
    # la clave pública de prueba del servidor falso
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization
    publica = Ed25519PrivateKey.from_private_bytes(bytes([3]) * 32).public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    raiz = Ed25519PrivateKey.from_private_bytes(bytes([5]) * 32).public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    # (FALSO_CORTA: cada consulta llega cortada la primera vez y Hangar la repite; las descargas, enteras)
    servidor = arrancar(PUERTO, FALSO_HANGAR="2", FALSO_CORTA="1")
    pasos = [
        ("Hangar", "INSTALA CORTO SI DESTINO=RAM:V/"),
        ("Hangar", "LISTA"),
        ("Hangar", "INSTALA nohay SI DESTINO=RAM:V/"),
        ("Hangar", "INSTALA ../ficha/7041 SI DESTINO=RAM:V/"),
        ("Hangar", "INSTALA hangar SI DESTINO=RAM:V/"),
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
                           extra_config="bsdsocket_library = 1\nuae_cycle_exact = false\n", on_disk=en_disco)
    finally:
        servidor.terminate()
    salidas = [(r.output or "", r.rc) for r in res]
    for (p, a), (o, rc) in zip(pasos, salidas):
        print(f"=== {p} {a}  (rc {rc})\n{o.rstrip()}")
    esperado = [
        (0, 0, ["Corto 1.0 instalado en RAM:V/"]),
        (1, 0, ["Corto 1.0"]),
        (2, 10, ["No hay ningún paquete que se llame nohay"]),
        (3, 10, ["No hay ningún paquete que se llame ../ficha/7041"]),
        (4, 0, ["angar 99.0 instalado en RAM:V/"]),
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

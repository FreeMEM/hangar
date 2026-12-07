#!/usr/bin/env python3
"""Las fuentes propias (src/fuentes.dash; lo pidió Ferrán García), de punta a punta: el Hangar de verdad, desde el
Shell, contra un GitHub falso (tests/servers/falso.py, /gh/), en un solo arranque del A1200 emulado:

    flock /run/user/1000/dash-emu-red.lock python3 tests/punta8.py

Añadir una fuente avisa de que no pasa por los controles de Hangar (sin SI no se añade); instalar también (sin SI no
se instala); se salta el borrador, la "nightly" y las de prueba, y se elige el .lha de 68k; se instala con la huella de GitHub o, si
no la da, con la que se calcula; Actualizar todo trae la versión nueva de GitHub; quitar la fuente deja lo instalado.
Y al servicio de Hangar no se le pregunta nunca por nada de estas fuentes.
"""
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

R = Path(__file__).resolve().parent.parent
DASH = Path(os.environ.get("DASH", Path.home() / "Projects" / "FreeMEMLang"))
PUERTO = 47138
sys.path.insert(0, str(DASH / "tools"))
from emu_run import run_programs  # noqa: E402


def compilar(src, exe):
    opciones = os.environ.get("HANGAR_DASH_OPCIONES", "").split()
    r = subprocess.run([sys.executable, str(DASH / "dash")] + opciones + [str(src), "-o", str(exe)], capture_output=True, text=True,
                       env=dict(os.environ, PYTHONPATH=str(DASH)))
    if r.returncode:
        sys.exit(f"{src}: no compila\n{r.stdout}{r.stderr}")


def main():
    b = R / "build" / "punta8"
    b.mkdir(parents=True, exist_ok=True)
    compilar(R / "src" / "hangar.dash", b / "Hangar")
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization
    publica = Ed25519PrivateKey.from_private_bytes(bytes([3]) * 32).public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    registro = Path(tempfile.mkdtemp()) / "registro.txt"
    servidor = subprocess.Popen([sys.executable, str(R / "tests" / "servers" / "falso.py"), str(PUERTO)],
                                cwd=R / "tests" / "servers", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                env=dict(os.environ, FALSO_REGISTRO=str(registro)))
    time.sleep(1.5)
    pasos = [
        "FUENTE AÑADE https://github.com/Ferran/Lupa2",
        "FUENTE AÑADE https://github.com/Ferran/Lupa2 SI",
        "FUENTE AÑADE Ferran/SinHuella SI",
        "FUENTE AÑADE ferran/lupa2 SI",
        "FUENTE",
        "FUENTE INSTALA Ferran/Lupa2 DESTINO=RAM:P/",
        "FUENTE INSTALA Ferran/Lupa2 SI DESTINO=RAM:P/",
        "LISTA",
        "ACTUALIZA SI",
        "FUENTE INSTALA Ferran/SinHuella SI DESTINO=RAM:P/",
        "FUENTE INSTALA Ferran/Nadie SI",
        "FUENTE QUITA Ferran/Lupa2",
        "ACTUALIZA SI",
        "LISTA",
        "FUENTE",
        "FUENTE AÑADE Ferran/Grande SI",
        "FUENTE INSTALA Ferran/Grande SI DESTINO=RAM:P/ MEMORIA=1024",
        "FUENTE INSTALA Ferran/Grande SI DESTINO=RAM:P/",
    ]

    def en_disco(hd):
        ss = hd / "S" / "Startup-Sequence"
        lineas = ss.read_text(encoding="latin-1").splitlines()
        i = next(k for k, l in enumerate(lineas) if l.startswith("DH0:p0"))
        # el sistema mínimo del emulador no tiene ENVARC: (donde se guardan las fuentes)
        lineas[i:i] = ["MakeDir RAM:EnvArc", "Assign ENVARC: RAM:EnvArc", f"SetEnv Hangar/servidor http://127.0.0.1:{PUERTO}/amiga/v1",
                       f"SetEnv Hangar/clave prueba0000000000 {publica}",
                       f"SetEnv Hangar/github http://127.0.0.1:{PUERTO}/gh"]
        ss.write_text("\n".join(lineas) + "\n", encoding="latin-1")

    try:
        res = run_programs([str(b / "Hangar")] * len(pasos), args=pasos, timeout=1500,
                           system=os.environ.get("DASH_EMU_SYS_MUI") or os.environ.get("DASH_EMU_SYS"),
                           extra_config="bsdsocket_library = 1\n", on_disk=en_disco)
    finally:
        servidor.terminate()
    salidas = [(r.output or "", r.rc) for r in res]
    for a, (o, rc) in zip(pasos, salidas):
        print(f"=== Hangar {a}  (rc {rc})\n{o.rstrip()}")
    esperado = [
        (0, 5, ["no pasa por los\ncontroles de Hangar", "ni siquiera esos controles garantizan"]),
        (1, 0, ["Fuente añadida: Ferran/Lupa2"]),
        (2, 0, ["Fuente añadida: Ferran/SinHuella"]),
        (3, 10, ["ya está en tus fuentes"]),
        (4, 0, ["Ferran/Lupa2   sin instalar", "Ferran/SinHuella   sin instalar"]),
        (5, 5, ["directo de GitHub", "lupa2 (ferran/lupa2)", "tampoco"]),
        (6, 0, ["lupa2 1.0"]),
        (7, 0, ["lupa2 1.0"]),
        (8, 0, ["directo de GitHub", "1.1"]),
        (9, 0, ["sinhuella 2"]),
        (10, 10, ["no está en tus fuentes propias"]),
        (11, 0, ["Fuente quitada"]),
        (12, None, ["ya no está en tus fuentes propias"]),
        (13, 0, ["lupa2 1.1", "sinhuella 2"]),
        (14, 0, ["Ferran/SinHuella   instalado: sinhuella 2"]),
        # sin memoria para RAM: (de una fuente propia no se sabe lo que ocupa hasta descomprimirla): se para limpio
        (16, 5, ["No hay memoria para instalarlo en RAM:", "todo está como antes"]),
        (17, 0, ["grande 1 instalado"]),
    ]
    fallos = 0
    for i, rc, textos in esperado:
        o, r = salidas[i]
        for t in textos:
            if t not in o:
                print(f"FALLO paso {i} ({pasos[i]}): falta [{t}]")
                fallos += 1
        if rc is not None and r != rc:
            print(f"FALLO paso {i} ({pasos[i]}): rc {r}, se esperaba {rc}")
            fallos += 1
    if "Lupa2-PPC" in " ".join(o for o, _ in salidas):
        print("FALLO: eligió el .lha de PPC")
        fallos += 1
    # al servicio, nada de las fuentes propias
    pedido = registro.read_text(encoding="latin-1") if registro.exists() else ""
    print("=== lo pedido al servidor\n" + pedido.rstrip())
    for l in pedido.splitlines():
        if not l.startswith("GET /gh/") and ("lupa2" in l.lower() or "sinhuella" in l.lower() or "/descargado/" in l):
            print(f"FALLO: al servicio se le preguntó por una fuente propia: {l}")
            fallos += 1
    if "noche" in pedido or "3.0b1" in pedido:
        print("FALLO: bajó una release de prueba habiendo una normal")
        fallos += 1
    if "GET /gh/dl/Lupa2-68k-1.1.lha" not in pedido:
        print("FALLO: no se bajó la 1.1 de GitHub")
        fallos += 1
    print("TODO BIEN" if fallos == 0 else f"{fallos} FALLOS")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())

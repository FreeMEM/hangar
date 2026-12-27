#!/usr/bin/env python3
"""El freno de AmigaOS 4 y MorphOS (PPC_PLAN, E2), desde el Shell, contra el servidor falso
(tests/servers/falso.py), en el A1200 emulado haciéndose pasar por ellos con SISTEMA=:

    flock /run/user/1000/dash-emu-red.lock python3 tests/punta17.py [--mutante]

Lo que va a los cajones del sistema (Install: system, Choice, un guion de Installer) no se instala ni se baja, ni deja
lo que necesitaba; lo que va a su cajón, sí. Sin SISTEMA= (AmigaOS 3), todo como siempre. --mutante quita el freno y
la prueba tiene que fallar.
"""
import os
import subprocess
import sys
import time
from pathlib import Path

R = Path(__file__).resolve().parent.parent
DASH = Path(os.environ.get("DASH", Path.home() / "Projects" / "FreeMEMLang"))
PUERTO = 47147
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
    b = R / "build" / "punta17"
    b.mkdir(parents=True, exist_ok=True)
    fuente = R / "src" / "hangar.dash"
    if "--mutante" in sys.argv:
        fuente = R / "src" / "_punta17_mutante.dash"
        t = (R / "src" / "hangar.dash").read_text(encoding="utf-8")
        a = 'if maquina_ppc() != "" and toca_el_sistema(f)'
        assert t.count(a) == 1
        fuente.write_text(t.replace(a, "if false").replace('    if maquina_ppc() != ""\n        return false ', '    if false\n        return false '), encoding="utf-8")
    try:
        compilar(fuente, b / "Hangar")
    finally:
        if "--mutante" in sys.argv:
            fuente.unlink()
    compilar(R / "tests" / "punta" / "ver17.dash", b / "ver17")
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
        ("Hangar", "INSTALA conlib1 SI DESTINO=RAM:P/ SISTEMA=AmigaOS_4"),
        ("Hangar", "INSTALA varlib SI DESTINO=RAM:P/ SISTEMA=MorphOS"),
        ("Hangar", "INSTALA conguion SI DESTINO=RAM:P/ SISTEMA=AmigaOS_4"),
        ("Hangar", "INSTALA eqlib SI DESTINO=RAM:P/ SISTEMA=AmigaOS_4"),
        ("Hangar", "INSTALA eqdos SI DESTINO=RAM:P/ SISTEMA=AmigaOS_4"),
        ("ver17", ""),
        ("Hangar", "LISTA"),
        ("Hangar", "INSTALA conlib1 SI DESTINO=RAM:P/"),
        ("ver17", ""),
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
        res = run_programs([str(b / p) for p, _ in pasos], args=[a for _, a in pasos], timeout=900,
                           extra_config="bsdsocket_library = 1\n", on_disk=en_disco)
    finally:
        servidor.terminate()
    salidas = [(r.output or "", r.rc) for r in res]
    for (p, a), (o, rc) in zip(pasos, salidas):
        print(f"=== {p} {a}  (rc {rc})\n{o.rstrip()}")
    no = "no se instala: pone cosas de 68k en los cajones del sistema, y {} tiene las suyas."
    esperado = [
        (0, None, ["conlib1 " + no.format("AmigaOS 4")]),
        (1, None, ["varlib " + no.format("MorphOS")]),
        (2, None, ["conguion " + no.format("AmigaOS 4")]),
        (3, None, ["eqlib " + no.format("AmigaOS 4")]),
        (4, 0, ["eqdos 1.0 instalado"]),
        # lo que eqlib necesitaba (eqdep) tampoco se queda
        (5, 0, ["conlib1 no", "hangarprueba no", "vprueba no", "hangareq no", "eqdep no", "eqdos si"]),
        (6, 0, []),
        (7, 0, ["conlib1 1.0 instalado"]),
        (8, 0, ["conlib1 si", "hangarprueba si"]),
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
    for i in (0, 1, 2, 3):
        if salidas[i][1] == 0:
            print(f"FALLO paso {i}: rc 0 sin instalar nada")
            fallos += 1
    print("\nTODO BIEN" if not fallos else f"\n{fallos} FALLOS")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())

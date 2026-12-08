#!/usr/bin/env python3
"""El lote sin conexión (petición 3 de Órbita; docs/FORMATO_PAQUETES.md del servicio, "El lote sin conexión"), desde
el Shell, contra el servidor falso (tests/servers/falso.py), en un arranque del A1200 emulado:

    flock /run/user/1000/dash-emu-red.lock python3 tests/punta14.py

tools/hacer_lote.py hace el lote desde el servidor falso (xprog con lo que necesita y recomienda, uu 1.0, malo, que
llega tocado, y rot, firmado con la clave que solo trae el keys, sin su paquete). Luego, sin preguntar a la red:
xprog e uu se instalan del lote; malo no (su firma no casa); rot no (falta el paquete). Con red, ACTUALIZA pone uu a
la 1.1. uu va con LOTE="SYS:Mi Lote": comillas y espacio. El registro del servidor dice que lo del lote no se pidió a la red.
"""
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

R = Path(__file__).resolve().parent.parent
DASH = Path(os.environ.get("DASH", Path.home() / "Projects" / "FreeMEMLang"))
PUERTO = 47144
sys.path.insert(0, str(DASH / "tools"))
from emu_run import run_programs  # noqa: E402


def compilar(src, exe):
    opciones = os.environ.get("HANGAR_DASH_OPCIONES", "").split()
    r = subprocess.run([sys.executable, str(DASH / "dash")] + opciones + [str(src), "-o", str(exe)], capture_output=True, text=True,
                       env=dict(os.environ, PYTHONPATH=str(DASH)))
    if r.returncode:
        sys.exit(f"{src}: no compila\n{r.stdout}{r.stderr}")


def main():
    b = R / "build" / "punta14"
    b.mkdir(parents=True, exist_ok=True)
    compilar(R / "src" / "hangar.dash", b / "Hangar")
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization
    publica = Ed25519PrivateKey.from_private_bytes(bytes([3]) * 32).public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    raiz = Ed25519PrivateKey.from_private_bytes(bytes([5]) * 32).public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    registro = b / "registro"
    registro.write_text("")
    servidor = subprocess.Popen([sys.executable, str(R / "tests" / "servers" / "falso.py"), str(PUERTO)],
                                cwd=R / "tests" / "servers", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                env=dict(os.environ, FALSO_REGISTRO=str(registro)))
    time.sleep(1.5)
    lote = b / "Lote"
    shutil.rmtree(lote, ignore_errors=True)
    try:
        r = subprocess.run([sys.executable, str(R / "tools" / "hacer_lote.py"), "--servidor", f"http://127.0.0.1:{PUERTO}",
                            "-o", str(lote), "main:xprog", "main:uu", "main:malo", "main:rot"],
                           capture_output=True, text=True)
        print(r.stdout + r.stderr)
        # rot, sin su paquete
        for p in (lote / "Packages").glob("8011.lha"):
            p.unlink()
        registro.write_text("")
        pasos = [
            ("Hangar", "INSTALA xprog SI LOTE=SYS:Lote DESTINO=RAM:X/"),
            ("Hangar", 'INSTALA uu SI LOTE="SYS:Mi Lote" DESTINO="RAM:X/"'),
            ("Hangar", "INSTALA malo SI LOTE=SYS:Lote DESTINO=RAM:X/"),
            ("Hangar", "INSTALA rot SI LOTE=SYS:Lote DESTINO=RAM:X/"),
            ("Hangar", "LISTA"),
            ("Hangar", "ACTUALIZA SI"),
            ("Hangar", "LISTA"),
        ]

        def en_disco(hd):
            shutil.copytree(lote, hd / "Lote")
            shutil.copytree(lote, hd / "Mi Lote")       # con comillas y un espacio (lo vio distro32)
            ss = hd / "S" / "Startup-Sequence"
            lineas = ss.read_text(encoding="latin-1").splitlines()
            i = next(k for k, l in enumerate(lineas) if l.startswith("DH0:p0"))
            lineas[i:i] = [f"SetEnv Hangar/servidor http://127.0.0.1:{PUERTO}/amiga/v1",
                           f"SetEnv Hangar/clave prueba0000000000 {publica}",
                           f"SetEnv Hangar/raiz {raiz}"]
            ss.write_text("\n".join(lineas) + "\n", encoding="latin-1")

        res = run_programs([str(b / p) for p, _ in pasos], args=[a for _, a in pasos], timeout=1500,
                           system=os.environ.get("DASH_EMU_SYS_MUI") or os.environ.get("DASH_EMU_SYS"),
                           extra_config="bsdsocket_library = 1\n", on_disk=en_disco)
    finally:
        servidor.terminate()
    salidas = [(r.output or "", r.rc) for r in res]
    for (p, a), (o, rc) in zip(pasos, salidas):
        print(f"=== {p} {a}  (rc {rc})\n{o.rstrip()}")
    pedido = registro.read_text()
    print("=== registro del servidor\n" + pedido)
    esperado = [
        (0, 0, ["xprog 1.0 instalado"]),
        (1, 0, ["uu 1.0 instalado"]),
        (2, 5, ["Respuestas del lote que no se comprueban (no se usan): 1"]),
        (3, 5, ["no está en el lote"]),
        (4, 0, ["xprog 1.0", "ww 1.0", "rr 1.0", "uu 1.0"]),
        (5, 0, ["uu"]),
        (6, 0, ["uu 1.1"]),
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
    for n in ("name=xprog", "name=ww", "name=rr", "name=malo", "name=rot", "/punta2/8001", "/punta2/8003", "/punta2/8004", "/punta2/8008"):
        if n in pedido:
            print(f"FALLO: se pidió a la red {n}")
            fallos += 1
    print("TODO BIEN" if fallos == 0 else f"{fallos} FALLOS")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())

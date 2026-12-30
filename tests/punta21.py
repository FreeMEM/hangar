#!/usr/bin/env python3
"""C6: "Actualizar todo" también pone al día las librerías sueltas del sistema (la pregunta system del servicio, S4),
salvo un fichero retenido; lo del sistema operativo solo se dice. Desde el Shell, contra el servidor falso
(tests/servers/falso.py), en un arranque del A1200 emulado:

    flock /run/user/1000/dash-emu-red.lock python3 tests/punta21.py

HANGAR_MAQUINA=32 lo hace en AmigaOS 3.2 ($DASH_KICKSTART_32, $DASH_EMU_SYS_32, con el Workbench) y
HANGAR_MAQUINA=coffin en una copia del disco de Coffin ($DASH_EMU_DISK_COFFIN, que no se toca).

En el disco, antes: LIBS:c6prueba.library 2.1 y LIBS:c6retenida.library 1.0. El servidor dice que hay 2.5 (en c6nueva)
y 1.5 (en c6ret), que la asl.library es del sistema operativo y hay 48.1, y que la c6otra.library 3.0
solo la lleva dentro otro programa (c6prog: se dice, no se instala); de la c6muda.library no dice si c6prog es su
paquete, como un servicio viejo: tampoco se instala. Se retiene c6retenida y ACTUALIZA instala
c6nueva (2.1 -> 2.5), no c6ret, y dice lo de asl.library sin tocarla. Al final, ya suelta, en AmigaOS 4 (SISTEMA=)
ACTUALIZA no mira ni pone nada del sistema.
"""
import os
import subprocess
import sys
import time
from pathlib import Path

R = Path(__file__).resolve().parent.parent
DASH = Path(os.environ.get("DASH", Path.home() / "Projects" / "FreeMEMLang"))
PUERTO = 47151
sys.path.insert(0, str(DASH / "tools"))
from emu_run import run_programs, MACHINES  # noqa: E402
sys.path.insert(0, str(R / "tests" / "servers"))


def compilar(src, exe):
    opciones = os.environ.get("HANGAR_DASH_OPCIONES", "").split()
    r = subprocess.run([sys.executable, str(DASH / "dash")] + opciones + [str(src), "-o", str(exe)], capture_output=True, text=True,
                       env=dict(os.environ, PYTHONPATH=str(DASH)))
    if r.returncode:
        sys.exit(f"{src}: no compila\n{r.stdout}{r.stderr}")


def main():
    b = R / "build" / "punta21"
    b.mkdir(parents=True, exist_ok=True)
    compilar(R / "src" / "hangar.dash", b / "Hangar")
    compilar(R / "tests" / "punta" / "ver21.dash", b / "ver21")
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
        ("Hangar", "RETEN LIBS:c6retenida.library"),
        ("Hangar", "ACTUALIZA SI"),
        ("ver21", ""),
        ("Hangar", "SUELTA LIBS:c6retenida.library"),
        ("ver21", ""),
        ("Hangar", "ACTUALIZA SI SISTEMA=AmigaOS_4"),
        ("ver21", ""),
    ]

    maquina = os.environ.get("HANGAR_MAQUINA", "31")
    coffin = maquina == "coffin"

    def en_disco(hd):
        # en Coffin los programas los lanza DASHRUN:Run-Sequence, y lo de DASHRUN:Libs va a su LIBS:
        ss = hd / ("Run-Sequence" if coffin else "S/Startup-Sequence")
        lineas = ss.read_text(encoding="latin-1").splitlines()
        i = next(k for k, l in enumerate(lineas) if l.startswith(("DH0:p0", "DASHRUN:p0")))
        # el sistema mínimo del emulador no tiene ENVARC: (donde se guarda lo retenido); Coffin sí
        envarc = [] if coffin else ["MakeDir RAM:EnvArc", "Assign ENVARC: RAM:EnvArc"]
        lineas[i:i] = envarc + [f"SetEnv Hangar/servidor http://127.0.0.1:{PUERTO}/amiga/v1",
                                f"SetEnv Hangar/clave prueba0000000000 {publica}",
                                f"SetEnv Hangar/raiz {raiz}"]
        ss.write_text("\n".join(lineas) + "\n", encoding="latin-1")
        (hd / "Libs").mkdir(exist_ok=True)
        libs = hd / "Libs"
        (libs / "c6prueba.library").write_bytes(b"\0\0\x03\xf3libreria\0$VER: c6prueba.library 2.1 (1.1.25)\0")
        (libs / "c6retenida.library").write_bytes(b"\0\0\x03\xf3libreria\0$VER: c6retenida.library 1.0 (1.1.25)\0")
        (libs / "c6otra.library").write_bytes(b"\0\0\x03\xf3libreria\0$VER: c6otra.library 1.0 (1.1.25)\0")
        (libs / "c6muda.library").write_bytes(b"\0\0\x03\xf3libreria\0$VER: c6muda.library 1.0 (1.1.25)\0")

    try:
        if maquina == "31":
            opciones = dict(system=os.environ.get("DASH_EMU_SYS_MUI") or os.environ.get("DASH_EMU_SYS"))
        elif maquina == "32":
            opciones = dict(kickstart=os.environ["DASH_KICKSTART_32"], system=os.environ["DASH_EMU_SYS_32"],
                            workbench=True)
        elif coffin:
            opciones = dict(kickstart=os.environ["DASH_KICKSTART_32"], disk=os.environ["DASH_EMU_DISK_COFFIN"])
        else:
            sys.exit(f"HANGAR_MAQUINA={maquina}: 31, 32 o coffin")
        extra = (MACHINES["coffin"]["config"] if coffin else "") + "bsdsocket_library = 1\n"
        res = run_programs([str(b / p) for p, _ in pasos], args=[a for _, a in pasos], timeout=1500,
                           extra_config=extra, on_disk=en_disco, **opciones)
    finally:
        servidor.terminate()
    salidas = [(r.output or "", r.rc) for r in res]
    for (p, a), (o, rc) in zip(pasos, salidas):
        print(f"=== {p} {a}  (rc {rc})\n{o.rstrip()}")
    esperado = [
        (0, 0, ["LIBS:c6retenida.library retenido: no se toca"]),
        (1, 0, ["c6nueva", "LIBS:c6prueba.library 2.1 -> 2.5",
                "Del sistema operativo, no se toca: LIBS:asl.library",
                "Con el mismo nombre en otro paquete, no se instala: LIBS:c6otra.library 1.0 -> 3.0 (C6Prog)",
                "no se instala: LIBS:c6muda.library 1.0 -> 4.0 (C6Prog)"]),
        (2, None, ["c6prueba=2.5 c6retenida=1.0 retenidos=1"]),
        (3, 0, ["LIBS:c6retenida.library ya se puede actualizar"]),
        (4, None, ["retenidos=0"]),
        (6, None, ["c6prueba=2.5 c6retenida=1.0 retenidos=0"]),
    ]
    fallos = 0
    # c6ret no entra en el plan: está retenida
    if "c6ret " in salidas[1][0] or "c6ret\n" in salidas[1][0]:
        print("FALLO paso 1: c6ret entró en el plan")
        fallos += 1
    # en AmigaOS 4 (de mentira), nada del sistema: ni c6ret, que ya está suelta, ni lo que solo se dice
    if "LIBS:" in salidas[5][0] or "c6ret" in salidas[5][0]:
        print("FALLO paso 5: mira el sistema en AmigaOS 4")
        fallos += 1
    # c6prog tampoco: solo lleva la c6otra.library dentro
    if "c6prog" in salidas[1][0]:
        print("FALLO paso 1: c6prog entró en el plan")
        fallos += 1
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

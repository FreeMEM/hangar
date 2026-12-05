#!/usr/bin/env python3
"""La red no congela la ventana (lo pidió el usuario, 2026-12-04): Hangar abre su ventana contra un servidor falso
lento (FALSO_LENTO=2: cada petición tarda 2 s). La lista del arranque abre la ventana de progreso ("Esperando
al servidor", lo que hace, la barra que va y viene, los segundos y Cancelar) y la principal duerme; al acabar, se
cierra. Se cierra solo (autoclose). Con --capturas, una captura cada 3 s, para mirarlas:

    flock /run/user/1000/dash-emu-red.lock python3 tests/punta7.py [--capturas CAJÓN]
"""
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from punta5 import R, compilar, run_programs  # noqa: E402

PUERTO = 47137


def main():
    capturas = None
    if "--capturas" in sys.argv:
        capturas = Path(sys.argv[sys.argv.index("--capturas") + 1]).resolve()
        capturas.mkdir(parents=True, exist_ok=True)
    b = R / "build" / "punta7"
    b.mkdir(parents=True, exist_ok=True)
    compilar(R / "src" / "hangar.dash", b / "Hangar", autoclose=90)
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization
    publica = Ed25519PrivateKey.from_private_bytes(bytes([3]) * 32).public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    servidor = subprocess.Popen([sys.executable, str(R / "tests" / "servers" / "falso.py"), str(PUERTO)],
                                cwd=R / "tests" / "servers", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                env=dict(os.environ, FALSO_LENTO="2"))
    time.sleep(2)

    def en_disco(hd):
        ss = hd / "S" / "Startup-Sequence"
        lineas = ss.read_text(encoding="latin-1").splitlines()
        i = next(k for k, l in enumerate(lineas) if l.startswith("DH0:p0"))
        lineas[i:i] = [f"SetEnv Hangar/servidor http://127.0.0.1:{PUERTO}/amiga/v1",
                       f"SetEnv Hangar/clave prueba0000000000 {publica}",
                       "SetEnv Hangar/destino RAM:P/",
                       "SetEnv Hangar/escaneado si"]
        ss.write_text("\n".join(lineas) + "\n", encoding="latin-1")

    fotos = None
    if capturas:
        fotos = [(t, str(capturas / f"t{t:03d}.png")) for t in range(15, 150, 3)]
    try:
        res = run_programs([str(b / "Hangar")], args=[""], timeout=600,
                           system=os.environ.get("DASH_EMU_SYS_MUI") or os.environ.get("DASH_EMU_SYS"),
                           extra_config="bsdsocket_library = 1\n", on_disk=en_disco, screenshot=fotos)
    finally:
        servidor.terminate()
    o, rc = res[0].output or "", res[0].rc
    print(f"=== Hangar (rc {rc})\n{o.rstrip()}")
    print("TODO BIEN" if rc == 0 else "FALLO: Hangar no acabó bien")
    return 0 if rc == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

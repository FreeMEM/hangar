#!/usr/bin/env python3
"""Sin red al abrir (petición 17 de distro32): Hangar abre la ventana contra un servidor al que no se llega
(10.255.255.1, nadie contesta: la conexión espera hasta su tiempo límite). Antes tardaba unos 30 s en enseñar algo;
ahora, en 3 s como mucho, lo instalado y "Sin conexión con Hangar" en el título, sin mirar las versiones. Se cierra
solo (autoclose). Con --capturas, una captura cada 2 s, para mirarlas:

    flock /run/user/1000/dash-emu-red.lock python3 tests/punta13.py [--capturas CAJÓN]
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from punta5 import R, compilar, run_programs  # noqa: E402


def main():
    capturas = None
    if "--capturas" in sys.argv:
        capturas = Path(sys.argv[sys.argv.index("--capturas") + 1]).resolve()
        capturas.mkdir(parents=True, exist_ok=True)
    b = R / "build" / "punta13"
    b.mkdir(parents=True, exist_ok=True)
    compilar(R / "src" / "hangar.dash", b / "Hangar", autoclose=45)

    def en_disco(hd):
        ss = hd / "S" / "Startup-Sequence"
        lineas = ss.read_text(encoding="latin-1").splitlines()
        i = next(k for k, l in enumerate(lineas) if l.startswith("DH0:p0"))
        lineas[i:i] = ["SetEnv Hangar/servidor http://10.255.255.1/amiga/v1",
                       "SetEnv Hangar/destino RAM:P/",
                       "SetEnv Hangar/escaneado si"]
        ss.write_text("\n".join(lineas) + "\n", encoding="latin-1")

    fotos = None
    if capturas:
        fotos = [(t, str(capturas / f"t{t:03d}.png")) for t in range(8, 60, 2)]
    res = run_programs([str(b / "Hangar")], args=[""], timeout=600,
                       system=os.environ.get("DASH_EMU_SYS_MUI") or os.environ.get("DASH_EMU_SYS"),
                       extra_config="bsdsocket_library = 1\n", on_disk=en_disco, screenshot=fotos)
    o, rc = res[0].output or "", res[0].rc
    print(f"=== Hangar (rc {rc})\n{o.rstrip()}")
    print("TODO BIEN" if rc == 0 else "FALLO: Hangar no acabó bien")
    return 0 if rc == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""C6 en la ventana: la lista de Actualizar dice lo que cada paquete pone al día en el sistema, una librería suelta se
retiene desde ahí (menú "Retener o soltar el elegido") y "Actualizar (N)..." instala lo demás. En un arranque del A1200
emulado con MUI, contra el servidor falso (tests/servers/falso.py):

    flock /run/user/1000/dash-emu-red.lock python3 tests/punta22.py

En el disco, antes: LIBS:c6prueba.library 2.1 y LIBS:c6retenida.library 1.0 (las de punta21). Una copia de Hangar que
se maneja sola abre Actualizar, elige la línea de c6ret y la retiene (la lista se hace otra vez: c6ret sale y la
c6retenida.library queda como retenida), y pulsa "Actualizar (N)...": entra c6nueva (2.1 -> 2.5) y c6retenida se
queda en la 1.0.
"""
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

R = Path(__file__).resolve().parent.parent
DASH = Path(os.environ.get("DASH", Path.home() / "Projects" / "FreeMEMLang"))
PUERTO = 47152
sys.path.insert(0, str(DASH / "tools"))
from emu_run import run_programs  # noqa: E402


def compilar(src, exe, autoclose=0):
    opciones = os.environ.get("HANGAR_DASH_OPCIONES", "").split()
    env = dict(os.environ, PYTHONPATH=str(DASH))
    if autoclose:
        env["DASH_TEST_AUTOCLOSE"] = str(autoclose)
    r = subprocess.run([sys.executable, str(DASH / "dash")] + opciones + [str(src), "-o", str(exe)], capture_output=True,
                       text=True, env=env)
    if r.returncode:
        sys.exit(f"{src}: no compila\n{r.stdout}{r.stderr}")


def ventana_sola(destino):
    """Una copia de Hangar que se maneja sola: Actualizar, retener c6ret, la tanda, Empezar y el resumen"""
    if destino.exists():
        shutil.rmtree(destino)
    destino.mkdir(parents=True)
    shutil.copytree(R / "src", destino / "src")
    shutil.copytree(R / "lib", destino / "lib")
    p = destino / "src" / "hangar.dash"
    s = p.read_text()

    def cambia(viejo, nuevo):
        nonlocal s
        assert s.count(viejo) == 1, viejo
        s = s.replace(viejo, nuevo)
    # lo que se pone en la lista y en la barra de estado, también por la salida
    cambia("func estado(t: String)\n    if cli\n", "func estado(t: String)\n    Print \"estado: \" + t\n    if cli\n")
    cambia("func lista_poner(t: String)\n    if cli\n",
           "func lista_poner(t: String)\n    Print \"lista: \" + t\n    if cli\n")
    # al mirar versiones: la lista de Actualizar; se elige la línea de la c6retenida.library y se retiene (como el
    # menú); a los 4 s, "Actualizar (N)..."
    cambia("        elif ev == ID_MIRAR\n",
           "        elif ev == ID_MIRAR\n            consulta = \"u:\"\n            actualizaciones()\n"
           "            Print \"-- retener\"\n"
           "            iq = 0\n"
           "            while iq < act_sistema.length\n"
           "                if str_find(act_sistema[iq], \"c6retenida\") >= 0\n"
           "                    mui_set_value(w_lista, iq)\n"
           "                    retener()\n"
           "                    iq = act_sistema.length\n"
           "                end\n"
           "                iq = iq + 1\n"
           "            end\n"
           "            mui_timer(4000, ID_TANDA)\n        elif ev == -12345\n")
    # la ventana de antes de empezar: Empezar a los 3 s
    cambia("    mui_set_enabled(bc, ds.length > 0)\n    # casi toda la pantalla: en 640 x 256 la lista, si no, enseña dos líneas\n"
           "    mui_window_size(w, 90, 90)\n    mui_window_modal(w)\n    mui_window_open(w)\n",
           "    mui_set_enabled(bc, ds.length > 0)\n    # casi toda la pantalla: en 640 x 256 la lista, si no, enseña dos líneas\n"
           "    mui_window_size(w, 90, 90)\n    mui_window_modal(w)\n    mui_window_open(w)\n"
           "    mui_timer(3000, ID_TD_EMPEZAR)\n    Print \"decisiones:\"\n    for t in ls\n        Print t\n    end\n")
    # el resumen: por la salida, y Hangar se cierra
    cambia('if preguntar(t, tr(1721, "_Deshacer toda la tanda|_Vale")) == 1',
           'if resumen_solo(t) == 1')
    cambia("\nMain\n", '''
func resumen_solo(t: String) -> Int
    Print "resumen:"
    Print t
    cerrar_pedido = true
    return 0
end

Main
''')
    p.write_text(s)
    return p


def main():
    b = R / "build" / "punta22"
    b.mkdir(parents=True, exist_ok=True)
    compilar(R / "tests" / "punta" / "ver21.dash", b / "ver21")
    compilar(ventana_sola(b / "sola"), b / "HangarSolo", autoclose=400)
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization
    publica = Ed25519PrivateKey.from_private_bytes(bytes([3]) * 32).public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    raiz = Ed25519PrivateKey.from_private_bytes(bytes([5]) * 32).public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    servidor = subprocess.Popen([sys.executable, str(R / "tests" / "servers" / "falso.py"), str(PUERTO)],
                                cwd=R / "tests" / "servers", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(2)
    pasos = [("HangarSolo", ""), ("ver21", "")]

    def en_disco(hd):
        ss = hd / "S" / "Startup-Sequence"
        lineas = ss.read_text(encoding="latin-1").splitlines()
        i = next(k for k, l in enumerate(lineas) if l.startswith("DH0:p0"))
        lineas[i:i] = ["MakeDir RAM:EnvArc", "Assign ENVARC: RAM:EnvArc",
                       f"SetEnv Hangar/servidor http://127.0.0.1:{PUERTO}/amiga/v1",
                       f"SetEnv Hangar/clave prueba0000000000 {publica}",
                       f"SetEnv Hangar/raiz {raiz}",
                       "SetEnv Hangar/destino RAM:P/",
                       "SetEnv Hangar/escaneado si"]
        ss.write_text("\n".join(lineas) + "\n", encoding="latin-1")
        libs = hd / "Libs"
        (libs / "c6prueba.library").write_bytes(b"\0\0\x03\xf3libreria\0$VER: c6prueba.library 2.1 (1.1.25)\0")
        (libs / "c6retenida.library").write_bytes(b"\0\0\x03\xf3libreria\0$VER: c6retenida.library 1.0 (1.1.25)\0")

    try:
        res = run_programs([str(b / p) for p, _ in pasos], args=[a for _, a in pasos], timeout=1500,
                           system=os.environ.get("DASH_EMU_SYS_MUI") or os.environ.get("DASH_EMU_SYS"),
                           extra_config="bsdsocket_library = 1\n", on_disk=en_disco)
    finally:
        servidor.terminate()
    salidas = [(r.output or "", r.rc) for r in res]
    for (p, a), (o, rc) in zip(pasos, salidas):
        print(f"=== {p} {a}  (rc {rc})\n{o.rstrip()}")
    o = salidas[0][0]
    antes, _, despues = o.partition("-- retener")
    fallos = 0

    def hay(texto, donde, que):
        nonlocal fallos
        if texto not in donde:
            print(f"FALLO {que}: falta [{texto}]")
            fallos += 1
    # la primera lista: las dos, con lo que ponen en el sistema, y lo del sistema operativo
    hay("(para el sistema: LIBS:c6prueba.library 2.1 -> 2.5)", antes, "lista")
    hay("(para el sistema: LIBS:c6retenida.library 1.0 -> 1.5)", antes, "lista")
    hay("Del sistema operativo, no se toca: LIBS:asl.library", antes, "lista")
    # retenida: la lista otra vez, sin c6ret y con la línea de lo retenido
    hay("LIBS:c6retenida.library retenido: no se toca", despues, "retener")
    hay("LIBS:c6retenida.library 1.0 -> 1.5 (C6Ret): retenido, no se toca", despues, "retener")
    lista2 = despues.split("decisiones:")[0]
    if "(para el sistema: LIBS:c6retenida.library" in lista2:
        print("FALLO retener: c6ret sigue en la lista")
        fallos += 1
    # la tanda: c6nueva entra (la librería, a LIBS:), c6ret no
    hay("resumen:", despues, "tanda")
    if "c6ret " in despues.split("resumen:")[-1]:
        print("FALLO tanda: c6ret entró")
        fallos += 1
    hay("c6prueba=2.5 c6retenida=1.0 retenidos=1", salidas[1][0], "disco")
    print("TODO BIEN" if fallos == 0 else f"{fallos} FALLOS")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())

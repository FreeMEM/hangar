#!/usr/bin/env python3
"""Ofrece (src/ofrece.dash): bajar Hangar con la firma y el SHA-256 comprobados, en el A1200 emulado con MUI:

    flock /run/user/1000/dash-emu-red.lock python3 tests/ofrece.py [--mutantes]

Un servidor propio da una ficha buena y una lista de trampas (tocada por el camino, firmada por otro, de otro programa, de un
Hangar viejo, el .lha cambiado, cortado, o con un nombre que se sale del cajón), además de sin red y cancelar. En todas
las malas no puede quedar nada en el disco ni abrirse nada.
--mutantes: el mismo programa con cada comprobación quitada. Entonces la trampa SÍ tiene que colar: si no cuela, es que
esta prueba no comprobaba nada.
"""
import hashlib
import http.server
import os
import shutil
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from punta6 import R, compilar, run_programs  # noqa: E402
sys.path.insert(0, str(R / "tools"))
import lha  # noqa: E402
from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402

PUERTO = 47139
CLAVE = Ed25519PrivateKey.from_private_bytes(bytes([3]) * 32)
OTRA = Ed25519PrivateKey.from_private_bytes(bytes([9]) * 32)
PUBLICA = CLAVE.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()

# la trampa -> por qué tiene que pararse (sin esto, una que se pare por otra cosa parecería bien)
FIRMA = "What arrived is not what Hangar signed"
RED = "The download failed"
MALOS = {"tocada": FIRMA, "otraclave": FIRMA, "sinfirma": FIRMA, "otroprog": FIRMA, "vieja": FIRMA, "lhacambiado": FIRMA,
         "lhacorto": FIRMA, "lhafuera": "Could not write to", "sinficha": RED}
# mutante -> (lo que se quita del código, por qué se cambia, la trampa que entonces tiene que colar)
MUTANTES = {
    "MFirma": ('not ed25519_verify_text(clave, str_trim(f[e + 1:]), r.cuerpo)', 'false', "tocada"),
    "MProg": ('campo(r.cuerpo, "id") != str_from_int(HANGAR_ID, 10) or campo(r.cuerpo, "pkg") != "hangar"', 'false',
              "otroprog"),
    "MVersion": ('not version_vale(campo(r.cuerpo, "version"))', 'false', "vieja"),
    "MSha": ('sha_fichero(lha) != sha', 'false', "lhacambiado"),
}


def paquete(hangar, extra=(), leeme=b"leeme " * 300):
    return b"".join(lha.entry(n, d, 1700000000, n != "Hangar/LEEME") for n, d in
                    [("Hangar/Hangar", hangar), ("Hangar/LEEME", leeme), ("Hangar.info", b"icono"), *extra]) + b"\0"


class Servidor(http.server.BaseHTTPRequestHandler):
    hangar = b""

    def log_message(self, *a):
        pass

    def do_GET(self):
        _, caso, *resto = self.path.split("/")
        bueno = paquete(self.hangar, [("../fuera", b"x")] if caso == "lhafuera" else ())
        if resto[-1] == "Hangar.lha":
            d = bueno
            if caso == "lhacambiado":            # otro programa bien empaquetado, del mismo tamaño
                d = paquete(self.hangar, leeme=b"MALO! " * 300)
                assert len(d) == len(bueno) and d != bueno
            elif caso == "lhacorto":
                d = d[:-500]
            self.send_response(200)
            self.send_header("Content-Length", str(len(d)))
            self.end_headers()
            try:
                for i in range(0, len(d), 2048):
                    self.wfile.write(d[i:i + 2048])
                    if caso == "cancela":
                        time.sleep(1.5)
            except OSError:
                pass                             # cortó el Amiga: es lo que se prueba
            return
        if caso == "sinficha":
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        i, p = ("7001", "otro") if caso == "otroprog" else ("617598", "hangar")
        t = (f"FICHA\nid\t{i}\nnombre\tHangar\nversion\t{'0.31.0' if caso == 'vieja' else '0.32.0'}\n"
             f"descarga\thttp://127.0.0.1:{PUERTO}/{caso}/Hangar.lha\npkg\t{p}\n"
             f"sha256\t{hashlib.sha256(bueno).hexdigest()}\ntamano_fichero\t{len(bueno)}\n\nTexto\nsha256\tmentira\n").encode()
        firma = (OTRA if caso == "otraclave" else CLAVE).sign(t).hex()
        if caso == "tocada":
            t = t.replace(b"0.32.0", b"0.33.0")
        self.send_response(200)
        self.send_header("Content-Length", str(len(t)))
        if caso != "sinfirma":
            self.send_header("X-Hangar-Firma", f"prueba0000000000 {firma}")
        self.end_headers()
        self.wfile.write(t)


# Qué ofrece según lo que ya hay, y las casillas tras marcar Forja y luego Dash (que la lleva dentro): la prueba los pone
SITIOS = {
    "nohay": "ofrece: hangar tachyon forja dash-lang chipnotik casillas: 1 0 0 1 0",
    "base": "ofrece: tachyon chipnotik casillas: 0 0",                # con Hangar, que apunta Dash en su base: ni Dash ni Forja
    "asignado": "ofrece: hangar tachyon chipnotik casillas: 0 0 0",   # con el Instalar de Dash: DASH: está puesto
    "poca": "ofrece: hangar forja dash-lang chipnotik casillas: 1 0 1 0",    # sin FPU: Tachyon no se puede instalar
    "soloforja": "ofrece: hangar tachyon dash-lang chipnotik casillas: 1 0 1 0",
    # Chipnotik con su Instalar (ENVARC:Chipnotik.donde), y ese apunte con el programa ya borrado: se vuelve a ofrecer
    "chip": "ofrece: hangar tachyon dash-lang casillas: 1 0 1",
    "chipborrado": "ofrece: hangar tachyon dash-lang chipnotik casillas: 1 0 1 0",
}


def solo(destino, cambio=None):
    """Una copia que se maneja sola: marca Tachyon, pulsa Instalar, dice sus avisos por la salida"""
    if destino.exists():
        shutil.rmtree(destino)
    (destino / "src").mkdir(parents=True)
    for f in ("lha.dash", "latido.dash"):
        shutil.copy(R / "src" / f, destino / "src")
    shutil.copytree(R / "lib", destino / "lib")
    s = (R / "src" / "ofrece.dash").read_text()

    def cambia(viejo, nuevo):
        nonlocal s
        assert s.count(viejo) == 1, viejo
        s = s.replace(viejo, nuevo)
    cambia("        mui_window_dispose(w)\n        return false\n    end\n    ev = mui_wait_event()\n",
           "        mui_window_dispose(w)\n        return false\n    end\n"
           "    l = \"\"\n    for p in ps\n        l = l + \" \" + p.paquete\n    end\n    Print \"ofrece:\" + l\n"
           "    if arg(2) == \"NO\"\n"
           "        for k in (0..ps.length - 1)\n            if ps[k].paquete == \"forja\" or ps[k].paquete == \"dash-lang\"\n"
           "                mui_set_value(casillas[k], 1)\n                arrastra(ps, casillas, k)\n            end\n        end\n"
           "        l = \"\"\n        for c in casillas\n            l = l + \" \" + str_from_int(mui_get_value(c), 10)\n        end\n"
           "        Print \"casillas:\" + l\n        mui_timer(1000, ID_NO)\n    else\n"
           "        mui_set_value(casillas[1], 1)\n        mui_post_event(ID_CASILLA + 1)\n        mui_timer(1500, ID_INSTALAR)\n    end\n"
           "    ev = mui_wait_event()\n")
    cambia("func aviso(texto: String)\n", "func aviso(texto: String)\n    Print \"aviso: \" + str_replace(texto, \"\\n\", \" / \")\n")
    cambia("        ev = mui_wait_event()\n        while ev != -1 and ev != ID_NO\n",
           "        mui_timer(1500, ID_NO)\n        ev = mui_wait_event()\n        while ev != -1 and ev != ID_NO\n")
    cambia("    e = bajar_hangar(donde)\n    pv_cerrar()\n",
           "    if arg(2) == \"CANCELA\"\n        mui_timer(3000, ID_PV_CANCELAR)\n    end\n"
           "    e = bajar_hangar(donde)\n    Print \"bajar: \" + e\n    pv_cerrar()\n")
    # el A1200 de la prueba no tiene FPU: hace como si la tuviera, menos en el caso "poca"
    cambia("or fpu_model() != 0", "or env_get(\"poca\") == \"\" or fpu_model() != 0")
    if cambio:
        cambia(*cambio)
    p = destino / "src" / "ofrece.dash"
    p.write_text(s)
    return p


def main():
    b = R / "build" / "ofrece"
    b.mkdir(parents=True, exist_ok=True)
    compilar(R / "tests" / "punta" / "ofrece_banco.dash", b / "banco")
    compilar(R / "tests" / "punta" / "ofrece_hangar.dash", b / "hangar_falso")
    Servidor.hangar = (b / "hangar_falso").read_bytes()
    mutantes = "--mutantes" in sys.argv
    if mutantes:
        exes = {n: [trampa] for n, (_, _, trampa) in MUTANTES.items()}
        for n, (viejo, nuevo, _) in MUTANTES.items():
            compilar(solo(b / f"s{n}", (viejo, nuevo)), b / n)
    else:
        exes = {"Solo": ["bien", *MALOS, "cancela", *SITIOS]}
        if "--caso" in sys.argv:
            exes = {"Solo": [sys.argv[sys.argv.index("--caso") + 1]]}
        compilar(solo(b / "sSolo"), b / "Solo")
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", PUERTO), Servidor)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def en_disco(hd):
        for n in exes:
            shutil.copy(b / n, hd / n)
        ss = hd / "S" / "Startup-Sequence"
        ls = ss.read_text(encoding="latin-1").splitlines()
        i = next(k for k, l in enumerate(ls) if l.startswith("DH0:p0"))
        ls[i:i] = [f"SetEnv banco http://127.0.0.1:{PUERTO}", f"SetEnv Hangar/clave prueba0000000000 {PUBLICA}"]
        ss.write_text("\n".join(ls) + "\n", encoding="latin-1")
    fotos = None
    if "--capturas" in sys.argv:
        d = Path(sys.argv[sys.argv.index("--capturas") + 1]).resolve()
        d.mkdir(parents=True, exist_ok=True)
        fotos = [(t, str(d / f"o{t:03d}.png")) for t in range(6, 40, 3)]
    res = run_programs([str(b / "banco")] * len(exes), args=[" ".join([n, *c]) for n, c in exes.items()], timeout=60 + 25 * sum(map(len, exes.values())), screenshot=fotos,
                       system=os.environ.get("DASH_EMU_SYS_MUI"), on_disk=en_disco,
                       extra_config="bsdsocket_library = 1\nuae_cpu_speed = max\nuae_cycle_exact = false\n")
    o = "\n".join(r.output or "" for r in res)
    print(o)
    fin = {(l.split()[1], l.split()[2]): l for l in o.splitlines() if l.startswith("FIN ")}
    dice, actual, ofrece = {}, "", ""
    for l in o.splitlines():
        if l.startswith("bajar: "):
            actual = l[7:]
        elif l.startswith(("ofrece:", "casillas:")):
            ofrece += l + " "
        elif l.startswith("FIN "):
            dice[l.split()[1], l.split()[2]] = ofrece.strip() if l.split()[2] in SITIOS else actual
            ofrece = ""
    fallos = 0
    puesto = "disco:[Hangar Hangar/Hangar Hangar/LEEME Hangar.info] orden:[abierto OFRECE tachyon] ofrecido:[forja dash-lang chipnotik]"
    nada = "disco:[] orden:[-] ofrecido:[forja dash-lang chipnotik]"
    for n, casos in exes.items():
        for c in casos:
            if c in SITIOS:
                if dice.get((n, c)) != SITIOS[c]:
                    print(f"FALLO {n} {c}: quería {SITIOS[c]}\n   {dice.get((n, c))}")
                    fallos += 1
                continue
            quiero = puesto if mutantes or c == "bien" else nada
            if quiero not in fin.get((n, c), ""):
                print(f"FALLO {n} {c}: quería {quiero}\n   {fin.get((n, c))}")
                fallos += 1
            motivo = "" if quiero == puesto else MALOS.get(c, "-")
            if not dice.get((n, c), "?").startswith(motivo) or (motivo == "" and dice.get((n, c)) != ""):
                print(f"FALLO {n} {c}: se paró por otra cosa: {dice.get((n, c))}")
                fallos += 1
    print("TODO BIEN" if not fallos else f"{fallos} FALLOS")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())

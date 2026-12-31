"""El servidor falso de las pruebas (falso.py), con sus errores a la vista.

    from arranca import arrancar
    servidor = arrancar(PUERTO, FALSO_LENTO="2")     # lo de más, al entorno
    ...
    servidor.terminate()

arrancar no vuelve hasta que el servidor escucha, y si no llega a escuchar para la prueba con su error: sin él, todo
lo de red sale "connection refused" y parece un fallo de Hangar (punta8, 2026-12-27). Si se cierra a mitad de la
prueba, terminate lo dice.
"""
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent


def _escucha(puerto):
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", puerto)) == 0


class Servidor:
    def __init__(self, puerto, entorno, espera):
        if _escucha(puerto):
            sys.exit(f"el puerto {puerto} del servidor falso ya está cogido: ¿otra prueba igual a la vez?")
        self.errores = tempfile.TemporaryFile("w+")
        self.proceso = subprocess.Popen([sys.executable, str(AQUI / "falso.py"), str(puerto)], cwd=AQUI, stdout=subprocess.DEVNULL,
                                        stderr=self.errores, env=dict(os.environ, **entorno))
        fin = time.monotonic() + espera
        while not _escucha(puerto):
            if self.proceso.poll() is not None:
                sys.exit(f"el servidor falso no arrancó (rc {self.proceso.returncode}):\n{self.dicho()}")
            if time.monotonic() > fin:
                self.proceso.kill()
                sys.exit(f"el servidor falso no escucha en el puerto {puerto} tras {espera} s:\n{self.dicho()}")
            time.sleep(0.1)

    def dicho(self):
        self.errores.seek(0)
        return self.errores.read()[-3000:].rstrip()

    def terminate(self):
        rc = self.proceso.poll()
        if rc is not None:
            print(f"EL SERVIDOR FALSO SE CERRÓ ANTES DE ACABAR (rc {rc}): los fallos de red son suyos\n{self.dicho()}", flush=True)
            return
        self.proceso.terminate()
        self.proceso.wait(10)


def arrancar(puerto, espera=60, **entorno):
    return Servidor(puerto, entorno, espera)

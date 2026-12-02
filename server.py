import json
import socket
import threading
import time

PUERTO = 5555
POS_HOST = (1.5, 6.5)
POS_CLIENTE = (13.5, 6.5)
ANGLE_HOST = 0.0
ANGLE_CLIENTE = 3.14159  # mirando hacia el host por el pasillo despejado (fila 6)
TIMEOUT_RIVAL = 5.0


def _hola(rol):
    return {"type": "hola", "rol": rol}


def obtener_ip_local():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


class Net:
    """Conexion P2P TCP: envia mi estado y recibe el del rival (JSON por linea)."""

    def __init__(self, canal, rol="1"):
        self.canal = canal
        self.rol = rol
        self.lock = threading.Lock()
        self.mi_posicion = {"x": 0.0, "y": 0.0, "angle": 0.0, "health": 100}
        self.posicion_enemigo = None
        self.handshake = None
        self.activo = True
        self.ultimo_rx = time.monotonic()
        self._enviar_hola()
        threading.Thread(target=self._recv, daemon=True).start()
        threading.Thread(target=self._send, daemon=True).start()

    def _enviar_hola(self):
        try:
            self.canal.sendall((json.dumps(_hola(self.rol)) + "\n").encode("utf-8"))
        except Exception:
            self.activo = False

    def _recv(self):
        buffer = b""
        while self.activo:
            try:
                datos = self.canal.recv(4096)
                if not datos:
                    break
                buffer += datos
                while b"\n" in buffer:
                    linea, buffer = buffer.split(b"\n", 1)
                    if not linea:
                        continue
                    try:
                        mensaje = json.loads(linea.decode("utf-8"))
                    except Exception:
                        continue
                    if not isinstance(mensaje, dict):
                        continue
                    with self.lock:
                        self.ultimo_rx = time.monotonic()
                        if mensaje.get("type") == "hola":
                            self.handshake = mensaje
                        else:
                            self.posicion_enemigo = mensaje
            except Exception:
                break
        self.activo = False

    def _send(self):
        while self.activo:
            try:
                with self.lock:
                    payload = dict(self.mi_posicion)
                self.canal.sendall((json.dumps(payload) + "\n").encode("utf-8"))
                time.sleep(0.033)
            except Exception:
                break
        self.activo = False

    def enviar(self, x, y, angle, weapon_name="", disparo=False, shot_id=0, dmg=0, health=100):
        with self.lock:
            self.mi_posicion = {
                "x": float(x), "y": float(y), "angle": float(angle),
                "weapon": weapon_name, "disparo": bool(disparo),
                "shot_id": int(shot_id), "dmg": int(dmg), "health": int(health),
            }

    def obtener_rival(self):
        with self.lock:
            return self.posicion_enemigo

    def rival_conectado(self):
        with self.lock:
            rival, ultimo = self.posicion_enemigo, self.ultimo_rx
        return rival is not None and (time.monotonic() - ultimo) < TIMEOUT_RIVAL

    def cerrar(self):
        self.activo = False
        try:
            self.canal.shutdown(socket.SHUT_RDWR)
        except Exception:
            pass
        try:
            self.canal.close()
        except Exception:
            pass

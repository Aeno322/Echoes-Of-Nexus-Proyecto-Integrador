import math
import os
import socket
import sys
import time
os.chdir(os.path.dirname(os.path.abspath(__file__)))
import pygame as pg
from settings import *
from map import *
from player import *
from gamelogic import *
from object_renderer import *
from sprite_object import *
from object_handler import *
from weapon import *
from sound import *
from pathfinding import *
from server import Net, PUERTO, POS_HOST, POS_CLIENTE, ANGLE_HOST, ANGLE_CLIENTE, obtener_ip_local

MENU_COLORS = {
    'fondo': (15, 18, 28), 'texto': (230, 240, 255),
    'boton': (35, 45, 65), 'hover': (0, 180, 216),
    'input': (25, 32, 48), 'acento': (144, 224, 239),
}

class RemotePlayer(SpriteObject):

    def __init__(self, game):
        super().__init__(game, path='resources/sprites/npc/soldier/0.png',
                         pos=POS_CLIENTE, scale=0.6, shift=0.38)
        self.health = PLAYER_MAX_HEALTH
        self.visible = False

    def update(self, rival):
        if rival is None:
            self.visible = False
            return
        try:
            self.x, self.y = float(rival['x']), float(rival['y'])
            self.health = int(rival.get('health', PLAYER_MAX_HEALTH))
        except Exception:
            self.visible = False
            return
        self.visible = True
        if self.health > 0:
            self.get_sprite()

def _los(game, x1, y1, x2, y2):
    dist = math.hypot(x2 - x1, y2 - y1)
    pasos = max(1, int(dist / 0.1))
    for i in range(1, pasos):
        t = i / pasos
        if (int(x1 + (x2 - x1) * t), int(y1 + (y2 - y1) * t)) in game.map.world_map:
            return False
    return True

def _angulo_hacia(x1, y1, x2, y2):
    return math.atan2(y2 - y1, x2 - x1)

def _diff_angulo(a, b):
    d = (a - b) % math.tau
    return d - math.tau if d > math.pi else d

class Game:
    def __init__(self, net=None, player_pos=None, mode=None, rol=None):
        pg.init()
        self.screen = pg.display.set_mode(RES)
        pg.display.set_caption('Echoes of Nexus')
        self.clock = pg.time.Clock()
        self.delta_time = 1
        self.global_trigger = False
        self.global_event = pg.USEREVENT + 0
        pg.time.set_timer(self.global_event, 40)
        self.level = 1
        self.level_start_time = 0
        self.font_titulo = pg.font.SysFont('consolas', 50, bold=True)
        self.font_sub = pg.font.SysFont('consolas', 22)
        self.font_boton = pg.font.SysFont('consolas', 26, bold=True)
        self.font_hud = pg.font.SysFont('arial', 26, bold=True)
        self.ip_local = obtener_ip_local()
        # Estado de menu / red
        self.state = 'menu'
        self.menu_estado = 'MENU'
        self.ip_texto = ''
        self.mensaje_error = ''
        self.botones = []
        self.server_sock = None
        self.client_sock = None
        self.connect_inicio = 0.0
        # Modo de juego
        self.net = net
        self.mode = mode or ('pvp' if net is not None else 'solo')
        self.pvp = self.mode == 'pvp'
        self.rol = rol or ('1' if player_pos == POS_HOST else '2' if player_pos else None)
        self.remote = None
        self.shot_id = 0
        self._disparo_prev = False
        self._ultimo_shot_rival = -1
        self._pvp_inicio = 0.0
        self._resultado = ''
        self.score = 0
        self.kills = 0
        self.last_score_gain = 0
        self.last_score_time = -2000
        self._prev_rival_health = PLAYER_MAX_HEALTH
        if self.net is not None:
            pos = player_pos or (POS_HOST if self.rol == '1' else POS_CLIENTE)
            ang = ANGLE_HOST if pos == POS_HOST else ANGLE_CLIENTE
            self._setup_level(1, player_pos=pos, angle=ang)
            self._entrar_juego()
        else:
            pg.mouse.set_visible(True)
            pg.event.set_grab(False)

    def add_score(self, points, is_kill=False):
        points = int(points)
        if points <= 0:
            return
        self.score += points
        if is_kill:
            self.kills += 1
        self.last_score_gain = points
        self.last_score_time = pg.time.get_ticks()

    # setup de nivel 
    def new_game(self):
        self.score = 0
        self.kills = 0
        self.last_score_gain = 0
        self.last_score_time = -2000
        self._prev_rival_health = PLAYER_MAX_HEALTH
        self.level = 1
        self._setup_level(self.level)

    def _setup_level(self, level, player_pos=None, angle=None):
        self.level = level
        self.map = Map(self, level=level)
        self.player = Player(self)
        pos = player_pos or LEVELS[level - 1]['player_pos']
        self.player.x, self.player.y = pos
        if angle is not None:
            self.player.angle = angle
        self.object_renderer = ObjectRenderer(self)
        self.raycasting = RayCasting(self)
        self.object_handler = ObjectHandler(self)
        self.weapon = Weapon(self)
        self.sound = Sound(self)
        self.pathfinding = PathFinding(self)
        self.level_start_time = pg.time.get_ticks()
        if not pg.mixer.music.get_busy():
            pg.mixer.music.play(-1)
        self.remote = RemotePlayer(self) if self.pvp else None
        self.shot_id = 0
        self._disparo_prev = False
        self._ultimo_shot_rival = -1
        self._pvp_inicio = time.monotonic()
        self._prev_rival_health = PLAYER_MAX_HEALTH

    def next_level(self):
        if self.pvp:
            return
        if self.level >= len(LEVELS):
            self.object_renderer.win()
            pg.display.flip()
            pg.time.delay(1500)
            self.new_game()
        else:
            hp = self.player.health if hasattr(self, 'player') else PLAYER_MAX_HEALTH
            self._setup_level(self.level + 1)
            self.player.health = min(PLAYER_MAX_HEALTH, hp + 50)

    def time_left(self):
        if not self.level_start_time:
            return LEVEL_DURATION
        return max(0, LEVEL_DURATION - (pg.time.get_ticks() - self.level_start_time))

    def check_level_complete(self):
        if not self.pvp and self.time_left() <= 0:
            self.next_level()

    # transiciones de estado 
    def _entrar_juego(self):
        self.state = 'playing'
        pg.mouse.set_visible(False)
        pg.event.set_grab(True)

    def _entrar_menu(self):
        self.state = 'menu'
        self.menu_estado = 'MENU'
        self.mensaje_error = ''
        self._cerrar_red()
        pg.mouse.set_visible(True)
        pg.event.set_grab(False)

    def _cerrar_red(self):
        if self.net is not None:
            self.net.cerrar()
            self.net = None
        for s in (self.server_sock, self.client_sock):
            if s is not None:
                try:
                    s.close()
                except Exception:
                    pass
        self.server_sock = self.client_sock = None
        self.mode = 'solo'
        self.pvp = False
        self.remote = None

    def _iniciar_pvp(self, rol):
        self.score = 0
        self.kills = 0
        self.last_score_gain = 0
        self.last_score_time = -2000
        self.mode = 'pvp'
        self.pvp = True
        self.rol = rol
        pos = POS_HOST if rol == '1' else POS_CLIENTE
        ang = ANGLE_HOST if rol == '1' else ANGLE_CLIENTE
        self._setup_level(1, player_pos=pos, angle=ang)
        self._entrar_juego()

    # red: host/join no bloqueantes (integracion en el loop del menu) 
    def _host_escuchar(self):
        self._cerrar_red()
        try:
            srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            srv.bind(('0.0.0.0', PUERTO))
            srv.listen(1)
            srv.setblocking(False)
            self.server_sock = srv
            self.menu_estado = 'ESPERANDO'
            self.mensaje_error = ''
            print(f'[HOST] Escuchando en 0.0.0.0:{PUERTO} (IP local {self.ip_local})', flush=True)
        except OSError as e:
            print(f'[HOST] Error al escuchar: {e}', flush=True)
            self.mensaje_error = f'Puerto {PUERTO} en uso'
            self.menu_estado = 'MENU'

    def _host_poll(self):
        import select
        if self.server_sock is None:
            return
        listo, _, _ = select.select([self.server_sock], [], [], 0)
        if not listo:
            return
        try:
            canal, addr = self.server_sock.accept()
        except (BlockingIOError, OSError) as e:
            print(f'[HOST] accept sin conexion pendiente: {e}', flush=True)
            return
        print(f'[HOST] Conexion aceptada de {addr}', flush=True)
        self.server_sock.close()
        self.server_sock = None
        canal.setblocking(True)
        self.net = Net(canal, rol='1')
        try:
            self._iniciar_pvp('1')
        except Exception:
            import traceback
            traceback.print_exc()
            self._entrar_menu()
            self.mensaje_error = 'Error al iniciar la partida (ver consola)'

    def _join_iniciar(self):
        ip = self.ip_texto.strip().split(':')[0]
        if not ip:
            self.mensaje_error = 'Ingresa una IP valida'
            return
        self._cerrar_red()
        try:
            cli = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            cli.setblocking(False)
            cli.connect_ex((ip, PUERTO))
            self.client_sock = cli
            self.connect_inicio = time.monotonic()
            self.menu_estado = 'CONECTANDO'
            self.mensaje_error = ''
            print(f'[CLIENTE] Conectando a {ip}:{PUERTO}...', flush=True)
        except OSError as e:
            print(f'[CLIENTE] IP invalida: {e}', flush=True)
            self.mensaje_error = 'IP invalida'
            self.menu_estado = 'INGRESAR_IP'

    def _join_poll(self):
        import select
        _, writable, _ = select.select([], [self.client_sock], [], 0)
        if writable:
            err = self.client_sock.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
            if err != 0:
                print(f'[CLIENTE] SO_ERROR={err} al conectar', flush=True)
                self._entrar_menu()
                self.mensaje_error = 'No se pudo conectar (revisa IP, puerto 5555 y firewall)'
                return
            self.client_sock.setblocking(True)
            self.net = Net(self.client_sock, rol='2')
            self.client_sock = None
            print('[CLIENTE] Conectado, iniciando PvP...', flush=True)
            try:
                self._iniciar_pvp('2')
            except Exception:
                import traceback
                traceback.print_exc()
                self._entrar_menu()
                self.mensaje_error = 'Error al iniciar la partida (ver consola)'
        elif time.monotonic() - self.connect_inicio > 10:
            print('[CLIENTE] Timeout de conexion (10 s)', flush=True)
            self._entrar_menu()
            self.mensaje_error = 'No se pudo conectar (timeout: revisa IP, puerto 5555 y firewall)'

    # PvP 
    def update_pvp(self):
        rival = self.net.obtener_rival() if self.net else None
        # enviar estado propio (~30 Hz en el hilo de Net); disparo con id incremental
        disparo = bool(self.player.shot)
        if disparo and not self._disparo_prev:
            self.shot_id += 1
        self._disparo_prev = disparo
        self.net.enviar(self.player.x, self.player.y, self.player.angle,
                        weapon_name=self.weapon.current_weapon.get('id', ''),
                        disparo=disparo, shot_id=self.shot_id,
                        dmg=self.weapon.damage, health=self.player.health)
        # desconexion: sin rival tras 10 s de gracia, socket cerrado o rival obsoleto
        sin_rival = (rival is None and time.monotonic() - self._pvp_inicio > 10) or \
                    (rival is not None and not self.net.rival_conectado())
        if self.net is not None and not self.net.activo:
            sin_rival = True
        if sin_rival:
            self._resultado = 'DESCONECTADO'
            self.state = 'game_over'
            pg.mouse.set_visible(True)
            pg.event.set_grab(False)
            return
        if rival is None:
            return
        rival_hp = int(rival.get('health', PLAYER_MAX_HEALTH))
        if rival_hp < self._prev_rival_health and self.state == 'playing':
            dealt = self._prev_rival_health - rival_hp
            self.add_score(dealt * PVP_SCORE_DAMAGE_MULT)
        if rival_hp <= PLAYER_MAX_HEALTH:
            self._prev_rival_health = rival_hp
        # dano recibido: un solo impacto por shot_id, con mira y linea de vision
        shot_rival = int(rival.get('shot_id', 0))
        if rival.get('disparo') and shot_rival != self._ultimo_shot_rival:
            self._ultimo_shot_rival = shot_rival
            try:
                sx, sy = float(rival['x']), float(rival['y'])
                ang_rival = float(rival['angle'])
                dmg = int(rival.get('dmg', 25))
            except Exception:
                sx = sy = ang_rival = dmg = None
            if sx is not None:
                dist = math.hypot(self.player.x - sx, self.player.y - sy)
                delta = _diff_angulo(_angulo_hacia(sx, sy, self.player.x, self.player.y), ang_rival)
                tol = max(0.07, 0.4 / max(dist, 0.5))
                if abs(delta) < tol and _los(self, sx, sy, self.player.x, self.player.y):
                    self.player.health -= dmg
                    self.object_renderer.player_damage()
                    self.sound.player_pain.play()
                    if self.player.health < 1:
                        self._resultado = 'DERROTA'
                        self.state = 'game_over'
                        pg.mouse.set_visible(True)
                        pg.event.set_grab(False)
        if int(rival.get('health', 100)) < 1 and self.state == 'playing':
            self.add_score(PVP_KILL_BONUS, is_kill=True)
            self._resultado = 'VICTORIA'
            self.state = 'game_over'
            pg.mouse.set_visible(True)
            pg.event.set_grab(False)

    def draw_pvp_hud(self):
        rival = self.net.obtener_rival() if self.net else None
        if rival is None:
            texto = f'Buscando rival... | PUNTOS {self.score}'
        else:
            try:
                dist = math.hypot(float(rival['x']) - self.player.x,
                                  float(rival['y']) - self.player.y)
                texto = f"RIVAL HP {int(rival.get('health', 100))} | Dist {dist:.1f} | PUNTOS {self.score}"
            except Exception:
                texto = f'RIVAL | PUNTOS {self.score}'
        img = self.font_hud.render(texto, True, MENU_COLORS['acento'])
        self.screen.blit(img, img.get_rect(topright=(WIDTH - 10, 50)))

    #  loop principal 
    def update(self):
        if self.state != 'playing':
            self.delta_time = self.clock.tick(60)
            return
        self.player.update()
        self.raycasting.update()
        self.object_handler.update()
        if self.pvp:
            self.update_pvp()
            if self.remote is not None:
                self.remote.update(self.net.obtener_rival() if self.net else None)
        self.weapon.update()
        self.check_level_complete()
        pg.display.flip()
        self.delta_time = self.clock.tick(FPS)
        pg.display.set_caption(f'{self.clock.get_fps() :.1f}')

    def draw(self):
        if self.state == 'menu':
            self.draw_menu()
            pg.display.flip()  # update() no hace flip fuera de 'playing'
        elif self.state == 'playing':
            self.object_renderer.draw()
            self.weapon.draw()
            if self.pvp:
                self.draw_pvp_hud()
        elif self.state == 'paused':
            self.object_renderer.draw()
            self.draw_overlay('PAUSA', [('REANUDAR', 'resumir'), ('SALIR AL MENU', 'menu')])
            pg.display.flip()
        elif self.state == 'game_over':
            titulo = self._resultado or 'FIN DE LA PARTIDA'
            self.draw_overlay(titulo, [('VOLVER AL MENU', 'menu')])
            pg.display.flip()

    def draw_texto(self, texto, fuente, color, x, y):
        img = fuente.render(texto, True, color)
        self.screen.blit(img, img.get_rect(center=(x, y)))
        return img.get_rect(center=(x, y))

    def boton(self, texto, x, y, ancho=420, alto=58):
        rect = pg.Rect(x - ancho // 2, y - alto // 2, ancho, alto)
        hover = rect.collidepoint(pg.mouse.get_pos())
        pg.draw.rect(self.screen, MENU_COLORS['hover'] if hover else MENU_COLORS['boton'],
                     rect, border_radius=8)
        pg.draw.rect(self.screen, MENU_COLORS['acento'], rect, 2, border_radius=8)
        self.draw_texto(texto, self.font_boton, MENU_COLORS['texto'], x, y)
        return rect

    def draw_overlay(self, titulo, botones):
        overlay = pg.Surface((WIDTH, HEIGHT), pg.SRCALPHA)
        overlay.fill((0, 0, 0, 160))
        self.screen.blit(overlay, (0, 0))
        self.draw_texto(titulo, self.font_titulo, MENU_COLORS['acento'], HALF_WIDTH, HALF_HEIGHT - 140)
        self.botones = []
        for i, (texto, accion) in enumerate(botones):
            self.botones.append((self.boton(texto, HALF_WIDTH, HALF_HEIGHT - 40 + i * 80), accion))

    def draw_menu(self):
        self.screen.fill(MENU_COLORS['fondo'])
        self.botones = []
        cx = HALF_WIDTH
        if self.menu_estado == 'MENU':
            self.draw_texto('ECHOES OF NEXUS', self.font_titulo, MENU_COLORS['acento'], cx, 180)
            self.draw_texto('Multijugador LAN por Ethernet - Duelo PvP', self.font_sub,
                            MENU_COLORS['texto'], cx, 235)
            self.botones.append((self.boton('JUGAR SOLO', cx, 340), 'solo'))
            self.botones.append((self.boton('CREAR PARTIDA (HOST)', cx, 420), 'host'))
            self.botones.append((self.boton('UNIRSE A PARTIDA', cx, 500), 'join'))
            self.botones.append((self.boton('SALIR', cx, 580), 'salir'))
        elif self.menu_estado == 'INGRESAR_IP':
            self.draw_texto('UNIRSE A PARTIDA', self.font_titulo, MENU_COLORS['acento'], cx, 180)
            self.draw_texto('Ingresa la IP del Servidor:', self.font_sub, MENU_COLORS['texto'], cx, 280)
            rect = pg.Rect(cx - 260, 310, 520, 60)
            pg.draw.rect(self.screen, MENU_COLORS['input'], rect, border_radius=8)
            pg.draw.rect(self.screen, MENU_COLORS['acento'], rect, 2, border_radius=8)
            self.draw_texto(self.ip_texto or '...', self.font_boton, MENU_COLORS['texto'], cx, 340)
            self.botones.append((self.boton('CONECTAR', cx, 440), 'conectar'))
            self.botones.append((self.boton('VOLVER', cx, 520), 'volver'))
        elif self.menu_estado == 'ESPERANDO':
            self.draw_texto('ESPERANDO JUGADOR...', self.font_titulo, MENU_COLORS['acento'], cx, 240)
            self.draw_texto(f'Tu IP: {self.ip_local}  Puerto: {PUERTO}', self.font_sub,
                            MENU_COLORS['texto'], cx, 300)
            self.draw_texto('El otro jugador debe ingresar esta IP. Si no conecta,',
                            self.font_sub, MENU_COLORS['texto'], cx, 340)
            self.draw_texto('permite Python/puerto 5555 en el firewall.', self.font_sub,
                            MENU_COLORS['texto'], cx, 370)
            self.botones.append((self.boton('CANCELAR', cx, 450), 'cancelar'))
        elif self.menu_estado == 'CONECTANDO':
            self.draw_texto('CONECTANDO...', self.font_titulo, MENU_COLORS['acento'], cx, 240)
            self.draw_texto(f'{self.ip_texto}:{PUERTO}', self.font_sub, MENU_COLORS['texto'], cx, 300)
            self.botones.append((self.boton('CANCELAR', cx, 400), 'cancelar'))
        if self.mensaje_error:
            self.draw_texto(self.mensaje_error, self.font_sub, (255, 120, 120), cx, 700)
        self.draw_texto('WASD mover - Raton mirar - Click disparar - ESC pausa',
                        self.font_sub, MENU_COLORS['texto'], cx, HEIGHT - 40)
        if self.menu_estado == 'ESPERANDO':
            self._host_poll()
        elif self.menu_estado == 'CONECTANDO':
            self._join_poll()

    def _accion_menu(self, accion):
        if accion == 'solo':
            self.mode = 'solo'
            self.pvp = False
            self.new_game()
            self._entrar_juego()
        elif accion == 'host':
            self._host_escuchar()
        elif accion == 'join':
            self.menu_estado = 'INGRESAR_IP'
            self.mensaje_error = ''
        elif accion == 'conectar':
            self._join_iniciar()
        elif accion in ('volver', 'cancelar'):
            self._entrar_menu()
        elif accion == 'salir':
            pg.quit()
            sys.exit()

    def check_events(self):
        for event in pg.event.get():
            if event.type == pg.QUIT:
                self._cerrar_red()
                pg.quit()
                sys.exit()
            if self.state == 'menu':
                if event.type == pg.KEYDOWN:
                    if event.key == pg.K_ESCAPE:
                        if self.menu_estado == 'MENU':
                            pg.quit()
                            sys.exit()
                        self._entrar_menu()
                    elif self.menu_estado == 'INGRESAR_IP':
                        if event.key == pg.K_RETURN:
                            self._join_iniciar()
                        elif event.key == pg.K_BACKSPACE:
                            self.ip_texto = self.ip_texto[:-1]
                        elif event.unicode.isdigit() or event.unicode in '.:':
                            if len(self.ip_texto) < 21:
                                self.ip_texto += event.unicode
                elif event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
                    for rect, accion in list(self.botones):
                        if rect.collidepoint(event.pos):
                            self._accion_menu(accion)
                            break
                continue
            if event.type == pg.KEYDOWN and event.key == pg.K_ESCAPE:
                if self.state == 'playing':
                    self.state = 'paused'
                    pg.mouse.set_visible(True)
                    pg.event.set_grab(False)
                elif self.state == 'paused':
                    self._entrar_juego()
                elif self.state == 'game_over':
                    self._entrar_menu()
                continue
            if self.state in ('paused', 'game_over'):
                if event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
                    for rect, accion in list(self.botones):
                        if rect.collidepoint(event.pos):
                            if accion == 'resumir':
                                self._entrar_juego()
                            else:
                                self._entrar_menu()
                            break
                continue
            if event.type == self.global_event:
                self.global_trigger = True
            self.player.single_fire_event(event)

    def run(self):
        while True:
            self.draw()
            self.check_events()
            self.update()


if __name__ == '__main__':
    game = Game()
    game.run()


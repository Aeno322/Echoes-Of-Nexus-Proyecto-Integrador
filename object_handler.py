from sprite_object import *
from npc import *
from collections import deque
import random
from random import randint, choices, randrange


class WeaponPickup:
    """Pickup de arma que flota en el mapa hasta que el jugador lo recoge."""

    def __init__(self, game, weapon_id, pos, sprite_path='resources/sprites/static_sprites/candlebra.png'):
        cfg = next(w for w in WEAPON_TYPES if w['id'] == weapon_id)
        self.weapon_id = weapon_id
        self.cfg = cfg
        self.sprite = SpriteObject(game=game, path=sprite_path, pos=pos, scale=0.35, shift=0.0)
        self.game = game
        self.x, self.y = pos
        self.life = pg.time.get_ticks()
        self.collected = False

    def update(self):
        self.sprite.update()
        if pg.time.get_ticks() - self.life > WEAPON_PICKUP_LIFETIME:
            self.collected = True
            self.game.object_handler.on_pickup_expired(self)

    def check_pickup(self):
        if not self.collected and abs(self.x - self.game.player.x) < 0.7 and abs(self.y - self.game.player.y) < 0.7:
            self.game.object_handler.on_pickup_collected(self)


class ObjectHandler:
    def __init__(self, game):
        self.game = game
        self.sprite_list = []
        self.npc_list = []
        self.pickups = []
        self.npc_positions = {}
        self.npc_sprite_path = 'resources/sprites/npc/'
        self.static_sprite_path = 'resources/sprites/static_sprites/'
        self.anim_sprite_path = 'resources/sprites/animated_sprites/'
        add_sprite = self.add_sprite
        add_npc = self.add_npc
        self.npc_positions = {}

        self.npc_types = [SoldierNPC, CacoDemonNPC, CyberDemonNPC]
        self.restricted_area = {(i, j) for i in range(10) for j in range(10)}
        self.spawn_timer = 0
        # 4 armas únicas por nivel, en orden aleatorio; la inicial no se genera en mapa
        self.pending_weapons = [w['id'] for w in WEAPON_TYPES if w['id'] != WEAPON_STARTING]
        random.shuffle(self.pending_weapons)
        self.spawned_weapon_ids = set()
        self.collected_weapon_ids = set()
        self.respawn_queue = []  # (weapon_id, scheduled_time)
        self._populate_statics()

    def _populate_statics(self):
        add_sprite = self.add_sprite
        add_sprite(AnimatedSprite(self.game))
        add_sprite(AnimatedSprite(self.game, pos=(1.5, 1.5)))
        add_sprite(AnimatedSprite(self.game, pos=(1.5, 7.5)))
        add_sprite(AnimatedSprite(self.game, pos=(5.5, 3.25)))
        add_sprite(AnimatedSprite(self.game, pos=(5.5, 4.75)))
        add_sprite(AnimatedSprite(self.game, pos=(7.5, 2.5)))
        add_sprite(AnimatedSprite(self.game, pos=(7.5, 5.5)))
        add_sprite(AnimatedSprite(self.game, pos=(14.5, 1.5)))
        add_sprite(AnimatedSprite(self.game, pos=(14.5, 4.5)))
        add_sprite(AnimatedSprite(self.game, path=self.anim_sprite_path + 'red_light/0.png', pos=(14.5, 5.5)))
        add_sprite(AnimatedSprite(self.game, path=self.anim_sprite_path + 'red_light/0.png', pos=(14.5, 7.5)))
        add_sprite(AnimatedSprite(self.game, path=self.anim_sprite_path + 'red_light/0.png', pos=(12.5, 7.5)))
        add_sprite(AnimatedSprite(self.game, path=self.anim_sprite_path + 'red_light/0.png', pos=(9.5, 7.5)))
        add_sprite(AnimatedSprite(self.game, path=self.anim_sprite_path + 'red_light/0.png', pos=(14.5, 12.5)))
        add_sprite(AnimatedSprite(self.game, path=self.anim_sprite_path + 'red_light/0.png', pos=(9.5, 20.5)))
        add_sprite(AnimatedSprite(self.game, path=self.anim_sprite_path + 'red_light/0.png', pos=(10.5, 20.5)))
        add_sprite(AnimatedSprite(self.game, path=self.anim_sprite_path + 'red_light/0.png', pos=(3.5, 14.5)))
        add_sprite(AnimatedSprite(self.game, path=self.anim_sprite_path + 'red_light/0.png', pos=(3.5, 18.5)))
        add_sprite(AnimatedSprite(self.game, pos=(14.5, 24.5)))
        add_sprite(AnimatedSprite(self.game, pos=(14.5, 30.5)))
        add_sprite(AnimatedSprite(self.game, pos=(1.5, 30.5)))
        add_sprite(AnimatedSprite(self.game, pos=(1.5, 24.5)))

    def _free_cell(self, min_dist=5):
        player_pos = self.game.player.map_pos
        for _ in range(200):
            pos = x, y = randrange(self.game.map.cols), randrange(self.game.map.rows)
            if pos in self.game.map.world_map or pos in self.restricted_area or pos in self.game.object_handler.npc_positions:
                continue
            if abs(pos[0] - player_pos[0]) + abs(pos[1] - player_pos[1]) < min_dist:
                continue
            return (x + 0.5, y + 0.5)
        return None

    def spawn_npc(self):
        cfg = LEVELS[self.game.level - 1]
        alive = sum(1 for npc in self.npc_list if npc.alive)
        if alive >= cfg['max_enemies']:
            return
        pos = self._free_cell()
        if pos is None:
            return
        npc = choices(self.npc_types, cfg['weights'])[0]
        n = npc(self.game, pos=pos)
        n.speed *= cfg['speed_mult']
        n.attack_damage = max(1, int(n.attack_damage * cfg['damage_mult']))
        n.accuracy = min(0.6, n.accuracy + (cfg['speed_mult'] - 1) * 0.1)
        self.add_npc(n)

    def _active_weapon_ids(self):
        return {p.weapon_id for p in self.pickups if not p.collected}

    def _create_pickup(self, weapon_id):
        pos = self._free_cell(min_dist=3)
        if pos is None:
            return False
        self.pickups.append(WeaponPickup(self.game, weapon_id, pos))
        self.spawned_weapon_ids.add(weapon_id)
        return True

    def _update_weapon_spawns(self, now):
        start = self.game.level_start_time
        if not start:
            return
        elapsed = now - start
        # 1) generar armas pendientes en sus tiempos programados
        while self.pending_weapons and elapsed >= WEAPON_SPAWN_TIMES[len(self.spawned_weapon_ids)]:
            weapon_id = self.pending_weapons.pop(0)
            if not self._create_pickup(weapon_id):
                self.pending_weapons.insert(0, weapon_id)
                break
        # 2) reaparición de armas expiradas (nueva posición, 5 s después)
        due = [q for q in self.respawn_queue if now >= q[1]]
        for weapon_id, scheduled in due:
            self.respawn_queue[:] = [q for q in self.respawn_queue if q[0] != weapon_id]
            if weapon_id not in self.collected_weapon_ids and weapon_id not in self._active_weapon_ids():
                if not self._create_pickup(weapon_id):
                    self.respawn_queue.append((weapon_id, scheduled + WEAPON_RESPAWN_DELAY))

    def spawn_pickup(self):
        # compatibilidad: genera la siguiente arma pendiente (orden aleatorio)
        if self.pending_weapons:
            self._create_pickup(self.pending_weapons.pop(0))

    def on_pickup_collected(self, pickup):
        player = self.game.player
        if pickup.weapon_id not in player.weapons:
            player.weapons.append(pickup.weapon_id)
        player.current_weapon_idx = player.weapons.index(pickup.weapon_id)
        self.game.weapon.equip(pickup.weapon_id)
        self.collected_weapon_ids.add(pickup.weapon_id)
        pickup.collected = True
        if self.game.sound:
            self.game.sound.shotgun.play()

    def on_pickup_expired(self, pickup):
        if pickup.weapon_id in self.collected_weapon_ids:
            return
        if any(w == pickup.weapon_id for w, _ in self.respawn_queue):
            return
        self.respawn_queue.append((pickup.weapon_id, pg.time.get_ticks() + WEAPON_RESPAWN_DELAY))

    def on_npc_hit(self, npc):
        pass

    def reset(self):
        self.npc_list = []
        self.pickups = []
        self.sprite_list = []
        self.spawn_timer = 0
        self.pending_weapons = [w['id'] for w in WEAPON_TYPES if w['id'] != WEAPON_STARTING]
        random.shuffle(self.pending_weapons)
        self.spawned_weapon_ids = set()
        self.collected_weapon_ids = set()
        self.respawn_queue = []
        self._populate_statics()

    def check_win(self):
        pass

    def update(self):
        if getattr(self.game, 'pvp', False):
            # Duelo PvP: sin NPCs ni pickups (serian simulaciones divergentes por peer)
            self.npc_list = []
            self.pickups = []
            [sprite.update() for sprite in self.sprite_list]
            return
        self.npc_positions = {npc.map_pos for npc in self.npc_list if npc.alive}
        cfg = LEVELS[self.game.level - 1]
        now = pg.time.get_ticks()
        if self.game.level_start_time and now - self.spawn_timer >= self._next_spawn_delay:
            self.spawn_timer = now
            self._next_spawn_delay = randint(*cfg['spawn_interval'])
            for _ in range(cfg['burst']):
                self.spawn_npc()
        self._update_weapon_spawns(now)
        [sprite.update() for sprite in self.sprite_list]
        self.npc_list[:] = [npc for npc in self.npc_list if npc.alive or not npc.alive]
        [npc.update() for npc in self.npc_list]
        for pickup in list(self.pickups):
            pickup.update()
            pickup.check_pickup()
        self.pickups[:] = [p for p in self.pickups if not p.collected]

    def add_npc(self, npc):
        self.npc_list.append(npc)

    def add_sprite(self, sprite):
        self.sprite_list.append(sprite)

    @property
    def _next_spawn_delay(self):
        cfg = LEVELS[self.game.level - 1]
        if not hasattr(self, '_spawn_delay'):
            self._spawn_delay = randint(*cfg['spawn_interval'])
        return self._spawn_delay

    @_next_spawn_delay.setter
    def _next_spawn_delay(self, value):
        self._spawn_delay = value

from sprite_object import *
from collections import deque
import pygame as pg


def _get_weapon_config(weapon_id):
    for w in WEAPON_TYPES:
        if w['id'] == weapon_id:
            return w
    return WEAPON_TYPES[1]


def _tint_image(img, tint):
    if tint is None:
        return img
    surf = img.copy()
    surf.fill(tint, special_flags=pg.BLEND_RGB_ADD)
    return surf


class Weapon(AnimatedSprite):
    def __init__(self, game, path='resources/sprites/weapon/shotgun/0.png', scale=0.4, animation_time=90):
        super().__init__(game=game, path=path, scale=scale, animation_time=animation_time)
        self.base_images = [img for img in self.images]
        self.weapon_pos = (HALF_WIDTH - self.base_images[0].get_width() * scale // 2,
                           HEIGHT - self.base_images[0].get_height() * scale)
        self.current_weapon = _get_weapon_config('shotgun')
        self.reloading = False
        self.frame_counter = 0
        self.damage = self.current_weapon['damage']
        self.cooldown = self.current_weapon['cooldown']
        self.last_shot_time = 0
        self._rebuild(self.current_weapon)

    def _rebuild(self, cfg):
        scale = cfg['scale']
        raw = self.base_images
        tint = cfg.get('tint')
        self.images = deque([pg.transform.smoothscale(_tint_image(img, tint),
                                                       (max(1, int(img.get_width() * scale)), max(1, int(img.get_height() * scale))))
                             for img in raw])
        self.image = self.images[0]
        self.num_images = len(self.images)
        self.animation_time = cfg.get('animation_time', 90)
        self.damage = cfg['damage']
        self.cooldown = cfg['cooldown']
        self.weapon_pos = (HALF_WIDTH - self.images[0].get_width() // 2, HEIGHT - self.images[0].get_height())

    def equip(self, weapon_id):
        self.current_weapon = _get_weapon_config(weapon_id)
        self._rebuild(self.current_weapon)
        self.reloading = False
        self.frame_counter = 0

    def can_shoot(self):
        if self.reloading:
            return False
        return pg.time.get_ticks() - self.last_shot_time >= self.cooldown

    def animate_shot(self):
        if self.reloading:
            self.game.player.shot = False
            if self.animation_trigger:
                self.images.rotate(-1)
                self.image = self.images[0]
                self.frame_counter += 1
                if self.frame_counter >= self.num_images:
                    self.reloading = False
                    self.frame_counter = 0

    def draw(self):
        self.game.screen.blit(self.images[0], self.weapon_pos)

    def update(self):
        self.check_animation_time()
        self.animate_shot()

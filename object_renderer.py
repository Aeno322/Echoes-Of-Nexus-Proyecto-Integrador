import pygame as pg
from settings import *


class ObjectRenderer:
    def __init__(self, game):
        self.game = game
        self.screen = game.screen
        self.wall_textures = self.load_wall_textures()
        self.sky_image = self.get_texture('resources/textures/sky.png', (WIDTH, HALF_HEIGHT))
        self.sky_offset = 0
        self.blood_screen = self.get_texture('resources/textures/blood_screen.png', RES)
        self.digit_size = 90
        self.digit_images = [self.get_texture(f'resources/textures/digits/{i}.png', [self.digit_size] * 2)
                             for i in range(11)]
        self.digits = dict(zip(map(str, range(11)), self.digit_images))
        self.game_over_image = self.get_texture('resources/textures/game_over.png', RES)
        self.win_image = self.get_texture('resources/textures/win.png', RES)

    def draw(self):
        self.draw_background()
        self.render_game_objects()
        self.draw_player_health()
        self.draw_hud()

    def win(self):
        self.screen.blit(self.win_image, (0, 0))

    def game_over(self):
        self.screen.blit(self.game_over_image, (0, 0))

    def draw_player_health(self):
        health = str(self.game.player.health)
        for i, char in enumerate(health):
            self.screen.blit(self.digits[char], (i * self.digit_size, 0))
        self.screen.blit(self.digits['10'], ((i + 1) * self.digit_size, 0))

    def draw_hud(self):
        try:
            time_left = self.game.time_left()
            seconds = int(time_left // 1000)
            minutes, secs = divmod(seconds, 60)
            text = f'Nivel {self.game.level}/{len(LEVELS)}  {minutes}:{secs:02d}'
        except Exception:
            text = 'Nivel 1/3'
        weapons = getattr(self.game.player, 'weapons', ['shotgun'])
        current = self.game.weapon.current_weapon.get('name', 'Escopeta') if hasattr(self.game, 'weapon') else 'Escopeta'
        text += f' | {current}'
        score = getattr(self.game, 'score', 0)
        kills = getattr(self.game, 'kills', 0)
        text += f' | PUNTOS {score}  BAJAS {kills}'
        try:
            font = pg.font.SysFont('Arial', 28, bold=True)
            label = font.render(text, True, (255, 255, 255))
            rect = label.get_rect(topright=(WIDTH - 10, 10))
            self.screen.blit(label, rect)
            if pg.time.get_ticks() - getattr(self.game, 'last_score_time', -2000) < 1500:
                gain = getattr(self.game, 'last_score_gain', 0)
                popup = font.render(f'+{gain}', True, (255, 215, 0))
                self.screen.blit(popup, popup.get_rect(center=(HALF_WIDTH, HALF_HEIGHT - 80)))
        except Exception:
            pass

    def player_damage(self):
        self.screen.blit(self.blood_screen, (0, 0))

    def draw_background(self):
        self.sky_offset = (self.sky_offset + 4.5 * self.game.player.rel) % WIDTH
        self.screen.blit(self.sky_image, (-self.sky_offset, 0))
        self.screen.blit(self.sky_image, (-self.sky_offset + WIDTH, 0))
        # floor
        pg.draw.rect(self.screen, FLOOR_COLOR, (0, HALF_HEIGHT, WIDTH, HEIGHT))

    def render_game_objects(self):
        list_objects = sorted(self.game.raycasting.objects_to_render, key=lambda t: t[0], reverse=True)
        for depth, image, pos in list_objects:
            self.screen.blit(image, pos)

    @staticmethod
    def get_texture(path, res=(TEXTURE_SIZE, TEXTURE_SIZE)):
        texture = pg.image.load(path).convert_alpha()
        return pg.transform.scale(texture, res)

    def load_wall_textures(self):
        return {
            1: self.get_texture('resources/textures/1.png'),
            2: self.get_texture('resources/textures/2.png'),
            3: self.get_texture('resources/textures/3.png'),
            4: self.get_texture('resources/textures/4.png'),
            5: self.get_texture('resources/textures/5.png'),
        }
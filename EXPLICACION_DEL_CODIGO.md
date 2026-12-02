# Echoes of Nexus — Explicación Detallada y Específica del Código

> **Propósito de este documento:** explicar *para qué funciona cada parte del código*, archivo por archivo, clase por clase, función por función y variable por variable, sin modificar la base del juego.
>
> **Motor:** Raycasting 3D tipo Doom/Wolfenstein en Python + Pygame. No es un 3D real con OpenGL, es pseudo-3D: el mapa es una rejilla 2D y el renderizado se hace lanzando rayos desde los ojos del jugador.
>
> **Modos:** `solo` (campaña contra NPCs con niveles y temporizador) y `pvp` (duelo LAN por red local contra otro jugador humano, sin NPCs).
>
> **Punto de entrada real:** `main.py` → `if __name__ == '__main__': Game().run()`. El archivo `menu.py` solo es un lanzador que abre `main.py` en un subproceso, y `juego_red.py` es una entrada alterna por consola para unirse a PvP sin pasar por el menú gráfico.

---

## 1. Visión general / arquitectura

```
main.py (Game)
  ├── settings.py      → constantes globales (resolución, FPS, armas, niveles)
  ├── map.py           → mapas 2D por nivel (world_map)
  ├── player.py        → movimiento, ratón, vida, disparo, armas que posee
  ├── raycasting.py    → cálculo de paredes (DDA-like) y columnas en pantalla
  ├── sprite_object.py → proyección de cualquier sprite (base de todo)
  ├── npc.py           → IA enemiga (Soldier, CacoDemon, CyberDemon)
  ├── object_handler.py→ spawns de NPCs, pickups de armas, sprites estáticos
  ├── object_renderer.py→ dibujo: cielo, suelo, paredes, HUD, sangre, HUD nivel/tiempo
  ├── weapon.py        → arma en primera persona (animación, daño, cooldown)
  ├── sound.py         → sonidos y música
  ├── pathfinding.py   → BFS para que los NPCs encuentren camino hacia el jugador
  ├── net.py           → red P2P TCP (envío/recepción JSON por línea, ~30 Hz)
  ├── menu.py          → lanzador externo (abre main.py)
  └── juego_red.py     → lanzador CLI de red (abre Game en modo PvP)
```

### Bucle principal (`main.py:528-532`)

```python
while True:
    self.check_events()  # entrada (teclado / ratón / red)
    self.update()        # lógica (jugador, raycasting, objetos, armas, PvP)
    self.draw()          # dibujo (renderer, arma, HUD)
```

Flujo por frame en modo `playing` (`main.py:357-372`):
1. `player.update()` → movimiento + ratón + regeneración de vida.
2. `raycasting.update()` → calcula profundidad de cada rayo y prepara columnas de pared.
3. `object_handler.update()` → actualiza NPCs, sprites, pickups, spawns.
4. Si PvP → `update_pvp()` (enviar estado, recibir daño, check victoria/derrota).
5. `weapon.update()` → animación de disparo / recarga.
6. `check_level_complete()` → si el tiempo del nivel se acabó, pasa al siguiente (solo).
7. `flip()` + `tick(FPS)` (= ilimitado, 0).

---

## 2. `settings.py` — Configuración global

> Todo lo que se importa con `from settings import *` en casi todos los archivos. Cambiar aquí cambia todo el juego.

| Bloque | Qué es | Para qué sirve |
|---|---|---|
| `RES / WIDTH, HEIGHT = 1920, 1080` | Resolución de ventana | Tamaño de la pantalla de Pygame. |
| `HALF_WIDTH, HALF_HEIGHT` | Mitad de la resolución | Centro de pantalla, posición de la mira/arma, posición de proyección. |
| `FPS = 0` | Límite de FPS | `0` en Pygame = sin límite, el juego va tan rápido como el CPU pueda. El delta_time se usa para compensar. |
| `PLAYER_POS = (1.5, 5)` | Posición inicial del jugador en el mapa (celda del grid) | Coordenadas del mundo en unidades de celda. `1.5` = centro de la celda 1. |
| `PLAYER_ANGLE = 0` | Ángulo inicial (0 rad = mirando al este +X) | Dirección de la cámara. |
| `PLAYER_SPEED = 0.004` | Velocidad por milisegundo de delta_time | Velocidad de desplazamiento. Se multiplica por `delta_time`. |
| `PLAYER_ROT_SPEED = 0.002` | Velocidad de giro por teclado (actualmente comentada) | Antes las flechas ←→ giraban; hoy el giro es solo con ratón. |
| `PLAYER_SIZE_SCALE = 60` | Radio del jugador para colisiones | Se usa en `player.check_wall_collision`: `dx * scale / delta_time...` para que la colisión no dependa de la velocidad de frame. |
| `PLAYER_MAX_HEALTH = 100` | Vida máxima | Base para regeneración, HUD, NPC remoto y PvP. |
| `MOUSE_SENSITIVITY = 0.0001` | Sensibilidad del ratón | Multiplica el movimiento relativo del ratón por el giro en radianes. |
| `MOUSE_MAX_REL = 40` | Tope de píxeles por frame para el ratón | Evita giros bruscos si el ratón se mueve mucho en un frame. |
| `MOUSE_BORDER_LEFT = 100` / `MOUSE_BORDER_RIGHT = WIDTH-100` | Bordes invisibles para recentrar el ratón | Cuando el ratón toca un borde, se devuelve al centro. Así nunca "se acaba" la pantalla (estilo FPS). |
| `FLOOR_COLOR = (30,30,30)` | Color del suelo | Se rellena la mitad inferior de la pantalla con este gris. |
| `FOV = pi/3 (60°)` / `HALF_FOV` | Campo de visión | El ángulo total que ve el jugador. Define qué rayos se lanzan y el `SCREEN_DIST`. |
| `NUM_RAYS = WIDTH // 2 (960)` | Número de rayos | Uno cada 2 píxeles de ancho. Divide la pantalla en 960 columnas verticales de 2px. |
| `HALF_NUM_RAYS` / `DELTA_ANGLE = FOV/NUM_RAYS` | Mitad de rayos y delta entre rayos | Para centrar el rayo y para proyectar sprites (`delta_rays = delta / DELTA_ANGLE`). |
| `MAX_DEPTH = 20` | Distancia máxima de visión | Hasta dónde busca paredes cada rayo (en pasos de 1 celda). |
| `SCREEN_DIST = HALF_WIDTH / tan(HALF_FOV)` | Distancia de la proyectora | Constante óptica: `proj_height = SCREEN_DIST / depth`. |
| `SCALE = WIDTH // NUM_RAYS (=2)` | Ancho de cada columna en pantalla | Grosor de cada franja vertical de pared. |
| `TEXTURE_SIZE = 256` | Tamaño de cada textura de pared | Las imágenes de pared se cargan a 256×256 y se recortan por columna. |
| `LEVEL_DURATION = 180000 ms = 3 min` | Duración de cada nivel (solo) | Al llegar a 0, `next_level()` avanza automáticamente. |
| `LEVELS` (lista de 3 dicts) | Definición de dificultad por nivel | Ver tabla abajo. |
| `WEAPON_TYPES` (lista de 4 dicts) | Catálogo de armas | Ver tabla abajo. |
| `WEAPON_SPAWN_TIMES = (20000, 60000, 100000, 140000)` | Instantes de aparición de armas en el nivel | A los 20s, 60s, 100s y 140s aparece un pickup de arma. |
| `WEAPON_PICKUP_LIFETIME = 60000` | Vida de cada pickup no recogido | Desaparece a los 60s y entra en cola de respawn. |
| `WEAPON_RESPAWN_DELAY = 5000` | Espera antes de reaparecer una arma expirada | 5s tras expirar, en una posición nueva. |
| `WEAPON_STARTING = 'shotgun'` | Arma inicial | Se excluye de los pickups del mapa (ya la tienes). |

### Sub-tabla: `LEVELS`

| Nivel | `spawn_interval` | `max_enemies` | `weights` [Soldier, Caco, Cyber] | `speed_mult` | `damage_mult` | `burst` |
|---|---|---|---|---|---|---|
| 1 | 6–8s | 8 | 90% / 10% / 0% | 0.85 | 0.8 | 1 |
| 2 | 3–4.5s | 12 | 70% / 25% / 5% | 1.0 | 1.0 | 2 |
| 3 | 1.5–2.5s | 16 | 50% / 35% / 15% | 1.15 | 1.25 | 3 |

- `spawn_interval`: cada cuánto tiempo se intenta spawnear.
- `max_enemies`: tope de NPCs vivos simultáneos.
- `weights`: probabilidad de qué tipo de NPC genera.
- `speed_mult / damage_mult`: multiplicadores aplicados al NPC al crear (`object_handler.spawn_npc`).
- `burst`: cuántos NPCs se crean de golpe cada vez que toca spawnear.

### Sub-tabla: `WEAPON_TYPES`

| `id` | `name` | `damage` | `cooldown` | `scale` | `tint` | `animation_time` |
|---|---|---|---|---|---|---|
| `pistol` | Pistola | 25 | 250ms | 0.3 | Azul (180,180,255) | 90 |
| `shotgun` | Escopeta | 50 | 700ms | 0.4 | Sin tinte | 90 |
| `machinegun` | Ametralladora | 15 | 120ms | 0.35 | Naranja (255,180,120) | 90 |
| `rocket` | Lanzacohetes | 120 | 1200ms | 0.5 | Rojo (255,120,120) | 90 |

---

## 3. `map.py` — Mapas 2D

### `_ = False` (línea 3)
Alias: `False` para que el diseñador del mapa escriba `_` en lugar de `0`. `_` = celda vacía, libre, transitable.

### `mini_map`, `map_level_2`, `map_level_3` (líneas 4–113)
Matrices 2D de **30 columnas × 40 filas** (nivel 1) y **30×30** (niveles 2 y 3).
- Cada celda es un `int` de **0 a 5**:
  - `0`/`_` → vacío (suelo libre).
  - `1`, `2`, `3`, `4`, `5` → pared con textura número N (`resources/textures/N.png`).
- Los bordes casi siempre son `1` o `3` para encerrar el mapa.

### `MAPS = [mini_map, map_level_2, map_level_3]` (línea 115)
Lista: índice `level-1` → mapa del nivel. `LEVELS` en `settings` y `MAPS` aquí deben tener la misma cantidad de niveles (3).

### `class Map` (líneas 118–136)

| Miembro | Para qué sirve |
|---|---|
| `__init__(game, level)` | Toma el índice del nivel, elige el mapa correcto con `MAPS[min(max(level-1,0), len-1)]` (evita índice negativo o fuera de rango), guarda `rows` y `cols`, y llama a `get_map()`. |
| `get_map()` | Recorre la matriz 2D y, si la celda es no-vacía (`if value:`), guarda `world_map[(i, j)] = value`. `world_map` es un **dict** {(x,y): textura} que se usa en todo el juego para colisiones, raycasting y pathfinding. Solo guarda paredes, no suelo. |
| `draw()` | Método de debug para dibujar el mapa en rectángulos grises. No se usa en el flujo normal (quedó como útil de desarrollo). |

**Por qué dict y no lista:** O(1) para saber si una celda es pared: `(x,y) in world_map`.

---

## 4. `player.py` — El jugador

### `class Player` (líneas 6–133)

| Atributo / método | Función exacta |
|---|---|
| `__init__` | `x,y = PLAYER_POS`, `angle = 0`, `shot=False` (si disparó este frame), `health=100`, `rel=0` (movimiento relativo del ratón), `health_recovery_delay=700ms`, `time_prev=ticks`, `weapons=['shotgun']` (inventario), `current_weapon_idx=0`, `diag_move_corr = 1/sqrt(2)` (≈0.7071). |
| `recover_health()` | Si pasó el delay de 700ms y la vida < máx, suma **+1** de vida. Es la regeneración lenta. |
| `check_health_recovery_delay()` | Compara `ticks - time_prev > 700` y actualiza `time_prev`. Retorna `True` si toca regenerar. |
| `check_game_over()` | Si vida < 1 → muestra pantalla de Game Over, espera 1500ms, y reinicia con `game.new_game()`. |
| `get_damage(damage)` | Resta daño, muestra sangre (`player_damage()`), reproduce sonido de dolor y chequea Game Over. Es el **único** camino por el que un NPC/PvP puede quitar vida. |
| `single_fire_event(event)` | Manejador de disparo y cambio de arma. Si click izquierdo del ratón y no está ya disparando y `weapon.can_shoot()` → suena escopeta, marca `shot=True`, pone `weapon.reloading=True` y guarda `last_shot_time`. Si tecla `1..4` → cambia `current_weapon_idx` y llama `weapon.equip()`. |
| `movement()` | Movimiento WASD con corrección de diagonal: suma los vectores `dx,dy` (adelante/atrás = cos/sin del ángulo, izquierda/derecha = perpendicular), multiplica por `speed = PLAYER_SPEED * delta_time`, y si se presionó más de una tecla aplica `diag_move_corr` para no ir más rápido en diagonal. Luego `check_wall_collision(dx,dy)` mueve solo si no choca. También normaliza el ángulo `% tau`. |
| `check_wall(x,y)` | `(x,y) not in world_map` → ¿no es pared? |
| `check_wall_collision(dx,dy)` | Mueve en X y en Y **por separado** (deslizamiento de paredes). Calcula `scale = PLAYER_SIZE_SCALE / delta_time` para que la colisión sea independiente del FPS. |
| `draw()` | Método de debug: línea amarilla de dirección y círculo verde en el mapa 2D. No usado en el render 3D. |
| `mouse_control()` | Gira la cámara con el ratón: si está en los bordes (100px de cada lado), recentra a `(HALF_WIDTH, HALF_HEIGHT)`. `rel = get_rel()[0]` (solo horizontal), limita a ±40 px, y gira `angle += rel * SENSITIVITY * delta_time`. |
| `update()` | Orquestador por frame: `movement()` → `mouse_control()` → `recover_health()`. |
| `pos` / `map_pos` (properties) | Devuelven `(x,y)` flotante y `(int(x),int(y))` la celda actual en el mapa. |

**Notas:**
- La velocidad de giro por teclado (`<- ->`) está comentada (líneas 92–95).
- La regeneración es +1 cada 700ms ≈ +143 HP/min. Compensa el daño gradual.

---

## 5. `raycasting.py` — Raycasting (el corazón del 3D)

> Convierte un mundo 2D de celdas en una vista 3D columna a columna. Es el algoritmo de Wolfenstein3D: por cada rayo (960 en total) se intersecta con la rejilla horizontal y vertical (DDA).

### `class RayCasting` (líneas 6–105)

| Miembro | Para qué sirve |
|---|---|
| `__init__(game)` | Guarda `ray_casting_result=[]` (depth, proj_height, texture, offset por rayo), `objects_to_render=[]` (lista de objetos ya recortados para dibujar), `textures = wall_textures` (referencia). |
| `get_objects_to_render()` | Convierte cada rayo ya calculado en una **columna de textura** lista para `blit`. Si `proj_height < HEIGHT`, recorta un fragmento vertical de la textura (`subsurface`) y lo escala a ese alto. Si es más alta que la pantalla, recorta solo la parte visible (centrada). Guarda `(depth, wall_column, wall_pos)` en `objects_to_render`. |
| `ray_cast()` | El cálculo pesado. Para cada rayo i de 0..959: empieza en el ángulo del jugador − HALF_FOV + 0.0001, y avanza `DELTA_ANGLE` por rayo. |
| `ray_cast()` — Horizontales | Calcula la primera intersección con una línea de rejilla horizontal (`y_hor = y_map+1, dy=1` si mira abajo, o `y_map-1e-6, dy=-1` si mira arriba), luego avanza de celda en celda (hasta `MAX_DEPTH`) hasta encontrar una pared. Guarda `depth_hor, texture_hor`. |
| `ray_cast()` — Verticales | Lo mismo pero con líneas verticales (`x_vert`). Guarda `depth_vert, texture_vert`. |
| `ray_cast()` — Comparación | Se queda con la **menor** profundidad (la pared más cercana). El `offset` es la posición dentro de la textura (para recortar la columna correcta): `y_vert % 1` (o `1-y_vert` según dirección) para verticales, `x_hor % 1` para horizontales. Eso evita que la textura se estire/aplan. |
| `ray_cast()` — Corrección fisheye | `depth *= cos(player.angle - ray_angle)`. Sin esto, las paredes laterales se verían curvadas (efecto "ojo de pez"). |
| `ray_cast()` — Proyección | `proj_height = SCREEN_DIST / (depth + 0.0001)`. Más cerca → más alto en pantalla. Guarda `(depth, proj_height, texture, offset)` en `ray_casting_result`. |
| `update()` | `ray_cast()` + `get_objects_to_render()`. Se llama una vez por frame antes de dibujar. |

> **Por qué funciona:** cada rayoproduce una franja vertical de 2px. Al unir las 960 franjas se ve la pared con perspectiva. Los sprites (NPCs, pickups) usan el mismo `depth` para saber qué se dibuja delante.

---

## 6. `sprite_object.py` — Proyección de sprites

### `class SpriteObject` (líneas 7–53)

| Miembro | Función |
|---|---|
| `__init__(game, path, pos, scale, shift)` | Guarda la posición en el mundo `(x,y)`, carga la imagen (`pygame.image.load().convert_alpha()`), precalcula `IMAGE_WIDTH`, `IMAGE_HALF_WIDTH`, `IMAGE_RATIO = w/h`, y estado de proyección (`dx, dy, theta, screen_x, dist, norm_dist`), `SPRITE_SCALE` (tamaño), `SPRITE_HEIGHT_SHIFT` (qué tan alto/enraizado se pega al suelo). |
| `get_sprite_projection()` | Convierte la distancia normalizada en tamaño en pantalla: `proj = SCREEN_DIST / norm_dist * SPRITE_SCALE`, `proj_w = proj * RATIO`. Escala la imagen (`pg.transform.scale`), calcula `sprite_half_width`, calcula `pos = (screen_x - half_width, HALF_HEIGHT - proj_h/2 + height_shift)` y agrega `(norm_dist, image, pos)` a `raycasting.objects_to_render`. Así el sprite se infiltra en la misma cola de dibujo que las paredes y se ordena por profundidad. |
| `get_sprite()` | Calcula todo sobre el sprite: `dx, dy` jugador→sprite, `theta = atan2(dy,dx)`, `delta = theta - player.angle` (con corrección de wrap `+tau` en casos borde), `delta_rays = delta / DELTA_ANGLE`, `screen_x = (HALF_NUM_RAYS + delta_rays) * SCALE`. `dist = hypot(dx,dy)`, `norm_dist = dist * cos(delta)` (distancia perpendicular, elimina distorsión). Solo proyecta si está dentro de la pantalla (`-IMAGE_HALF_WIDTH < screen_x < WIDTH+IMAGE_HALF_WIDTH`) y `norm_dist > 0.5` (evita sprites dentro de ti). |
| `update()` | `get_sprite()`. Por defecto, cada frame se re-proyecta. |

### `class AnimatedSprite(SpriteObject)` (líneas 56–89)

| Miembro | Función |
|---|---|
| `__init__(..., animation_time=120)` | `path` se recorta a la carpeta (`rsplit`), carga `images = get_images(path)` (todas las PNGs de esa carpeta en un `deque`), `animation_trigger=False`, `animation_time_prev=ticks`. |
| `update()` | `super().update()` (proyección) + `check_animation_time()` + `animate(images)`. |
| `animate(images)` | Si `animation_trigger` es `True`, rota el deque (`rotate(-1)`) y pone `image = images[0]` (frame actual). |
| `check_animation_time()` | Si pasó `animation_time` ms desde el último frame, pone `animation_trigger=True` y actualiza el tiempo. |
| `get_images(path)` | Itera `os.listdir(path)` y carga cada archivo como imagen. **Ojo:** sin `sorted()`, el orden depende del filesystem. En la práctica funciona porque los archivos se llaman `0.png, 1.png…`, pero es frágil. |

**Importancia:** Todo lo visible excepto paredes son sprites: antorchas (`AnimatedSprite`), pickups (`WeaponPickup` tiene un `SpriteObject` dentro), NPCs (heredan `AnimatedSprite`), y el rival remoto en PvP (`RemotePlayer`).

---

## 7. `npc.py` — Enemigos (IA)

### `class NPC(AnimatedSprite)` (líneas 5–185)

| Atributo / método | Para qué sirve |
|---|---|
| `__init__` | Posición por defecto `(10.5, 5.5)`, `scale=0.6, shift=0.38`, `animation_time=180`. Carga 5 conjuntos de frames: `attack, death, idle, pain, walk`. `attack_dist = randint(3,6)` (a qué distancia empieza a atacar), `speed=0.03`, `size=20` (para colisión), `health=100`, `attack_damage=10`, `accuracy=0.15` (15% de acierto), `alive=True`, `pain=False`, `ray_cast_value=False`, `frame_counter=0`, `player_search_trigger=False` (memoria: una vez que te ve, no te olvida). |
| `update()` | `check_animation_time()` → `get_sprite()` (proyección) → `run_logic()`. |
| `check_wall / check_wall_collision` | Igual que el jugador, pero con `size=20` para la colisión por ejes separados. |
| `movement()` | Pide a `pathfinding.get_path(npc.map_pos, player.map_pos)` el **siguiente paso** hacia el jugador (BFS). Si ese paso no está ocupado por otro NPC (`npc_positions`), calcula el ángulo hacia el centro de la celda destino (`atan2`) y mueve `dx=cos*speed, dy=sin*speed` con colisión. |
| `attack()` | Si `animation_trigger` (es el frame de disparo) → suena `npc_shot`, y con prob. `accuracy` hace `player.get_damage(attack_damage)`. |
| `animate_death()` | Si murió, avanza los frames de muerte cuando `game.global_trigger` (cada 40ms, ver `main.py`) y hasta el último frame. |
| `animate_pain()` | Anima frames de dolor y apaga `pain` en el trigger. |
| `check_hit_in_npc()` | **Colisión de disparo:** si el raycast de este NPC lo ve (`ray_cast_value`) y el jugador disparó (`player.shot`) y la proyección del NPC está en el centro de la pantalla (`HALF_WIDTH ± sprite_half_width`), entonces: suena `npc_pain`, apaga `shot` (el disparo se consume), pone `pain=True`, resta `weapon.damage` de la vida, llama `check_health()` y `object_handler.on_npc_hit(self)`. |
| `check_health()` | Si vida < 1 → `alive=False`, suena `npc_death`. El cuerpo se queda como sprite animado de muerte; no se elimina inmediatamente (ver `object_handler.update`: `npc_list[:] = [npc for npc in npc_list if npc.alive or not npc.alive]` — filtro que no filtra nada, conserva siempre, bug menor). |
| `run_logic()` | Máquina de estados por frame (ver diagrama abajo). |
| `ray_cast_player_npc()` | **Línea de visión:** lanza un rayo desde el jugador hacia el NPC (horizontal y vertical, DDA como en `raycasting.py`) y compara `player_dist` vs `wall_dist`. Si el NPC está antes que cualquier pared, retorna `True` (lo puede ver y atacar), `False` si una pared lo tapa. Si están en la misma celda, retorna `True` automáticamente. |
| `draw_ray_cast()` | Debug: círculo rojo y línea naranja si ve al jugador. No usado en el juego normal. |

### Máquina de estados (`run_logic`)

```
if alive:
    ray_cast_value = ray_cast_player_npc()
    check_hit_in_npc()           # ¿me dispararon?
    if pain: animate_pain()
    elif ray_cast_value:         # te ve
        player_search_trigger = True
        if dist < attack_dist: animate(attack); attack()   # dispara
        else: animate(walk); movement()                    # te persigue
    elif player_search_trigger:  # ya te vio antes, aunque ahora no te vea
        animate(walk); movement()                          # sigue buscándote
    else: animate(idle)          # no sabe dónde estás, idle
else:
    animate_death()              # animación de muerte
```

### Subclases (líneas 188–212)

| Clase | Sprite | `scale / shift` | `attack_dist` | `health` | `damage` | `speed` | `accuracy` | `animation_time` |
|---|---|---|---|---|---|---|---|---|
| `SoldierNPC` | `soldier/0.png` | 0.6 / 0.38 | 3–6 (del padre) | 100 | 10 | 0.03 | 0.15 | 180 |
| `CacoDemonNPC` | `caco_demon/0.png` | 0.7 / 0.27 | **1.0** (melee) | **150** | **25** | **0.05** | **0.35** | 250 |
| `CyberDemonNPC` | `cyber_demon/0.png` | 1.0 / 0.04 | **6** | **350** | 15 | **0.055** | 0.25 | 210 |

**Dificultad práctica:** `CacoDemon` pega fuerte y cerca; `CyberDemon` tiene mucha vida (350) y es grande/lento de animar; `Soldier` es el estándar.

---

## 8. `object_handler.py` — Spawns y pickups

### `class WeaponPickup` (líneas 8–29)

| Miembro | Función |
|---|---|
| `__init__(game, weapon_id, pos)` | Busca la config en `WEAPON_TYPES`, crea un `SpriteObject` decorativo (`candlebra.png`, `scale=0.35, shift=0.0` — a ras del suelo), guarda `life=ticks`, `collected=False`. |
| `update()` | Actualiza su sprite y expira tras `WEAPON_PICKUP_LIFETIME` (60s): marca `collected=True` y llama `on_pickup_expired()`. |
| `check_pickup()` | Si el jugador está a menos de **0.7** en X e Y, llama `on_pickup_collected()`. |

### `class ObjectHandler` (líneas 32–218)

| Miembro | Función |
|---|---|
| `__init__` | Listas: `sprite_list` (antorchas), `npc_list` (enemigos), `pickups` (armas), `npc_positions` (set de celdas ocupadas por NPCs vivos, usado por pathfinding para no pisarse), rutas de sprites. `npc_types=[Soldier, Caco, Cyber]`, `restricted_area={(i,j) for i,j in 10x10}` (área prohibida para spawns en la esquina noroeste, zona del jugador). `pending_weapons` = todas las armas excepto la inicial, barajadas. `_populate_statics()` crea las antorchas/luces animadas en posiciones fijas. |
| `_populate_statics()` | Crea ~23 `AnimatedSprite`s (luz verde/roja y antorchas) en coordenadas fijas del mapa. |
| `_free_cell(min_dist=5)` | Busca una celda aleatoria libre y alejada: intenta 200 veces `randrange(cols), randrange(rows)` y verifica que no sea pared, no esté en `restricted_area`, no esté ocupada por NPC, y que la distancia Manhattan al jugador ≥ `min_dist`. Retorna el centro `(x+0.5, y+0.5)` o `None`. |
| `spawn_npc()` | Respeta `max_enemies` del nivel → `_free_cell()` → elige tipo por `weights` (`random.choices`) → crea el NPC → aplica multiplicadores del nivel: `speed *= speed_mult`, `attack_damage = int(damage * damage_mult)`, `accuracy = min(0.6, accuracy + (speed_mult-1)*0.1)`. → `add_npc()`. |
| `_active_weapon_ids()` | Set de armas que están actualmente como pickup activo. |
| `_create_pickup(weapon_id)` | `_free_cell(min_dist=3)` → crea `WeaponPickup`, agrega a `pickups` y a `spawned_weapon_ids`. Retorna `True/False`. |
| `_update_weapon_spawns(now)` | 1) Mientras haya armas pendientes y el tiempo transcurrido ≥ el siguiente `WEAPON_SPAWN_TIMES[len(spawned)]`, crea un pickup. 2) Revisa `respawn_queue`: si venció, recrea el pickup en posición nueva (si no fue ya recogida). |
| `spawn_pickup()` | Compatibilidad: crea el siguiente arma pendiente sin importar el tiempo. |
| `on_pickup_collected(pickup)` | Agrega la arma al inventario del jugador si no la tenía, la equipa (`weapon.equip`), marca `collected_weapon_ids`, marca el pickup como recogido y suena la escopeta. |
| `on_pickup_expired(pickup)` | Si no fue recogida, encola `(weapon_id, ahora+5000)` en `respawn_queue` para reaparecer en 5s. |
| `on_npc_hit(npc)` | `pass` — hook vacío. **Este es el punto natural para agregar puntajes en el futuro**, porque se llama cada vez que un disparo impacta (no solo al matar). |
| `reset()` | Limpia listas y re-puebla los estáticos. No se usa actualmente en el flujo normal (el cambio de nivel crea un `ObjectHandler` nuevo). |
| `check_win()` | `pass` — hook vacío. |
| `update()` | **Orquestador por frame.** |
| `update()` — PvP | Si `pvp` → vacía `npc_list` y `pickups` (para que la simulación sea idéntica en ambos peers), solo actualiza sprites estáticos, y retorna. |
| `update()` — Solo | 1) Reconstruye `npc_positions` con los vivos. 2) Si pasó `_next_spawn_delay` desde `spawn_timer` → spawnea `burst` NPCs con nuevo delay aleatorio. 3) `_update_weapon_spawns(now)`. 4) Actualiza sprites. 5) Mantiene la lista de NPCs (sin filtrar, deja muertos). 6) Actualiza cada NPC. 7) Actualiza y chequea pickups. 8) Filtra pickups recogidos. |
| `add_npc / add_sprite` | Agregan a las listas. |
| `_next_spawn_delay` (property) | Delay hasta el próximo spawn de NPC, con setter. Se inicializa la primera vez con `randint(*spawn_interval)`. |

---

## 9. `object_renderer.py` — Dibujo en pantalla

### `class ObjectRenderer` (líneas 5–84)

| Miembro | Función |
|---|---|
| `__init__` | Carga `wall_textures = load_wall_textures()`, `sky_image` a `(WIDTH, HALF_HEIGHT)`, `blood_screen`, dígits `0.png`–`10.png` (0–10, donde `10` es el corazón) escalados a 90×90, `game_over_image`, `win_image`. `sky_offset = 0`. |
| `draw()` | Secuencia: `draw_background()` → `render_game_objects()` → `draw_player_health()` → `draw_hud()`. |
| `win()` / `game_over()` | Dibujan la imagen a pantalla completa. `win()` se llama al terminar los 3 niveles; `game_over()` al morir. |
| `draw_player_health()` | Convierte la vida a texto (`str(health)`) y pega cada dígito como imagen en la esquina superior izquierda. Al final pega `digits['10']` (corazón). Ej.: salud 100 → `1`, `0`, `0`, corazón. |
| `draw_hud()` | Arriba a la derecha: `Nivel X/3 M:SS | ArmaActual`. Calcula `time_left()` de `Game`, arma `minutes:secs`, y renderiza con fuente Arial 28 bold blanca en `topright`. Envuelve en try/except. |
| `player_damage()` | Pega la pantalla de sangre a pantalla completa. Se llama una vez por frame en que recibes daño o la velocidad de búffer hace que sea un flash de 1 frame. |
| `draw_background()` | `sky_offset = (sky_offset + 4.5 * player.rel) % WIDTH`. Dibuja `sky_image` dos veces (marco en `-sky_offset` y `-sky_offset+WIDTH`) para crear parallax infinito. Rellena la mitad inferior con `FLOOR_COLOR`. |
| `render_game_objects()` | Ordena `objects_to_render` por profundidad (**mayor primero**) y hace `blit` de cada uno. El orden inverso es el painter's algorithm: lo más lejos se dibuja primero y lo más cercano queda encima. |
| `get_texture(path, res)` | `@staticmethod`: carga, `convert_alpha()`, `scale` a `res`. |
| `load_wall_textures()` | Dict `{1: textura1, …, 5: textura5}` a 256×256. Los números `1–5` coinciden con los valores del mapa en `world_map`. |

---

## 10. `weapon.py` — Arma en primera persona

### Helpers (líneas 6–18)

| Función | Función |
|---|---|
| `_get_weapon_config(weapon_id)` | Busca en `WEAPON_TYPES` por `id`; si no encuentra, retorna la segunda (`escopeta`) por defecto. |
| `_tint_image(img, tint)` | Si `tint is None` retorna la imagen. Si no, `copy() + fill(tint, BLEND_RGB_ADD)` para teñir la verificación `Pistola=azul, Ametralladora=naranja, Rocket=rojo`. |

### `class Weapon(AnimatedSprite)` (líneas 21–76)

| Miembro | Función |
|---|---|
| `__init__` | Por defecto escopeta en `resources/sprites/weapon/shotgun/0.png`, `scale=0.4`, `animation_time=90`. Guarda `base_images` (frames sin escalar ni teñir), `weapon_pos` (abajo-centro), `current_weapon` (config), `reloading=False`, `frame_counter=0`, `damage`, `cooldown`, `last_shot_time=0`, y `_rebuild(current_weapon)`. |
| `_rebuild(cfg)` | Reconstruye `images`: cada frame base se copia, se tiñe y se `smoothscale` a `img_w * scale × img_h * scale`. Guarda `image=images[0]`, `num_images`, `animation_time`, `damage`, `cooldown`, recalcula `weapon_pos` centrado abajo. |
| `equip(weapon_id)` | Cambia `current_weapon`, `_rebuild()`, `reloading=False`, `frame_counter=0`. |
| `can_shoot()` | `False` si está en `reloading` o si no pasó el `cooldown` desde `last_shot_time`. |
| `animate_shot()` | Si `reloading` → `player.shot=False` (consume), y cuando `animation_trigger` → avanza frame (`rotate(-1)`, `image=images[0]`, `frame_counter+=1`). Cuando llega al último frame (`frame_counter >= num_images`) → `reloading=False, frame_counter=0`. Es la animación de "bajar y subir el arma" tras disparar. |
| `draw()` | `blit(images[0], weapon_pos)`. Dibuja el primer frame (el arma quieta) abajo-centro. |
| `update()` | `check_animation_time()` → `animate_shot()`. No proyecta en el mundo (no llama `get_sprite`), porque el arma es HUD. |

> **Flujo de disparo:** click → `player.single_fire_event` pone `shot=True, reloading=True` → `weapon.update` anima de vuelta → `player.shot` se pone en `False` → `npc.check_hit_in_npc` ve `player.shot` y aplica daño al NPC (si está bajo la mira). La **verificación de mira** ocurre en el NPC, no en el arma.

---

## 11. `sound.py`

```python
class Sound:
    def __init__(self, game):
        pg.mixer.init()
        shotgun      = Sound('resources/sound/shotgun.wav')
        npc_pain     = Sound('npc_pain.wav')
        npc_death    = Sound('npc_death.wav')
        npc_shot     = Sound('npc_attack.wav')  # volumen 0.2
        player_pain  = Sound('player_pain.wav')
        theme        = music.load('theme.mp3') # volumen 0.3
```

- Instancia única creada en `_setup_level()`.
- El tema se reproduce en loop (`music.play(-1)`) solo si no suena ya (`if not get_busy()`).
- Se usa en: disparo del jugador (`shotgun.play()`), disparo del NPC (`npc_shot`), dolor del NPC (`npc_pain`), muerte del NPC (`npc_death`), dolor del jugador (`player_pain`).

---

## 12. `pathfinding.py` — BFS para los NPCs

### `class PathFinding` (líneas 5–47)

| Miembro | Función |
|---|---|
| `__init__` | `map = mini_map`, `ways = 8 vecinos (4 ortogonales + 4 diagonales)`, `graph={}`, `get_graph()`. |
| `get_graph()` | Para cada celda vacía (`if not col`), guarda su lista de vecinos libres: `graph[(x,y)] = [(x+dx, y+dy) … si no es pared]`. |
| `get_next_nodes(x,y)` | Filtra los 8 vecinos que no sean pared (`not in world_map`). |
| `bfs(start, goal, graph)` | BFS clásico con `deque`. `visited={start:None}`. Mientras haya cola → `popleft`, si es el goal rompe, y por cada vecino no visitado **y no ocupado por otro NPC** (`not in npc_positions`) lo encola y marca `visited[next]=cur`. |
| `get_path(start, goal)` | `@lru_cache` (memoiza). Llama a `bfs`, reconstruye el camino desde `goal` hacia `start` siguiendo `visited`, y **retorna solo el primer paso** (`path[-1]` = el vecino más cercano a `start`). Así el NPC lo llama cada frame y sigue avanzando paso a paso. |

> **Por qué BFS y no A*/Dijkstra:** BFS es suficiente para un mapa sin pesos (todas las celdas cuestan 1). El cache evita recalcular el mismo path cada frame.

---

## 13. `net.py` — Red P2P para PvP

### Constantes (líneas 6–11)

| Constante | Valor | Para qué |
|---|---|---|
| `PUERTO = 5555` | Puerto TCP del duelo | Debe estar abierto en el firewall. Conecta cliente↔host. |
| `POS_HOST = (1.5, 6.5)` | Spawn del host | Esquina oeste del nivel 1, en el pasillo de la fila 6. |
| `POS_CLIENTE = (13.5, 6.5)` | Spawn del cliente | Esquina este, en el mismo pasillo (frente a frente al aparecer). |
| `ANGLE_HOST = 0.0` | Mirando este (+X) | Host mira hacia el cliente. |
| `ANGLE_CLIENTE = 3.14159 (~π)` | Mirando oeste (−X) | Cliente mira hacia el host. Pasillo despejado, duelo inmediato. |
| `TIMEOUT_RIVAL = 5.0` segundos | Tolerancia de red | Si no recibes nada del rival en 5s, se considera desconectado. |

### `obtener_ip_local()` (líneas 18–26)
Abre un UDP dummy hacia 8.8.8.8:80 para descubrir la IP LAN que el sistema usaría para salir a internet, sin enviar nada real. Retorna la IP o `127.0.0.1`.

### `class Net` (líneas 29–116)

| Miembro | Función |
|---|---|
| `__init__(canal, rol)` | Guarda el socket `canal`, `rol='1'/'2'`, `lock=Threading.Lock()`, `mi_posicion={x,y,angle,health}`, `posicion_enemigo=None`, `handshake=None`, `activo=True`, `ultimo_rx=monotonic()`. Envía "hola" y arranca dos hilos daemon: `_recv` y `_send`. |
| `_enviar_hola()` | Envía `{"type":"hola","rol":rol}\n` (JSON por línea). Si falla, `activo=False`. |
| `_recv()` (hilo) | Loop: `recv(4096)`, acumula en `buffer`, parte por `b'\n'`, `json.loads` cada línea, y con `lock` actualiza `ultimo_rx` y (`handshake` si `type=="hola"` o `posicion_enemigo` si no). Si el socket se cierra → `activo=False`. |
| `_send()` (hilo) | Loop cada **0.033s (~30 Hz)**: copia `mi_posicion` bajo lock y lo envía como JSON + `\n`. |
| `enviar(x,y,angle,weapon_name,disparo,shot_id,dmg,health)` | Actualiza `mi_posicion` (sin enviar directamente, el hilo lo hace). Es la API que usa `Game.update_pvp()`. |
| `obtener_rival()` | Retorna `posicion_enemigo` (el último JSON recibido) bajo lock. |
| `rival_conectado()` | `True` si `posicion_enemigo is not None` y `monotonic()-ultimo_rx < 5.0`. |
| `cerrar()` | `activo=False`, `shutdown(SHUT_RDWR)` y `close()`. |

**Protocolos:** TCP, JSON por línea, 30 Hz de envío, handshake inicial, heartbeats por cada paquete. No hay servidor central: host y cliente hablan directo.

---

## 14. `main.py` — Game (orquestador general)

### Imports (líneas 1–19)
- `math, os, socket, sys, time`
- `os.chdir(os.path.dirname(os.path.abspath(__file__)))` → fuerza que las rutas relativas (`resources/…`) funcionen aunque se ejecute desde otra carpeta.
- `import pygame as pg` y `from * import *` de todos los módulos propios.
- `from net import Net, PUERTO, POS_HOST, POS_CLIENTE, ANGLE_HOST, ANGLE_CLIENTE, obtener_ip_local`

### `MENU_COLORS` (líneas 21–25)
Paleta del menú: fondo oscuro azulado, texto casi blanco, botón azul-gris, hover cian, input oscuro, acento cian claro.

### `class RemotePlayer(SpriteObject)` (líneas 27–47)
Representación del **rival humano** en tu pantalla (PvP).

| Miembro | Función |
|---|---|
| `__init__` | Crea un sprite soldado en `POS_CLIENTE`, `scale=0.6, shift=0.38`, `health=PLAYER_MAX_HEALTH`, `visible=False`. |
| `update(rival)` | Si `rival is None` → invisible. Si no, extrae `x, y, health` del dict de red, `visible=True`. Si tiene vida > 0 → `get_sprite()` (proyecta como un NPC para que puedas dispararle). Si murió, no se proyecta (desaparece). |

### Helpers globales (líneas 49–63)

| Función | Qué hace |
|---|---|
| `_los(game, x1,y1,x2,y2)` | **Línea de visión:** divide el segmento en pasos de 0.1 y verifica que ninguna celda intermedia sea pared. Retorna `True` si hay línea recta libre. Usada en PvP para validar disparos y en `update_pvp` para no recibir daño a través de paredes. |
| `_angulo_hacia(x1,y1,x2,y2)` | `atan2(y2-y1, x2-x1)` → ángulo hacia el destino. |
| `_diff_angulo(a,b)` | Diferencia angular normalizada a `[-π, π]` usando `% tau`. Indica cuánto se desvía la mira del rival del ángulo real hacia ti. |

### `class Game` (líneas 65–537)

| Miembro | Función |
|---|---|
| `__init__(net, player_pos, mode, rol)` | `pg.init()`, crea ventana `RES`, caption "Echoes of Nexus", `clock`, `delta_time=1`, `global_trigger=False`, `global_event = USEREVENT+0` con timer de 40ms (para animaciones de muerte), `level=1`, fuentes (`titulo 50 bold, sub 22, boton 26 bold, hud 26 bold`), `ip_local`, estado `state='menu', menu_estado='MENU'`, variables de red (`server_sock, client_sock, connect_inicio`), modo (`mode='pvp' if net else 'solo', pvp, rol`), `remote=None`, `shot_id=0`, `_disparo_prev=False`, `_ultimo_shot_rival=-1`, `_pvp_inicio`, `_resultado=''`. Si `net is not None` → `_setup_level(1, player_pos, angle)` + `_entrar_juego()` (salta el menú, directo a PvP). Si no → muestra ratón y no captura. |
| `new_game()` | `level=1`, `_setup_level(1)`. |
| `_setup_level(level, player_pos, angle)` | **Crea/recrea todo por nivel:** `Map`, `Player`, `ObjectRenderer`, `RayCasting`, `ObjectHandler`, `Weapon`, `Sound`, `PathFinding`, `level_start_time=ticks`, reproduce música en loop, si PvP crea `RemotePlayer`, resetea `shot_id, _disparo_prev, _ultimo_shot_rival, _pvp_inicio`. |
| `next_level()` | Si PvP → retorna (no hay niveles en duelo). Si era el último nivel → `object_renderer.win()`, `flip`, `delay(1500)`, `new_game()`. Si no → guarda vida actual, `_setup_level(level+1)`, restaura vida con `+50` (máx 100). |
| `time_left()` | `max(0, LEVEL_DURATION - (ticks - level_start_time))`. |
| `check_level_complete()` | Solo: si `time_left() <= 0` → `next_level()`. |
| `_entrar_juego()` | `state='playing'`, oculta ratón, captura el evento (grab). |
| `_entrar_menu()` | `state='menu', menu_estado='MENU'`, limpia error, `_cerrar_red()`, muestra ratón. |
| `_cerrar_red()` | Cierra `net` y sockets, `mode='solo', pvp=False, remote=None`. |
| `_iniciar_pvp(rol)` | `mode='pvp', pvp=True`, calcula pos/ángulo según rol, `_setup_level(1, pos, ang)`, `_entrar_juego()`. |
| `_host_escuchar()` | Crea socket TCP `SO_REUSEADDR`, `bind 0.0.0.0:5555`, `listen(1)`, `setblocking(False)`, `menu_estado='ESPERANDO'`. |
| `_host_poll()` | `select` no bloqueante → si hay conexión pendiente, `accept()`, cierra server, `setblocking(True)`, crea `Net(canal, rol='1')`, `_iniciar_pvp('1')`. |
| `_join_iniciar()` | Lee `ip_texto` (sin puerto), crea socket no bloqueante, `connect_ex((ip,5555))`, `menu_estado='CONECTANDO', connect_inicio=monotonic()`. |
| `_join_poll()` | `select` sobre escritura → si `SO_ERROR==0`, `setblocking(True)`, crea `Net(sock, rol='2')`, `_iniciar_pvp('2')`. Si pasan 10s → vuelve al menú con error. |
| `update_pvp()` | **Corazón PvP:** obtiene `rival = net.obtener_rival()`. Detecta flanco de subida de disparo (`disparo and not _disparo_prev`) → `shot_id+=1`. `net.enviar(x,y,angle,weapon,disparo,shot_id,dmg,health)`. Chequea desconexión (sin rival tras 10s de gracia, socket inactivo). Si hay rival y disparó con `shot_id` nuevo → valida que la mira esté hacia ti (`abs(delta) < tol` donde `tol = max(0.07, 0.4/max(dist,0.5))`) y que haya línea de visión (`_los`). Si pasa → `player.health -= dmg`, sangre, sonido. Si vida < 1 → `_resultado='DERROTA'`, `state='game_over'`. Si `rival.health < 1` → `VICTORIA`. |
| `draw_pvp_hud()` | Arriba a la derecha: `RIVAL HP X | Dist D` o `Buscando rival...`. |
| `update()` | Si `state != 'playing'` → solo `tick(60)` y retorna (el menú sí dibuja). Si `playing`: `player.update, raycasting.update, object_handler.update`, si PvP → `update_pvp + remote.update`, `weapon.update, check_level_complete`, `flip, tick(FPS)`, caption con FPS. |
| `draw()` | Si `menu` → `draw_menu() + flip`. Si `playing` → `object_renderer.draw + weapon.draw (+ draw_pvp_hud)`. Si `paused` → render + overlay PAUSA con botones REANUDAR/SALIR. Si `game_over` → overlay con `_resultado`. |
| `draw_texto(texto, fuente, color, x, y)` | Renderiza y blitea centrado, retorna el rect. |
| `boton(texto, x, y, w, h)` | Dibuja rectángulo de botón con hover (color), borde de acento, texto centrado. Retorna `Rect`. |
| `draw_overlay(titulo, botones)` | Crea superficie negra semi-transparente (0,0,0,160), título arriba, botones abajo, guarda `self.botones=[(rect, accion)…]`. |
| `draw_menu()` | El menú tiene 4 estados: `MENU` (título + JUGAR SOLO / CREAR / UNIRSE / SALIR), `INGRESAR_IP` (input rect + CONECTAR/VOLVER), `ESPERANDO` (tu IP + puerto + CANCELAR), `CONECTANDO` (IP destino + CANCELAR). En todos muestra controles abajo y `mensaje_error` en rojo. Si `ESPERANDO` → `_host_poll()`, si `CONECTANDO` → `_join_poll()`. |
| `_accion_menu(accion)` | `'solo'` → `new_game() + _entrar_juego()`. `'host'` → `_host_escuchar()`. `'join'` → `INGRESAR_IP`. `'conectar'` → `_join_iniciar()`. `'volver'/'cancelar'` → `_entrar_menu()`. `'salir'` → `pg.quit()+sys.exit()`. |
| `check_events()` | Loop de eventos Pygame. `QUIT` → cierra red + salida. En menú: `ESC` sale o vuelve, `ENTER` conecta, `BACKSPACE`/dígitos → `ip_texto`, click → `_accion_menu()`. En `playing/paused/game_over`: `ESC` pausa/reanuda/menu. En `paused/game_over`: click en overlay → resumir o menu. En juego: si `event.type == global_event` → `global_trigger=True` (para animación de muerte de NPC). Siempre: `player.single_fire_event(event)`. |
| `run()` | `while True: check_events(); update(); draw()`. |
| `if __name__ == '__main__'` | `Game().run()` |

---

## 15. `menu.py` (9 líneas)

```python
import subprocess, sys
from pathlib import Path
BASE_DIR = Path(__file__).resolve().parent
if __name__ == "__main__":
    subprocess.Popen([sys.executable, str(BASE_DIR/"main.py")], cwd=str(BASE_DIR))
```

**Para qué:** lanzar el juego en un proceso aparte (hereda la carpeta base como `cwd` para que `resources/` sea relativo). Si lo ejecutas, abre `main.py` y el proceso de `menu.py` muere.

---

## 16. `juego_red.py` (55 líneas)

Entrada **alternativa** para PvP desde consola (sin menú gráfico).

| Función | Para qué |
|---|---|
| `obtener_ip_local()` | Duplicada desde `net.py` (copia local para no importar `net` antes de saber el rol). |
| `conectar(rol, ip_dest)` | Si `rol=="1"`: `bind/listen` en 5555, `accept`, cierra servidor, retorna socket canal. Si `rol=="2"`: crea cliente, `connect((ip,5555))`, retorna socket. |
| `main()` | Lee `argv` o pide por `input` ("¿Qué eres? (1/2):", "IP del servidor:"). Llama `conectar`, crea `Net`, calcula la posición según rol, importa `Game` desde `main`, lo instancia con `net, player_pos, mode='pvp', rol`, y lo pone a correr. En `finally` cierra la red. |
| `if __name__ == '__main__': main()` | Punto de entrada. |

---

## 17. `requirements.txt`

```
pygame
```

Solo se depende de Pygame. Todo lo demás es stdlib (`math, os, socket, sys, time, json, threading, select, collections, random, subprocess, pathlib`).

---

## 18. Flujos completos (resumen para futuros cambios)

### 18.1 Inicio de partida Solo
`Game() → _setup_level(1) → new_game/menú JUGAR SOLO → _entrar_juego() → run loop → player mueve → raycasting → object_handler spawn NPC por tiempo → disparas → npc.check_hit_in_npc (daño) → check_health → muerte → si pasan 3 min → next_level → si matas a todos? → win solo al terminar el nivel 3.`

### 18.2 Disparo (siempre igual, solo o PvP)
`click → player.single_fire_event → weapon.can_shoot? → shot=True, reloading=True → (en el loop) npc.check_hit_in_npc si player.shot y estás bajo la mira → health -= weapon.damage → pain → si vida<1 → alive=False → npc_death.`

**Importante:** `player.shot` es un flag de **un frame**. El NPC que está bajo la mira lo consume (`player.shot=False`). Si no hay NPC bajo la mira, el disparo se pierde sin daño (pero igual anima el arma).

### 18.3 PvP
`Host: _host_escuchar → _host_poll → Net(rol=1) → _iniciar_pvp('1'). Cliente: _join_iniciar → _join_poll → Net(rol=2) → _iniciar_pvp('2'). Loop PvP: update_pvp envía estado @30Hz (hilo _send) y valida daño recibido con mira + LOS. RemotePlayer se proyecta como sprite disparable. HUD muestra vida/distancia del rival. En PvP no hay NPCs ni pickups (object_handler los vacía).`

---

## 19. Dónde tocar para el futuro sistema de puntajes (sin implementar aún)

> **No se modificó nada de la base.** Esta sección solo documenta los puntos de enganche naturales para cuando lo pidas, considerando que ya pediste que sean "solo y doble jugador".

| Lugar | Hook | Qué dato tienes ahí |
|---|---|---|
| `npc.py: NPC.check_health()` | Cuando `health < 1` | El NPC acaba de morir. Aquí sabrías `self.health` (daño recibido), `self.attack_damage`, `self.speed`, su clase (Soldier/Caco/Cyber). |
| `npc.py: check_hit_in_npc()` | Cada impacto | `weapon.damage` del arma usada. |
| `object_handler.py: on_npc_hit(self, npc)` | Hook vacío ya previsto | Se llama tras **cada** impacto. Ideal para puntaje por impacto si lo quieres. |
| `object_handler.py: cleanup de npc_list` | Muerte | El NPC muerto se conserva como sprite (no se borra inmediatamente). |
| `main.py: update_pvp()` | Victoria en PvP | Cuando `rival.health < 1` → `_resultado='VICTORIA'`. Ideal para puntaje final del duelo. |
| `main.py: check_level_complete / next_level` | Cambio de nivel | Para bonificar al pasar de nivel sin morir. |

> **Idea de puntaje futuro (sin implementar):** `points = basePorTipo + health * factor + damage * factor`. Ej.: Soldier 100, Caco 250 (150 HP × 25 dmg), Cyber 700 (350 HP × 15 dmg). En PvP: puntos por victoria según daño entregado (o simplemente victoria = N puntos).

---

## 20. Cosas peculiares / a tener en cuenta

1. **Sin filtro de NPCs muertos:** `object_handler.update: npc_list[:] = [npc for npc in npc_list if npc.alive or not npc.alive]` — conserva todos. Es un `pass` disfrazado. El NPC animado de muerte se queda hasta que cambias de nivel.
2. **Concurrencia en PvP:** `net.enviar` solo actualiza `mi_posicion`; el envío real lo hace el hilo `_send` cada 33ms. El receptor (`obtener_rival`) es thread-safe con lock.
3. **`accuracy` con multiplicador:** `min(0.6, …)` evita NPCs inmunes o 100% certeros.
4. **`spawn_npc` no se hace si no hay celda libre** (`_free_cell` retorna `None`).
5. **`player.shot` es compartido:** si hay dos NPCs bajo la mira, solo el primero procesado consume el disparo.
6. **Los pickups de armas usan el sprite de antorcha** (`candlebra.png`) como placeholder visual.
7. **`get_images` sin `sorted()`:** el orden de frames puede variar según el SO. Funciona si el filesystem los lista en orden.
8. **`FPS = 0`:** el juego es tan rápido como los FPS que te dé la máquina. Por eso todo usa `delta_time`.

---

## 21. Checklist rápido: ¿Quién hace qué?

| Necesito… | Archivo | Clase / Función |
|---|---|---|
| Cambiar resolución / velocidad / armas | `settings.py` | constantes |
| Cambiar un mapa | `map.py` | `mini_map`, `map_level_*` |
| Cambiar movimiento, vida, disparo | `player.py` | `movement, get_damage, single_fire_event` |
| Cambiar el 3D / perspectiva | `raycasting.py` | `ray_cast` |
| Cambiar un enemigo | `npc.py` | `class Soldier/Caco/CyberNPC` |
| Cambiar spawns / pickups | `object_handler.py` | `spawn_npc, _update_weapon_spawns` |
| Cambiar HUD / cielo / suelo | `object_renderer.py` | `draw_hud, draw_background, draw_player_health` |
| Cambiar arma en primera persona | `weapon.py` | `equip, _rebuild, can_shoot` |
| Cambiar sonidos | `sound.py` | `Sound` |
| Cambiar IA de rutas | `pathfinding.py` | `get_path, bfs` |
| Cambiar red PvP | `net.py` | `Net, PUERTO, POS_HOST/CLIENTE` |
| Cambiar menú / flujo PvP | `main.py` | `Game, draw_menu, update_pvp` |


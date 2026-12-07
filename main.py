import json
import math
import os
import random
from ursina import *
from direct.actor.Actor import Actor

app = Ursina(title="Middle-earth: Rise to War 3D", borderless=False)

with open("data.json", "r") as f:
    DB = json.load(f)

class GameState:
    def __init__(self):
        self.resources = {"grain": 3500, "stone": 3500, "wood": 3500, "ore": 3500}
        self.ring_level = 1
        self.ring_power = 0
        self.max_tiles = 8
        self.owned_coords = [(0, 0)]
        self.ai_coords = [(8, 8)]

        self.roster = {"Aragorn": DB["commanders"]["Aragorn"].copy()}
        self.active_cmd_name = "Aragorn"
        self.army = {"Guard_of_the_Tower": 500, "Swan_Knight": 250, "Ranger_of_Ithilien": 250}
        self.wounded = 0
        self.selected_tile = None
        self.ai_timer = 0
        self.is_marching = False
        self.captured_landmarks = []

    @property
    def cmd(self):
        return self.roster[self.active_cmd_name]

state = GameState()
tiles = {}
water_tiles = []
squad_entities = []

# --- ASSET HELPERS ---
def get_texture_if_uploaded(rel_path):
    if rel_path and os.path.exists(os.path.join("assets", rel_path)):
        return rel_path
    return None

def spawn_uploaded_or_fallback(parent, glb_rel_path, pos, scale, rot, fallback_fn):
    if glb_rel_path and os.path.exists(os.path.join("assets", glb_rel_path)):
        return Entity(parent=parent, model=glb_rel_path, position=pos, scale=scale, rotation=rot)
    return fallback_fn()

def play_sfx(rel_path):
    if os.path.exists(os.path.join("assets", rel_path)):
        Audio(rel_path, autoplay=True, volume=0.6)

# --- SKELETAL RIGGED UNIT (.glb ACTOR + FALLBACK) ---
class RiggedUnit(Entity):
    def __init__(self, parent, glb_rel_path, pos=(0, 0, 0), scale=0.16, rot=(0, 0, 0), fallback_fn=None):
        super().__init__(parent=parent, position=pos, rotation=rot)
        self.actor = None
        self.static_mesh = None
        self.current_anim = None
        self.anim_names = {}

        full_path = os.path.join("assets", glb_rel_path) if glb_rel_path else ""
        if glb_rel_path and os.path.exists(full_path):
            try:
                self.actor = Actor(full_path)
                self.actor.reparent_to(self)
                self.actor.set_scale(scale)
                self.actor.set_h(180)

                available_clips = self.actor.getAnimNames()
                for clip in available_clips:
                    low = clip.lower()
                    if "idle" in low or "stand" in low:
                        self.anim_names["idle"] = clip
                    elif "walk" in low or "run" in low or "march" in low:
                        self.anim_names["walk"] = clip
                    elif "attack" in low or "slash" in low or "hit" in low or "swing" in low:
                        self.anim_names["attack"] = clip

                if available_clips and "idle" not in self.anim_names:
                    self.anim_names["idle"] = available_clips[0]

                self.play_state("idle")
                return
            except Exception:
                self.actor = None

        if glb_rel_path and os.path.exists(full_path):
            self.static_mesh = Entity(parent=self, model=glb_rel_path, scale=scale)
        elif fallback_fn:
            self.static_mesh = fallback_fn(self)

    def play_state(self, state_key, loop=True):
        if not self.actor or state_key not in self.anim_names:
            return
        clip = self.anim_names[state_key]
        if self.current_anim == clip and loop:
            return
        self.current_anim = clip
        if loop:
            self.actor.loop(clip)
        else:
            self.actor.play(clip)

    def trigger_attack(self):
        if self.actor and "attack" in self.anim_names:
            self.play_state("attack", loop=False)
            invoke(lambda: self.play_state("idle", loop=True), delay=0.9)

    def update_motion(self, t, idx, is_marching):
        if self.actor:
            if self.current_anim != self.anim_names.get("attack"):
                self.play_state("walk" if is_marching else "idle", loop=True)
        elif self.static_mesh:
            self.static_mesh.y = abs(math.sin(t * 14 + idx)) * 0.045 if is_marching else 0
            self.static_mesh.rotation_z = math.sin(t * 14 + idx) * 4 if is_marching else 0

# --- REALISTIC LIGHTING & ATMOSPHERE ---
Sky(color=color.rgb(145, 175, 210))
scene.fog_color = color.rgb(175, 185, 198)
scene.fog_density = 0.022

sun = DirectionalLight(shadows=True)
sun.look_at(Vec3(1.4, -1.6, 1.0))
AmbientLight(color=color.rgba(145, 150, 165, 0.8))

BIOME_VISUALS = {
    "Gondor_Plains": {"tex": "textures/grass_albedo.png",  "tint": color.rgb(215, 225, 185)},
    "Mirkwood":      {"tex": "textures/forest_floor.png",  "tint": color.rgb(150, 175, 150)},
    "White_Mtns":    {"tex": "textures/rock_cliff.png",    "tint": color.rgb(215, 220, 225)},
    "Mordor_Ash":    {"tex": "textures/volcanic_ash.png",  "tint": color.rgb(180, 165, 165)},
    "Iron_Hills":    {"tex": "textures/rock_cliff.png",    "tint": color.rgb(165, 180, 195)},
    "River_Anduin":  {"tex": "textures/water_ripples.png", "tint": color.rgb(140, 195, 245)},
    "Landmark":      {"tex": "textures/stone_cobble.png",  "tint": color.rgb(230, 228, 220)}
}

LANDMARKS = {
    (0, 0): {"name": "Minas Tirith", "biome": "Landmark",   "owner": "Player",  "tier": 1, "bonus": "Capital",          "glb": "models/minas_tirith.glb"},
    (3, 3): {"name": "Osgiliath",    "biome": "Landmark",   "owner": "Neutral", "tier": 2, "bonus": "+20% Grain Yield", "glb": "models/fortress.glb"},
    (4, 4): {"name": "Dol Guldur",   "biome": "Landmark",   "owner": "Neutral", "tier": 3, "bonus": "+15% Army Attack", "glb": "models/fortress.glb"},
    (6, 7): {"name": "Mount Doom",   "biome": "Mordor_Ash", "owner": "Mordor",  "tier": 4, "bonus": "+100 Ring Power",  "glb": "models/mountain.glb"},
    (8, 8): {"name": "Barad-dur",    "biome": "Landmark",   "owner": "Mordor",  "tier": 4, "bonus": "Sauron's Citadel", "glb": "models/barad_dur.glb"}
}

COMMANDER_MODELS = {
    "Aragorn": "models/aragorn.glb",
    "Legolas": "models/legolas.glb",
    "Gimli":   "models/gimli.glb"
}

def hex_to_world(r, c):
    x = r * 1.05 + (0.525 if c % 2 == 1 else 0)
    z = c * 0.91
    return x, z

def get_region_biome(r, c, res_type):
    if (r, c) in LANDMARKS: return LANDMARKS[(r, c)]["biome"]
    if r + c >= 11: return "Mordor_Ash"
    if r <= 2 and c >= 4: return "White_Mtns"
    if r >= 4 and c <= 3: return "Mirkwood"
    if res_type == "Ore": return "Iron_Hills"
    return "Gondor_Plains"

class HexTile(Button):
    def __init__(self, r, c, res_type, tier, is_river=False):
        self.r = r
        self.c = c
        self.is_river = is_river
        self.res_type = "River" if is_river else res_type
        self.tier = tier
        self.has_fortress = False
        self.landmark_info = LANDMARKS.get((r, c))
        self.biome = "River_Anduin" if is_river else get_region_biome(r, c, res_type)
        self.garrison_entity = None

        if is_river:
            self.power, self.yield_amt, self.defenders, self.enemy_type = 0, 0, 0, "None"
            self.owner = "Neutral"
        elif self.landmark_info:
            info = DB["tile_tiers"][str(tier)]
            self.power = info["power"] * 2
            self.yield_amt = info["yield"] * 2
            self.defenders = int(info["defenders"] * 1.4)
            self.enemy_type = info["enemy_type"]
            self.owner = self.landmark_info["owner"]
        else:
            info = DB["tile_tiers"][str(tier)]
            self.power = info["power"]
            self.yield_amt = info["yield"]
            self.defenders = info["defenders"]
            self.enemy_type = info["enemy_type"]
            self.owner = "Neutral"

        height = 0.14 if is_river else (0.72 if self.landmark_info else (0.46 + tier * 0.1 if self.biome in ["White_Mtns", "Iron_Hills"] else 0.28 + tier * 0.06))
        wx, wz = hex_to_world(r, c)

        vis = BIOME_VISUALS[self.biome]
        tex = get_texture_if_uploaded(vis["tex"])

        super().__init__(
            parent=scene,
            model=Cylinder(6, start=-0.5, height=1),
            texture=tex,
            texture_scale=(2, 2),
            position=(wx, height / 2, wz),
            scale=(1.12, height, 1.12),
            rotation=(0, 30, 0),
            color=vis["tint"] if tex else color.rgb(int(vis["tint"].r * 180), int(vis["tint"].g * 180), int(vis["tint"].b * 180)),
            highlight_color=color.rgb(245, 210, 120)
        )

        if is_river:
            water_tiles.append(self)

        self.border = Entity(
            parent=self,
            model=Cylinder(6, start=0, height=0.05),
            position=(0, 0.505, 0),
            scale=(1.01, 1 / height, 1.01),
            color=self._get_border_color()
        )

        self._populate_3d_models(height)

    def _get_border_color(self):
        if self.owner == "Player": return color.rgba(55, 145, 255, 225)
        if self.owner == "Mordor": return color.rgba(215, 45, 45, 225)
        if self.landmark_info: return color.rgba(235, 185, 65, 200)
        return color.rgba(40, 40, 40, 65)

    def _populate_3d_models(self, h):
        inv_h = 1.0 / h

        if self.landmark_info:
            spawn_uploaded_or_fallback(
                parent=self,
                glb_rel_path=self.landmark_info.get("glb"),
                pos=(0, 0.5, 0),
                scale=(0.28, 0.28 * inv_h, 0.28),
                rot=(0, 0, 0),
                fallback_fn=lambda: Entity(
                    parent=self, model='cylinder', scale=(0.42, 0.65 * inv_h, 0.42),
                    position=(0, 0.75, 0),
                    color=color.rgb(225, 225, 232) if self.owner == "Player" else color.rgb(40, 35, 40)
                )
            )
            return

        if self.biome == "Mirkwood" or self.res_type == "Wood":
            for _ in range(4):
                ox, oz = random.uniform(-0.24, 0.24), random.uniform(-0.24, 0.24)
                spawn_uploaded_or_fallback(
                    parent=self,
                    glb_rel_path="models/pine_tree.glb",
                    pos=(ox, 0.5, oz),
                    scale=(0.18, 0.22 * inv_h, 0.18),
                    rot=(0, random.uniform(0, 360), 0),
                    fallback_fn=lambda: Entity(
                        parent=self, model='cone', scale=(0.2, 0.35 * inv_h, 0.2),
                        position=(ox, 0.5 + 0.17 * inv_h, oz), color=color.rgb(34, 68, 36)
                    )
                )

        elif self.biome == "White_Mtns" or self.res_type == "Stone":
            spawn_uploaded_or_fallback(
                parent=self,
                glb_rel_path="models/mountain.glb",
                pos=(0, 0.5, 0),
                scale=(0.35, 0.35 * inv_h, 0.35),
                rot=(0, random.uniform(0, 360), 0),
                fallback_fn=lambda: Entity(
                    parent=self, model='cone', scale=(0.5, 0.45 * inv_h, 0.5),
                    position=(0, 0.5 + 0.22 * inv_h, 0), color=color.rgb(125, 130, 138)
                )
            )

        elif self.res_type == "Grain":
            spawn_uploaded_or_fallback(
                parent=self,
                glb_rel_path="models/farmhouse.glb",
                pos=(-0.12, 0.5, 0.12),
                scale=(0.16, 0.16 * inv_h, 0.16),
                rot=(0, 45, 0),
                fallback_fn=lambda: Entity(
                    parent=self, model='cube', scale=(0.18, 0.14 * inv_h, 0.14),
                    position=(-0.12, 0.56, 0.12), color=color.rgb(175, 165, 145)
                )
            )

        if self.owner == "Mordor" or (self.owner == "Neutral" and self.tier >= 3 and not self.is_river):
            self._spawn_orc(inv_h)

    def _spawn_orc(self, inv_h):
        if not self.garrison_entity:
            self.garrison_entity = RiggedUnit(
                parent=self,
                glb_rel_path="models/orc.glb",
                pos=(0.16, 0.5, -0.14),
                scale=0.15,
                rot=(0, 180, 0),
                fallback_fn=lambda p: Entity(
                    parent=p, model='cube', scale=(0.1, 0.24 * inv_h, 0.1),
                    position=(0, 0.12 * inv_h, 0), color=color.rgb(75, 85, 60)
                )
            )

    def set_owner(self, new_owner):
        self.owner = new_owner
        self.border.color = self._get_border_color()
        if new_owner == "Player" and self.garrison_entity:
            if self.garrison_entity.actor:
                self.garrison_entity.actor.cleanup()
            destroy(self.garrison_entity)
            self.garrison_entity = None
        elif new_owner == "Mordor":
            self._spawn_orc(1.0 / self.scale_y)

    def build_fortress_mesh(self):
        self.has_fortress = True
        inv_h = 1.0 / self.scale_y
        spawn_uploaded_or_fallback(
            parent=self,
            glb_rel_path="models/fortress.glb",
            pos=(0, 0.5, 0),
            scale=(0.25, 0.25 * inv_h, 0.25),
            rot=(0, 0, 0),
            fallback_fn=lambda: Entity(
                parent=self, model='cube', scale=(0.38, 0.32 * inv_h, 0.38),
                position=(0, 0.65, 0), color=color.rgb(195, 195, 200)
            )
        )

    def on_click(self):
        if self.is_river:
            return update_ui("River Anduin: Deep waters block direct marching. Cross via Osgiliath (3,3).")
        state.selected_tile = self
        title = f"[{self.landmark_info['name']} - {self.landmark_info['bonus']}]" if self.landmark_info else f"{self.res_type} Lv.{self.tier}"
        fort_tag = " [FORTRESS]" if self.has_fortress else ""
        update_ui(f"Hex ({self.r},{self.c}) [{self.owner}]{fort_tag} | {title} | Garrison: {self.defenders} ({self.enemy_type})")

def build_world():
    ground_tex = get_texture_if_uploaded("textures/grass_albedo.png")
    Entity(model='plane', texture=ground_tex, texture_scale=(20, 20), scale=(40, 1, 40), position=(4.5, 0.02, 4.5), color=color.rgb(55, 75, 55))

    river_coords = {(2, 4), (3, 4), (4, 3), (5, 2), (5, 1), (3, 2), (2, 1)}
    res_types = ["Grain", "Stone", "Wood", "Ore"]

    for r in range(9):
        for c in range(9):
            is_river = (r, c) in river_coords
            tier = LANDMARKS[(r, c)]["tier"] if (r, c) in LANDMARKS else max(1, min(4, 5 - ((abs(r - 4) + abs(c - 4)) // 2)))
            tiles[(r, c)] = HexTile(r, c, random.choice(res_types), tier, is_river=is_river)

build_world()

# --- 3D PLAYER COMMANDER, MOUNTED CAVALRY & RANGER ESCORT ---
start_x, start_z = hex_to_world(0, 0)
army_group = Entity(position=(start_x, 0.72, start_z))

def rebuild_squad_models():
    for ent in squad_entities:
        if ent.actor:
            ent.actor.cleanup()
        destroy(ent)
    squad_entities.clear()

    cmd_glb = COMMANDER_MODELS.get(state.active_cmd_name, "models/aragorn.glb")
    hero = RiggedUnit(
        parent=army_group,
        glb_rel_path=cmd_glb,
        pos=(0, 0, 0.14),
        scale=0.18,
        fallback_fn=lambda p: Entity(parent=p, model='cone', scale=(0.18, 0.42, 0.18), position=(0, 0.21, 0), color=color.gold)
    )
    squad_entities.append(hero)

    for sx in [-0.22, 0.22]:
        knight = RiggedUnit(
            parent=army_group,
            glb_rel_path="models/swan_knight.glb",
            pos=(sx, 0, -0.06),
            scale=0.16,
            fallback_fn=lambda p: Entity(parent=p, model='cube', scale=(0.11, 0.28, 0.18), position=(0, 0.14, 0), color=color.rgb(210, 220, 235))
        )
        squad_entities.append(knight)

    ranger = RiggedUnit(
        parent=army_group,
        glb_rel_path="models/ranger.glb",
        pos=(0, 0, -0.24),
        scale=0.15,
        fallback_fn=lambda p: Entity(parent=p, model='cube', scale=(0.1, 0.24, 0.1), position=(0, 0.12, 0), color=color.rgb(55, 85, 55))
    )
    squad_entities.append(ranger)

rebuild_squad_models()

cam = EditorCamera(position=(4.5, 8.2, -4.2), rotation=(46, 0, 0))

# --- ANIMATION & AI LOOP ---
def update():
    t = time.time()
    for wt in water_tiles:
        if wt.texture:
            wt.texture_offset += Vec2(time.dt * 0.08, time.dt * 0.04)
        wt.y = 0.07 + math.sin(t * 2.5 + wt.r + wt.c) * 0.006

    for idx, unit in enumerate(squad_entities):
        unit.update_motion(t, idx, state.is_marching)

    state.ai_timer += time.dt
    if state.ai_timer >= 14.0:
        state.ai_timer = 0
        ai_expand()

def get_hex_neighbors(r, c):
    offsets = [(-1, 0), (1, 0), (-1, -1), (0, -1), (-1, 1), (0, 1)] if c % 2 == 0 else [(-1, 0), (1, 0), (0, -1), (1, -1), (0, 1), (1, 1)]
    return [(r + dr, c + dc) for dr, dc in offsets]

def ai_expand():
    candidates = [tiles[(nr, nc)] for (r, c) in state.ai_coords for nr, nc in get_hex_neighbors(r, c)
                  if (nr, nc) in tiles and tiles[(nr, nc)].owner == "Neutral" and not tiles[(nr, nc)].is_river]
    if candidates:
        target = random.choice(candidates)
        target.set_owner("Mordor")
        target.defenders = int(target.defenders * 1.2)
        state.ai_coords.append((target.r, target.c))
        name = target.landmark_info["name"] if target.landmark_info else f"({target.r},{target.c})"
        update_ui(f"MORDOR ADVANCE: Sauron's legions seized {name}!")

def is_adjacent(r, c):
    return any(n in state.owned_coords for n in get_hex_neighbors(r, c))

def finish_march():
    state.is_marching = False

def march_attack():
    t = state.selected_tile
    if not t or t.is_river: return update_ui("Select a valid land hex first.")
    if t.owner == "Player": return update_ui("You already control this territory.")
    if len(state.owned_coords) >= state.max_tiles: return update_ui("Territory cap reached! Build a Fortress or Upgrade the Ring.")
    if not is_adjacent(t.r, t.c): return update_ui("Target must border your blue territory!")
    if state.resources["grain"] < 100: return update_ui("Insufficient Grain (Need 100) to march.")

    state.resources["grain"] -= 100
    play_sfx("audio/march_horn.wav")

    tx, tz = hex_to_world(t.r, t.c)
    army_group.look_at(Vec3(tx, army_group.y, tz))
    state.is_marching = True
    army_group.animate_position((tx, t.scale_y, tz), duration=0.85, curve=curve.in_out_quad)
    invoke(finish_march, delay=0.85)
    invoke(lambda: [u.trigger_attack() for u in squad_entities], delay=0.75)
    invoke(lambda: play_sfx("audio/sword_clash.wav"), delay=0.75)

    enemy_hp = t.defenders * 12
    cmd = state.cmd
    atk_bonus = 1.15 if "Dol Guldur" in state.captured_landmarks else 1.0
    effective_atk = (cmd["attack"] + cmd["weapon_lv"] * 12) * atk_bonus
    effective_def = cmd["defense"] + (cmd["armor_lv"] * 10)

    for rnd in range(1, 11):
        if sum(state.army.values()) <= 0 or enemy_hp <= 0: break
        dmg = effective_atk * 4 * (cmd["skill_mult"] if rnd in [3, 6, 9] else 1.0)
        for u_name, count in state.army.items():
            u_data = DB["units"][u_name]
            dmg += count * u_data["dmg"] * (1.5 if u_data["counters"] == t.enemy_type else 1.0)
        enemy_hp -= dmg
        if enemy_hp > 0:
            mitigation = max(0.3, 1.0 - (effective_def / 400))
            losses = int((enemy_hp / 12) * 0.14 * mitigation)
            state.wounded += int(losses * 0.65)
            for u_name in state.army:
                state.army[u_name] = max(0, state.army[u_name] - (losses // 3))

    if enemy_hp <= 0:
        invoke(lambda: play_sfx("audio/victory_fanfare.wav"), delay=0.9)
        if t.owner == "Mordor" and (t.r, t.c) in state.ai_coords:
            state.ai_coords.remove((t.r, t.c))
        t.set_owner("Player")
        state.owned_coords.append((t.r, t.c))
        state.ring_power += t.power
        cmd["xp"] += 120 * t.tier
        if cmd["xp"] >= cmd["level"] * 200:
            cmd["level"] += 1
            cmd["attack"] += 8
            cmd["defense"] += 6
        if t.landmark_info:
            lm_name = t.landmark_info["name"]
            state.captured_landmarks.append(lm_name)
            if lm_name == "Mount Doom": state.ring_power += 100
            update_ui(f"LANDMARK CONQUERED: {lm_name} ({t.landmark_info['bonus']}) now belongs to Gondor!")
        else:
            update_ui(f"VICTORY! {state.active_cmd_name} used {cmd['skill_name']} & claimed ({t.r},{t.c})!")
    else:
        update_ui(f"DEFEAT! Enemy garrison had {int(enemy_hp)} HP left.")

def build_fortress():
    t = state.selected_tile
    if not t or t.owner != "Player" or (t.r, t.c) == (0, 0): return update_ui("Select an owned non-capital hex.")
    if t.has_fortress: return update_ui("Fortress already constructed here.")
    if state.resources["stone"] >= 600 and state.resources["wood"] >= 600:
        state.resources["stone"] -= 600
        state.resources["wood"] -= 600
        t.build_fortress_mesh()
        state.max_tiles += 2
        update_ui("Built 3D Fortress! Territory cap +2.")
    else:
        update_ui("Need 600 Stone & 600 Wood.")

def forge_gear():
    cmd = state.cmd
    cost = cmd["weapon_lv"] * 400
    if state.resources["ore"] >= cost and state.resources["stone"] >= cost:
        state.resources["ore"] -= cost
        state.resources["stone"] -= cost
        cmd["weapon_lv"] += 1
        cmd["armor_lv"] += 1
        update_ui(f"Forged Lv.{cmd['weapon_lv']} Gear for {state.active_cmd_name}!")
    else:
        update_ui(f"Need {cost} Ore & {cost} Stone.")

def open_mathom_chest():
    if state.resources["grain"] >= 500 and state.resources["ore"] >= 500:
        state.resources["grain"] -= 500
        state.resources["ore"] -= 500
        available = [c for c in DB["commanders"] if c not in state.roster]
        if available:
            new_c = random.choice(available)
            state.roster[new_c] = DB["commanders"][new_c].copy()
            state.active_cmd_name = new_c
            rebuild_squad_models()
            update_ui(f"TAVERN: {new_c} ({state.cmd['title']}) joined your army!")
        else:
            state.cmd["xp"] += 300
            update_ui("All commanders unlocked! Granted +300 XP.")
    else:
        update_ui("Need 500 Grain & 500 Ore.")

def switch_commander():
    names = list(state.roster.keys())
    state.active_cmd_name = names[(names.index(state.active_cmd_name) + 1) % len(names)]
    rebuild_squad_models()
    update_ui(f"Active Commander: {state.active_cmd_name} (Lv.{state.cmd['level']}).")

def conscript_troops():
    if all(state.resources[r] >= 150 for r in ["grain", "wood", "ore"]):
        for r in ["grain", "wood", "ore"]: state.resources[r] -= 150
        for u in state.army: state.army[u] += 75
        update_ui("Barracks trained +75 of each unit type!")
    else:
        update_ui("Need 150 Grain, Wood, and Ore.")

def heal_wounded():
    if state.wounded > 0 and state.resources["grain"] >= 75:
        state.resources["grain"] -= 75
        healed, state.wounded = state.wounded, 0
        state.army["Guard_of_the_Tower"] += healed
        update_ui(f"Apothecary healed {healed} wounded troops!")
    else:
        update_ui("No wounded troops or need 75 Grain.")

def upgrade_ring():
    req = state.ring_level * 120
    if state.ring_power >= req:
        state.ring_level += 1
        state.max_tiles += 3
        update_ui(f"One Ring upgraded to Lv.{state.ring_level}! Max Tiles: {state.max_tiles}")
    else:
        update_ui(f"Need {req} Ring Power (Current: {state.ring_power}).")

def collect_yield():
    grain_mult = 1.2 if "Osgiliath" in state.captured_landmarks else 1.0
    for (r, c) in state.owned_coords:
        if (r, c) == (0, 0): continue
        t = tiles[(r, c)]
        if t.is_river: continue
        res_key = "grain" if t.landmark_info else t.res_type.lower()
        state.resources[res_key] += int(t.yield_amt * (grain_mult if res_key == "grain" else 1.0))
    update_ui("Collected resource production across Middle-earth!")

# --- HUD WITH RESOURCE ICONS ---
hud_bg = Entity(parent=camera.ui, model='quad', scale=(1.8, 0.11), position=(0, 0.45), color=color.rgba(18, 22, 28, 215))

for idx, res_name in enumerate(["grain", "stone", "wood", "ore"]):
    icon_tex = get_texture_if_uploaded(f"icons/{res_name}.png")
    if icon_tex:
        Entity(parent=camera.ui, model='quad', texture=icon_tex, scale=0.025, position=(-0.87 + idx * 0.21, 0.472))

status_text = Text(text="", position=(-0.85, 0.48), scale=0.82, color=color.rgb(235, 220, 185))
action_log = Text(text="Click any hex to inspect. Right-click + drag to rotate camera.", position=(-0.86, -0.44), scale=0.8, color=color.rgb(245, 205, 95), background=True)

buttons = [
    ("1. March & Attack", color.rgb(145, 45, 45), march_attack),
    ("2. Collect Yields", color.rgb(45, 115, 65), collect_yield),
    ("3. Conscript Army", color.rgb(45, 95, 145), conscript_troops),
    ("4. Heal Wounded", color.rgb(165, 95, 35), heal_wounded),
    ("5. Upgrade Ring", color.rgb(105, 55, 145), upgrade_ring),
    ("6. Build Fortress", color.rgb(85, 90, 95), build_fortress),
    ("7. Forge Gear", color.rgb(115, 75, 45), forge_gear),
    ("8. Mathom Chest", color.rgb(165, 130, 40), open_mathom_chest),
    ("9. Switch General", color.rgb(45, 125, 135), switch_commander),
]

for i, (label, col, fn) in enumerate(buttons):
    b = Button(text=label, position=(-0.75, 0.33 - (i * 0.062)), scale=(0.22, 0.048), color=col, on_click=fn)
    b.text_entity.scale *= 0.85

def update_ui(msg=""):
    r = state.resources
    c = state.cmd
    status_text.text = (
        f"  GRAIN: {r['grain']}      |     STONE: {r['stone']}      |     WOOD: {r['wood']}      |     ORE: {r['ore']}\n"
        f"RING LV.{state.ring_level} (Power: {state.ring_power})   |   TERRITORY: {len(state.owned_coords)}/{state.max_tiles}   |   MORDOR: {len(state.ai_coords)} Hexes\n"
        f"COMMANDER: {state.active_cmd_name} Lv.{c['level']} (Gear +{c['weapon_lv']})   |   ARMY: {sum(state.army.values())} (Wounded: {state.wounded})"
    )
    if msg:
        action_log.text = msg

update_ui()
app.run()

import os
import wave
import struct
import math
import random
import numpy as np
from PIL import Image, ImageDraw

def ensure_dirs():
    for folder in ["assets/textures", "assets/icons", "assets/audio", "assets/models"]:
        os.makedirs(folder, exist_ok=True)

def generate_terrain_texture(filename, base_rgb, variation, veins=False, lava=False):
    size = 256
    arr = np.zeros((size, size, 3), dtype=np.uint8)
    for c in range(3):
        noise = np.random.randint(-variation, variation + 1, (size, size))
        channel = np.clip(base_rgb[c] + noise, 0, 255)
        arr[:, :, c] = channel

    img = Image.fromarray(arr, "RGB")
    draw = ImageDraw.Draw(img)

    if veins:
        for _ in range(45):
            x0, y0 = random.randint(0, size), random.randint(0, size)
            x1 = x0 + random.randint(-40, 40)
            y1 = y0 + random.randint(-40, 40)
            col = (240, 75, 15) if lava else (90, 155, 215)
            draw.line([(x0, y0), (x1, y1)], fill=col, width=2)

    img.save(os.path.join("assets/textures", filename))

def generate_icon(filename, bg_rgb, shape):
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.ellipse([4, 4, 60, 60], fill=bg_rgb + (255,), outline=(240, 220, 160, 255), width=3)

    if shape == "grain":
        draw.line([(32, 48), (32, 16)], fill=(255, 240, 150, 255), width=4)
        for y in [22, 30, 38]:
            draw.ellipse([20, y - 4, 30, y + 4], fill=(255, 230, 110, 255))
            draw.ellipse([34, y - 4, 44, y + 4], fill=(255, 230, 110, 255))
    elif shape == "stone":
        draw.polygon([(18, 46), (28, 20), (42, 24), (48, 46)], fill=(200, 205, 215, 255))
    elif shape == "wood":
        draw.polygon([(32, 14), (16, 42), (48, 42)], fill=(90, 180, 95, 255))
        draw.rectangle([28, 42, 36, 52], fill=(110, 75, 45, 255))
    elif shape == "ore":
        draw.polygon([(32, 14), (46, 32), (32, 50), (18, 32)], fill=(110, 215, 255, 255))

    img.save(os.path.join("assets/icons", filename))

def generate_wav(filename, freq_start, freq_end, duration, noise_mix=0.0):
    sample_rate = 22050
    num_samples = int(sample_rate * duration)
    path = os.path.join("assets/audio", filename)

    with wave.open(path, "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)

        for i in range(num_samples):
            t = i / sample_rate
            progress = i / num_samples
            freq = freq_start + (freq_end - freq_start) * progress
            envelope = math.sin(progress * math.pi)
            tone = math.sin(2 * math.pi * freq * t)
            noise = random.uniform(-1, 1) * noise_mix
            val = int(max(-1.0, min(1.0, (tone * (1 - noise_mix) + noise) * envelope)) * 28000)
            wf.writeframes(struct.pack("<h", val))

if __name__ == "__main__":
    ensure_dirs()
    # 1. Generate Seamless Terrain Textures
    generate_terrain_texture("grass_albedo.png", (125, 155, 78), 18)
    generate_terrain_texture("forest_floor.png", (42, 72, 44), 16)
    generate_terrain_texture("rock_cliff.png", (120, 124, 132), 24)
    generate_terrain_texture("volcanic_ash.png", (45, 40, 44), 15, veins=True, lava=True)
    generate_terrain_texture("water_ripples.png", (45, 115, 175), 14, veins=True, lava=False)
    generate_terrain_texture("stone_cobble.png", (175, 172, 165), 20)

    # 2. Generate HUD Resource Icons
    generate_icon("grain.png", (165, 130, 40), "grain")
    generate_icon("stone.png", (95, 100, 110), "stone")
    generate_icon("wood.png",  (45, 105, 55),  "wood")
    generate_icon("ore.png",   (45, 95, 140),  "ore")

    # 3. Generate Battle Audio Effects
    generate_wav("march_horn.wav", 146.8, 220.0, 0.85, noise_mix=0.05)     # Deep Gondor war horn
    generate_wav("sword_clash.wav", 900.0, 240.0, 0.35, noise_mix=0.65)    # Metallic clash
    generate_wav("victory_fanfare.wav", 293.6, 440.0, 0.75, noise_mix=0.0) # Victory chime

    print("All textures, icons, and audio files generated inside assets/!")

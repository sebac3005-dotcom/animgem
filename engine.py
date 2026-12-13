import math

import imageio
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

PALETTES = {
    "neon": ["#0d0221", "#ff2a6d", "#d1f7ff", "#05d9e8", "#7700a6"],
    "aurore": ["#02010a", "#0b3954", "#087e8b", "#5eead4", "#e8fff9"],
    "coucher": ["#0f0c29", "#8e2de2", "#ff416c", "#ffb347", "#fff1c1"],
    "ocean": ["#01030a", "#03045e", "#0077b6", "#00b4d8", "#caf0f8"],
    "feu": ["#0d0000", "#3d0c02", "#a4161a", "#ff5714", "#ffd166"],
    "mono": ["#000000", "#3a3a3a", "#8f8f8f", "#d6d6d6", "#ffffff"],
}

PRESETS = {
    "plasma": {"label": "Plasma organique", "palette": "neon"},
    "vagues": {"label": "Vagues d'interférence", "palette": "ocean"},
    "tunnel": {"label": "Tunnel hypnotique", "palette": "coucher"},
    "spirale": {"label": "Spirale galactique", "palette": "aurore"},
    "rayons": {"label": "Rayons de lumière", "palette": "coucher"},
    "nebuleuse": {"label": "Nébuleuse cosmique", "palette": "aurore"},
    "mosaique": {"label": "Mosaïque hexagonale", "palette": "ocean"},
    "meteores": {"label": "Étoiles filantes", "palette": "mono"},
    "particules": {"label": "Particules lumineuses", "palette": "neon"},
    "etoiles": {"label": "Champ d'étoiles", "palette": "mono"},
    "formes": {"label": "Formes géométriques", "palette": "feu"},
}

RESOLUTIONS = [
    {"label": "640×360", "width": 640, "height": 360},
    {"label": "854×480", "width": 854, "height": 480},
    {"label": "1280×720 (HD)", "width": 1280, "height": 720},
    {"label": "1920×1080 (Full HD)", "width": 1920, "height": 1080},
    {"label": "720×1280 (vertical)", "width": 720, "height": 1280},
    {"label": "1080×1920 (vertical HD)", "width": 1080, "height": 1920},
]


def _hex_to_rgb(value):
    value = value.lstrip("#")
    return np.array([int(value[i:i + 2], 16) for i in (0, 2, 4)], dtype=float)


def build_lut(colors):
    stops = np.stack([_hex_to_rgb(c) for c in colors]) / 255.0
    idx = np.linspace(0, len(stops) - 1, 256)
    channels = [np.interp(idx, np.arange(len(stops)), stops[:, i]) for i in range(3)]
    return np.stack(channels, axis=-1)


def _clamp(value, low, high):
    return max(low, min(high, value))


def _ease(u):
    u = _clamp(u, 0, 1)
    return u * u * (3 - 2 * u)


class AnimationEngine:
    def __init__(self, params):
        self.preset = params.get("preset", "plasma")
        if self.preset not in PRESETS:
            raise ValueError(f"Préréglage inconnu : {self.preset}")
        self.width = _clamp(int(params.get("width", 1280)), 64, 3840)
        self.height = _clamp(int(params.get("height", 720)), 64, 2160)
        self.duration = _clamp(float(params.get("duration", 8)), 1, 60)
        self.fps = _clamp(int(params.get("fps", 30)), 10, 60)
        self.speed = _clamp(float(params.get("speed", 1.0)), 0.1, 4.0)
        self.seed = int(params.get("seed", 42))
        palette_name = params.get("palette") or PRESETS[self.preset]["palette"]
        self.lut = build_lut(PALETTES.get(palette_name, PALETTES["neon"]))
        self.rng = np.random.default_rng(self.seed)
        self.text = str(params.get("text") or "").strip()[:80]
        self.text_position = params.get("text_position", "bas")
        if self.text_position not in ("haut", "centre", "bas"):
            self.text_position = "bas"
        self.text_animation = params.get("text_animation", "fade")
        if self.text_animation not in ("fade", "slide", "pulse"):
            self.text_animation = "fade"
        self._font_cache = {}
        self.preset_end = params.get("preset_end") or None
        if self.preset_end not in PRESETS or self.preset_end == self.preset:
            self.preset_end = None
        self.crossfade = _clamp(float(params.get("crossfade", 2.0)), 0.5, max(0.5, self.duration / 2))
        self.fades = bool(params.get("fades", False))
        self._params = dict(params)
        self._engine_b = None
        self._build_grids()
        self._build_scene()

    def _build_grids(self):
        aspect = self.width / self.height
        xs = np.linspace(-aspect, aspect, self.width, dtype=np.float32)
        ys = np.linspace(-1, 1, self.height, dtype=np.float32)
        self.X, self.Y = np.meshgrid(xs, ys)
        self.R = np.hypot(self.X, self.Y).astype(np.float32)
        self.A = np.arctan2(self.Y, self.X).astype(np.float32)

    def _build_scene(self):
        self.scene = {}
        if self.preset == "vagues":
            n = 6
            self.scene["centers"] = self.rng.uniform(-1, 1, size=(n, 2)) * np.array(
                [self.width / self.height, 1.0], dtype=np.float32
            )
            self.scene["freqs"] = self.rng.uniform(4, 11, size=n)
            self.scene["phases"] = self.rng.uniform(0, 2 * math.pi, size=n)
        elif self.preset == "particules":
            n = 70
            self.scene["particles"] = {
                "theta0": self.rng.uniform(0, 2 * math.pi, n),
                "radius": self.rng.uniform(0.12, 0.95, n),
                "ang_speed": self.rng.uniform(0.15, 0.7, n) * self.rng.choice([-1, 1], n),
                "size": self.rng.uniform(0.02, 0.09, n),
                "phase": self.rng.uniform(0, 2 * math.pi, n),
                "color": self.rng.integers(60, 256, n),
            }
        elif self.preset == "etoiles":
            n = 420
            self.scene["stars"] = {
                "x": self.rng.uniform(-1, 1, n),
                "y": self.rng.uniform(-1, 1, n),
                "z0": self.rng.uniform(0.05, 1.0, n),
                "speed": self.rng.uniform(0.05, 0.18, n),
                "tint": self.rng.integers(0, 256, n),
            }
        elif self.preset == "nebuleuse":
            self.scene["lattices"] = [
                (self.rng.uniform(0, 1, (res, res)).astype(np.float32), amp, speed)
                for res, amp, speed in ((6, 1.0, 0.35), (12, 0.5, 0.8), (24, 0.25, 1.6), (48, 0.12, 2.8))
            ]
            self.scene["star_lat"] = self.rng.uniform(0, 1, (96, 96)).astype(np.float32)
        elif self.preset == "meteores":
            n_stars = 150
            self.scene["sky_stars"] = {
                "x": self.rng.uniform(0, 1, n_stars),
                "y": self.rng.uniform(0, 1, n_stars),
                "size": self.rng.uniform(0.7, 2.2, n_stars),
                "phase": self.rng.uniform(0, 2 * math.pi, n_stars),
                "freq": self.rng.uniform(0.5, 2.5, n_stars),
                "tint": self.rng.integers(0, 256, n_stars),
            }
            n_met = 6
            angles = self.rng.uniform(0.35, 1.15, n_met)
            flip = self.rng.random(n_met) < 0.5
            angles = np.where(flip, math.pi - angles, angles)
            self.scene["meteors"] = {
                "x0": self.rng.uniform(-0.3, 1.1, n_met),
                "y0": self.rng.uniform(-0.35, 0.45, n_met),
                "dx": np.cos(angles),
                "dy": np.sin(angles),
                "speed": self.rng.uniform(0.10, 0.26, n_met),
                "offset": self.rng.uniform(0, 1, n_met),
                "length": self.rng.uniform(0.16, 0.36, n_met),
            }
        elif self.preset == "formes":
            n = 7
            self.scene["shapes"] = {
                "sides": self.rng.integers(3, 9, n),
                "radius": np.linspace(0.9, 0.2, n),
                "speed": self.rng.uniform(-0.8, 0.8, n),
                "color": self.rng.integers(80, 256, n),
                "phase": self.rng.uniform(0, 2 * math.pi, n),
            }

    def _sample_noise(self, lat, shift):
        res = lat.shape[0]
        u = (self.X * res * 0.5 + shift) % res
        v = (self.Y * res * 0.5 + shift * 0.7) % res
        x0 = np.floor(u).astype(np.int32)
        y0 = np.floor(v).astype(np.int32)
        fx, fy = u - x0, v - y0
        sx, sy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
        x1, y1 = (x0 + 1) % res, (y0 + 1) % res
        x0, y0 = x0 % res, y0 % res
        a, b = lat[y0, x0], lat[y0, x1]
        c, d = lat[y1, x0], lat[y1, x1]
        return (a * (1 - sx) + b * sx) * (1 - sy) + (c * (1 - sx) + d * sx) * sy

    def _hex_value(self, t):
        size = 0.085
        q = (math.sqrt(3) / 3 * self.X - self.Y / 3) / size
        r = (2 / 3 * self.Y) / size
        cx, cz = q, r
        cy = -cx - cz
        rx, ry, rz = np.round(cx), np.round(cy), np.round(cz)
        dx, dy, dz = np.abs(rx - cx), np.abs(ry - cy), np.abs(rz - cz)
        fix_dy = (dx > dy) & (dx > dz)
        rx[fix_dy] = -ry[fix_dy] - rz[fix_dy]
        fix_dz = (~fix_dy) & (dz > dy)
        rz[fix_dz] = -rx[fix_dz] - ry[fix_dz]
        dist = (np.abs(rx) + np.abs(ry) + np.abs(rz)) / 2
        h = np.mod(np.sin(rx * 127.1 + rz * 311.7) * 43758.5453, 1.0)
        v = 0.5 + 0.5 * np.sin(dist * 2.2 - t * 2.0 + h * 2 * math.pi)
        ccx = size * math.sqrt(3) * (rx + rz / 2)
        ccy = size * 1.5 * rz
        d = np.hypot(self.X - ccx, self.Y - ccy) / size
        v *= 1 - np.clip((d - 0.80) * 9, 0, 0.55)
        return v

    def _field_frame(self, t):
        if self.preset == "plasma":
            v = (
                np.sin(self.X * 2.3 + t * 1.1)
                + np.sin(self.Y * 1.9 - t * 0.8)
                + np.sin((self.X + self.Y) * 1.5 + t * 1.4)
                + np.sin(self.R * 5.0 - t * 2.0)
            ) / 8.0 + 0.5
        elif self.preset == "vagues":
            v = np.zeros_like(self.R)
            for (cx, cy), f, ph in zip(self.scene["centers"], self.scene["freqs"], self.scene["phases"]):
                v += np.sin(np.hypot(self.X - cx, self.Y - cy) * f - t * 2.2 + ph)
            v = v / (2.0 * len(self.scene["centers"])) + 0.5
        elif self.preset == "tunnel":
            v = 0.5 + 0.5 * np.sin(self.A * 8.0 + 4.0 / (self.R + 0.08) - t * 2.5)
            v *= np.clip(1.15 - self.R * 0.35, 0, 1)
        elif self.preset == "rayons":
            v = np.power(0.5 + 0.5 * np.sin(self.A * 14.0 + t * 2.2 + np.sin(self.R * 3.0 - t) * 1.2), 2.2)
            v *= np.clip(1.5 - self.R * 1.1, 0, 1)
            v += 0.55 * np.exp(-self.R * 2.6)
        elif self.preset == "nebuleuse":
            v = np.zeros_like(self.R)
            for lat, amp, speed in self.scene["lattices"]:
                v += amp * self._sample_noise(lat, t * speed)
            v /= 1.87
            v = np.clip((v - 0.30) / 0.42, 0, 1) ** 1.35
            stars = self._sample_noise(self.scene["star_lat"], t * 2.4)
            v = np.where(stars > 0.988, 1.0, v)
        elif self.preset == "mosaique":
            v = self._hex_value(t)
        else:
            v = 0.5 + 0.5 * np.sin(self.A * 6.0 + 14.0 * self.R - t * 2.0)
            v *= np.clip(1.1 - self.R * 0.25, 0, 1)
        v = np.clip(v, 0, 1)
        return (self.lut[(v * 255).astype(np.uint8)] * 255).astype(np.uint8)

    def _sprite(self, size):
        n = 65
        ax = np.linspace(-1, 1, n)
        g = np.exp(-(ax ** 2 + ax[:, None] ** 2) / 0.18).astype(np.float32)
        return g, n

    def _particle_positions(self, t):
        p = self.scene["particles"]
        rad = p["radius"] * (0.85 + 0.15 * np.sin(t * 0.7 + p["phase"]))
        theta = p["theta0"] + p["ang_speed"] * t
        cx = self.width / 2 + rad * (self.width / 2) * np.cos(theta)
        cy = self.height / 2 + rad * (self.height / 2) * np.sin(theta)
        return cx, cy

    def _particles_frame(self, t):
        grad = np.linspace(0, 1, self.height, dtype=np.float32)[:, None, None]
        c1, c2 = self.lut[30], self.lut[120]
        base = (c1[None, None, :] * (1 - grad) + c2[None, None, :] * grad)
        arr = base.astype(np.float32).repeat(self.width, axis=1)
        glow, sprite_n = self._sprite(0)
        cx, cy = self._particle_positions(t)
        p = self.scene["particles"]
        for i in range(len(p["theta0"])):
            size = max(8, int(p["size"][i] * min(self.width, self.height)))
            color = self.lut[p["color"][i]] * 255.0
            px, py = int(cx[i] - size / 2), int(cy[i] - size / 2)
            sx0, sy0 = max(0, -px), max(0, -py)
            sx1, sy1 = min(sprite_n, self.width - px), min(sprite_n, self.height - py)
            if sx1 <= sx0 or sy1 <= sy0:
                continue
            region = arr[py + sy0:py + sy1, px + sx0:px + sx1, :]
            region += glow[sy0:sy1, sx0:sx1, None] * color[None, None, :] * 0.9
        return np.clip(arr, 0, 255).astype(np.uint8)

    def _stars_frame(self, t):
        img = Image.fromarray(np.zeros((self.height, self.width, 3), dtype=np.uint8))
        draw = ImageDraw.Draw(img)
        cx, cy = self.width / 2, self.height / 2
        s = self.scene["stars"]
        for i in range(len(s["x"])):
            z = (s["z0"][i] - t * s["speed"][i]) % 1.0
            z = max(z, 1e-3)
            scale = 1.0 / z
            px = cx + s["x"][i] * scale * self.width * 0.25
            py = cy + s["y"][i] * scale * self.height * 0.25
            if px < -4 or px > self.width + 4 or py < -4 or py > self.height + 4:
                continue
            r = max(1.0, (1.0 - z) * self.width * 0.004)
            color = tuple(int(c) for c in self.lut[min(255, int((1.0 - z) * 160 + 40 + s["tint"][i] * 0.2))] * 255)
            draw.ellipse([px - r, py - r, px + r, py + r], fill=color)
        return np.asarray(img)

    def _meteors_frame(self, t):
        grad = np.linspace(0, 1, self.height, dtype=np.float32)[:, None, None]
        c1, c2 = self.lut[5], self.lut[45]
        base = (c1[None, None, :] * (1 - grad) + c2[None, None, :] * grad)
        img = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8).repeat(self.width, axis=1))
        draw = ImageDraw.Draw(img)
        s = self.scene["sky_stars"]
        for i in range(len(s["x"])):
            b = 0.5 + 0.5 * np.sin(2 * math.pi * t * s["freq"][i] + s["phase"][i])
            r = s["size"][i] * self.width / 1280
            color = tuple(int(c) for c in self.lut[min(255, int(110 + 145 * b))] * 255)
            draw.ellipse([s["x"][i] * self.width - r, s["y"][i] * self.height - r,
                          s["x"][i] * self.width + r, s["y"][i] * self.height + r], fill=color)
        m = self.scene["meteors"]
        travel = 2.2 * min(self.width, self.height)
        segments = 16
        for i in range(len(m["dx"])):
            u = (t * m["speed"][i] + m["offset"][i]) % 1.0
            progress = u * 1.7 - 0.35
            if not (0.02 < progress < 1.25):
                continue
            alpha = min(1.0, math.sin(progress / 1.3 * math.pi) * 1.4)
            head_x = m["x0"][i] * self.width + m["dx"][i] * progress * travel
            head_y = m["y0"][i] * self.height + m["dy"][i] * progress * travel
            length = m["length"][i] * min(self.width, self.height)
            for seg in range(segments):
                f0, f1 = seg / segments, (seg + 1) / segments
                bright = (1 - f0) ** 1.6 * alpha
                p0 = (head_x - m["dx"][i] * length * f0, head_y - m["dy"][i] * length * f0)
                p1 = (head_x - m["dx"][i] * length * f1, head_y - m["dy"][i] * length * f1)
                color = tuple(int(c) for c in self.lut[min(255, int(110 + 145 * bright))] * 255)
                draw.line([p0, p1], fill=color, width=max(1, int(3.5 * bright * self.width / 1280) + 1))
            hr = max(2, int(3.5 * self.width / 1280))
            color = tuple(int(c) for c in self.lut[255] * 255)
            draw.ellipse([head_x - hr, head_y - hr, head_x + hr, head_y + hr], fill=color)
        return np.asarray(img)

    def _font(self, size):
        size = max(10, int(size))
        if size not in self._font_cache:
            try:
                self._font_cache[size] = ImageFont.load_default(size=size)
            except TypeError:
                self._font_cache[size] = ImageFont.load_default()
        return self._font_cache[size]

    def _overlay_text(self, frame, t):
        img = Image.fromarray(frame)
        draw = ImageDraw.Draw(img, "RGBA")
        total = self.duration
        fade_in = min(1.0, t / 1.2)
        fade_out = min(1.0, (total - t) / 1.2) if total > 2.5 else 1.0
        alpha = max(0.0, min(fade_in, fade_out))
        if alpha <= 0:
            return np.asarray(img)
        if self.text_animation == "pulse":
            font = self._font(self.height * 0.062 * (1 + 0.05 * math.sin(t * 2.6 * math.pi)))
            alpha = max(alpha, min(1.0, t / 0.4))
        else:
            font = self._font(self.height * 0.062)
        bbox = draw.textbbox((0, 0), self.text, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        x = (self.width - tw) / 2
        if self.text_position == "haut":
            y = self.height * 0.08
        elif self.text_position == "centre":
            y = (self.height - th) / 2
        else:
            y = self.height - th - self.height * 0.1
        if self.text_animation == "slide":
            y += (1 - min(1.0, t / 1.2)) * self.height * 0.08
        color = tuple(int(c) for c in self.lut[250] * 255) + (int(alpha * 255),)
        shadow = (0, 0, 0, int(alpha * 190))
        offset = max(2, int(self.height * 0.004))
        draw.text((x + offset, y + offset), self.text, font=font, fill=shadow)
        draw.text((x, y), self.text, font=font, fill=color)
        return np.asarray(img)

    def _shapes_frame(self, t):
        base_v = np.clip(self.R / 1.6, 0, 1)
        img = Image.fromarray((self.lut[(base_v * 255).astype(np.uint8)] * 255).astype(np.uint8))
        w = self.width
        glow = Image.new("RGB", img.size, (0, 0, 0))
        d_sharp = ImageDraw.Draw(img)
        d_glow = ImageDraw.Draw(glow)
        s = self.scene["shapes"]
        for i in range(len(s["sides"])):
            angle = t * s["speed"][i] * 2 + s["phase"][i]
            radius = s["radius"][i] * min(w, self.height) * 0.55
            sides = int(s["sides"][i])
            cx, cy = w / 2, self.height / 2
            pts = []
            for k in range(sides):
                a = angle + 2 * math.pi * k / sides
                pts.append((cx + radius * math.cos(a), cy + radius * math.sin(a)))
            color = tuple(int(c) for c in self.lut[s["color"][i]] * 255)
            width = max(2, int(min(w, self.height) * 0.004))
            d_glow.polygon(pts, outline=color, width=width * 3)
            d_sharp.polygon(pts, outline=color, width=width)
        glow = glow.filter(ImageFilter.GaussianBlur(radius=min(w, self.height) * 0.01))
        out = np.clip(np.asarray(img).astype(np.int16) + np.asarray(glow).astype(np.int16), 0, 255)
        return out.astype(np.uint8)

    def _base_frame(self, t):
        if self.preset in ("plasma", "vagues", "tunnel", "spirale", "rayons", "nebuleuse", "mosaique"):
            return self._field_frame(t).astype(np.uint8)
        if self.preset == "particules":
            return self._particles_frame(t)
        if self.preset == "etoiles":
            return self._stars_frame(t)
        if self.preset == "meteores":
            return self._meteors_frame(t)
        return self._shapes_frame(t)

    def _crossfade_frame(self, result, t):
        start = self.duration - self.crossfade
        if t < start:
            return result
        if self._engine_b is None:
            sub = dict(self._params)
            sub["preset"] = self.preset_end
            sub.pop("preset_end", None)
            sub["text"] = ""
            sub["fades"] = False
            self._engine_b = AnimationEngine(sub)
        alpha = _ease((t - start) / self.crossfade)
        other = self._engine_b._base_frame(t).astype(np.float32)
        return (result.astype(np.float32) * (1 - alpha) + other * alpha).astype(np.uint8)

    def frame(self, t):
        result = self._base_frame(t)
        if self.preset_end:
            result = self._crossfade_frame(result, t)
        if self.text:
            result = self._overlay_text(result, t)
        if self.fades:
            fade_len = min(1.0, self.duration * 0.08)
            factor = min(1.0, t / fade_len) * min(1.0, (self.duration - t) / fade_len)
            result = (result.astype(np.float32) * max(0.0, factor)).astype(np.uint8)
        return result

    def render_mp4(self, path, progress_callback=None):
        total = max(1, int(self.duration * self.fps))
        with imageio.get_writer(
            str(path),
            fps=self.fps,
            codec="libx264",
            quality=8,
            pixelformat="yuv420p",
            macro_block_size=1,
        ) as writer:
            for i in range(total):
                writer.append_data(self.frame((i / self.fps) * self.speed))
                if progress_callback:
                    progress_callback(i + 1, total)

    def render_gif(self, path, progress_callback=None):
        from PIL import Image as PILImage

        scale = min(1.0, 480 / self.width)
        gw, gh = max(2, int(self.width * scale) // 2 * 2), max(2, int(self.height * scale) // 2 * 2)
        gif_fps = min(self.fps, 12)
        total = max(1, int(self.duration * gif_fps))
        step = self.fps / gif_fps
        with imageio.get_writer(str(path), mode="I", duration=1.0 / gif_fps, loop=0) as writer:
            for i in range(total):
                frame = self.frame((i * step / self.fps) * self.speed)
                img = PILImage.fromarray(frame).resize((gw, gh), PILImage.LANCZOS)
                writer.append_data(np.asarray(img))
                if progress_callback:
                    progress_callback(i + 1, total)

    def render_preview_png(self, size=560):
        t = (self.duration * 0.5) * self.speed
        frame = self.frame(t)
        img = Image.fromarray(frame)
        scale = size / img.width
        img = img.resize((size, max(2, int(img.height * scale))), Image.LANCZOS)
        import io

        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()

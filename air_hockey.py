"""
NEON AIR HOCKEY  -  pygame ile yazilmis hava hokeyi
Kurulum:  pip install pygame
Calistir: python air_hockey.py

Kontroller
  1 Oyuncu modu : fare ile kontrol et, CPU'ya karsi oyna
  2 Oyuncu modu : P1 = W A S D   |   P2 = ok tuslari
  TAB   : mod degistir (1P / 2P)
  1 2 3 : CPU zorlugu (kolay / orta / zor)
  P     : duraklat      R : yeniden basla      ESC : cikis
"""
import math
import random
import sys
from array import array
from collections import deque

import pygame
from pygame.math import Vector2 as V

# ----------------------------------------------------------------- RENKLER
BG_TOP = (8, 6, 26)
TABLE_COL = (14, 12, 42)
GRID_COL = (22, 20, 60)
CYAN = (0, 229, 255)
MAGENTA = (255, 46, 196)
YELLOW = (255, 230, 0)
PURPLE = (140, 80, 255)
WHITE = (240, 240, 255)

# ----------------------------------------------------------------- OLCULER
W, H = 1100, 660
TX, TY, TW, TH = 60, 90, 980, 500
CX, CY = TX + TW // 2, TY + TH // 2
GOAL_H = 220
GOAL_TOP, GOAL_BOT = CY - GOAL_H // 2, CY + GOAL_H // 2
MALLET_R, PUCK_R = 40, 24
MAX_PUCK = 30
WIN_SCORE = 7
AI_SPEED = {1: 7, 2: 10, 3: 14}
LEVEL_NAME = {1: "KOLAY", 2: "ORTA", 3: "ZOR"}

SOUNDS = {}


def dim(color, k):
    return tuple(int(c * k) for c in color)


def near_corner(pos, margin):
    """pos, masanin herhangi bir kosesine margin pikselden yakin mi?"""
    return ((pos.x < TX + margin or pos.x > TX + TW - margin) and
            (pos.y < TY + margin or pos.y > TY + TH - margin))


# ----------------------------------------------------------------- SES
def make_tone(f0, f1, ms, vol=0.4):
    n = int(44100 * ms / 1000)
    buf = array("h")
    phase = 0.0
    for i in range(n):
        t = i / n
        phase += 2 * math.pi * (f0 + (f1 - f0) * t) / 44100
        buf.append(int(32767 * vol * (1 - t) ** 2 * math.sin(phase)))
    return pygame.mixer.Sound(buffer=buf.tobytes())


def init_sounds():
    try:
        SOUNDS["hit"] = make_tone(520, 260, 90, 0.5)
        SOUNDS["wall"] = make_tone(240, 160, 60, 0.35)
        SOUNDS["goal"] = make_tone(300, 900, 450, 0.5)
        SOUNDS["win"] = make_tone(400, 1300, 800, 0.5)
    except Exception:
        SOUNDS.clear()


def play(name, vol=1.0):
    s = SOUNDS.get(name)
    if s:
        s.set_volume(max(0.05, min(1.0, vol)))
        s.play()


# ----------------------------------------------------------------- GLOW
_glow_cache = {}


def glow(radius, color):
    key = (radius, color)
    if key not in _glow_cache:
        s = pygame.Surface((radius * 2, radius * 2))
        s.fill((0, 0, 0))
        for i in range(radius, 0, -2):
            t = 1 - i / radius
            pygame.draw.circle(s, dim(color, 0.9 * t * t), (radius, radius), i)
        _glow_cache[key] = s
    return _glow_cache[key]


def add_glow(surf, pos, radius, color):
    surf.blit(glow(radius, color), (pos[0] - radius, pos[1] - radius),
              special_flags=pygame.BLEND_ADD)


def neon(draw_fn, color):
    """draw_fn(color, width) katman katman cizilerek neon etkisi verir."""
    for w, a in ((10, 0.12), (6, 0.25), (3, 0.55), (1, 1.0)):
        draw_fn(dim(color, a), w)


def neon_text(surf, text, font, color, center):
    base = font.render(text, True, color)
    soft = font.render(text, True, dim(color, 0.35))
    r = base.get_rect(center=center)
    for dx, dy in ((-3, 0), (3, 0), (0, -3), (0, 3), (-2, -2), (2, 2), (-2, 2), (2, -2)):
        surf.blit(soft, r.move(dx, dy))
    surf.blit(base, r)


# ----------------------------------------------------------------- MASA
def build_table():
    s = pygame.Surface((W, H))
    for y in range(H):
        t = y / H
        s.fill((int(8 + 10 * t), int(6 + 4 * t), int(26 + 18 * t)), (0, y, W, 1))

    rect = pygame.Rect(TX, TY, TW, TH)
    pygame.draw.rect(s, TABLE_COL, rect, border_radius=36)

    # izgara
    s.set_clip(rect.inflate(-24, -24))
    for x in range(TX, TX + TW, 40):
        pygame.draw.line(s, GRID_COL, (x, TY), (x, TY + TH))
    for y in range(TY, TY + TH, 40):
        pygame.draw.line(s, GRID_COL, (TX, y), (TX + TW, y))
    s.set_clip(None)

    # kenar cercevesi
    neon(lambda c, w: pygame.draw.rect(s, c, rect, w, border_radius=36), PURPLE)

    # kale agizlarini ac
    pygame.draw.rect(s, TABLE_COL, (TX - 2, GOAL_TOP, 16, GOAL_H))
    pygame.draw.rect(s, TABLE_COL, (TX + TW - 14, GOAL_TOP, 16, GOAL_H))

    # kale cukurlari
    for side, col in ((-1, CYAN), (1, MAGENTA)):
        x0 = TX if side < 0 else TX + TW
        x1 = x0 + side * 36
        pygame.draw.rect(s, (5, 4, 16),
                         (min(x0, x1) - (2 if side < 0 else 0), GOAL_TOP, 38, GOAL_H))
        pts = [(x0, GOAL_TOP), (x1, GOAL_TOP), (x1, GOAL_BOT), (x0, GOAL_BOT)]
        neon(lambda c, w, pts=pts: pygame.draw.lines(s, c, False, pts, w), col)

    # kale cizgisi yaylari
    for (cx, col, clip) in ((TX, CYAN, pygame.Rect(TX + 3, TY, TW, TH)),
                            (TX + TW, MAGENTA, pygame.Rect(TX, TY, TW - 3, TH))):
        s.set_clip(clip)
        neon(lambda c, w, cx=cx: pygame.draw.circle(s, c, (cx, CY), 150, w), dim(col, 0.6))
        s.set_clip(None)

    # orta cizgi ve daire
    neon(lambda c, w: pygame.draw.line(s, c, (CX, TY + 6), (CX, TY + TH - 6), max(1, w // 2)),
         dim(PURPLE, 0.8))
    neon(lambda c, w: pygame.draw.circle(s, c, (CX, CY), 90, w), dim(PURPLE, 0.8))
    pygame.draw.circle(s, WHITE, (CX, CY), 6)
    return s


# ----------------------------------------------------------------- OBJELER
class Mallet:
    def __init__(self, color, side):
        self.color = color
        self.side = side  # -1 sol, +1 sag
        self.pos = V(0, 0)
        self.vel = V(0, 0)
        self.home()

    def home(self):
        self.pos = V(TX + 140 if self.side < 0 else TX + TW - 140, CY)
        self.vel = V(0, 0)

    def bounds(self):
        r = MALLET_R
        if self.side < 0:
            return TX + r, CX - r, TY + r, TY + TH - r
        return CX + r, TX + TW - r, TY + r, TY + TH - r

    def move_to(self, target, max_speed):
        d = V(target) - self.pos
        if d.length() > max_speed:
            d.scale_to_length(max_speed)
        new = self.pos + d
        x0, x1, y0, y1 = self.bounds()
        new.x = max(x0, min(x1, new.x))
        new.y = max(y0, min(y1, new.y))
        self.vel = new - self.pos
        self.pos = new

    def draw(self, c):
        p = (int(self.pos.x), int(self.pos.y))
        add_glow(c, p, MALLET_R * 2, self.color)
        pygame.draw.circle(c, (10, 8, 30), p, MALLET_R)
        pygame.draw.circle(c, self.color, p, MALLET_R, 4)
        pygame.draw.circle(c, dim(self.color, 0.45), p, MALLET_R - 12, 2)
        pygame.draw.circle(c, self.color, p, 12)
        pygame.draw.circle(c, WHITE, p, 5)


class Puck:
    def __init__(self):
        self.pos = V(CX, CY)
        self.vel = V(0, 0)
        self.trail = deque(maxlen=20)

    def draw(self, c):
        n = len(self.trail)
        for i, tp in enumerate(self.trail):
            t = (i + 1) / (n + 1)
            pygame.draw.circle(c, dim(YELLOW, 0.35 * t), (int(tp.x), int(tp.y)),
                               max(2, int(PUCK_R * t)))
        p = (int(self.pos.x), int(self.pos.y))
        add_glow(c, p, 60, YELLOW)
        pygame.draw.circle(c, (30, 26, 4), p, PUCK_R)
        pygame.draw.circle(c, YELLOW, p, PUCK_R, 4)
        pygame.draw.circle(c, WHITE, p, 6)


# ----------------------------------------------------------------- OYUN
class Game:
    def __init__(self):
        self.screen = pygame.display.set_mode((W, H))
        self.canvas = pygame.Surface((W, H))
        self.table = build_table()
        self.f_big = pygame.font.SysFont("consolas,dejavusansmono,couriernew,monospace", 84, bold=True)
        self.f_mid = pygame.font.SysFont("consolas,dejavusansmono,couriernew,monospace", 44, bold=True)
        self.f_small = pygame.font.SysFont("consolas,dejavusansmono,couriernew,monospace", 20, bold=True)
        self.mode = 1
        self.level = 2
        self.paused = False
        self.particles = []
        self.shake = 0
        self.wall_cd = 0
        self.p1 = Mallet(CYAN, -1)
        self.p2 = Mallet(MAGENTA, 1)
        self.puck = Puck()
        self.new_match()

    # --- durum
    def new_match(self):
        self.score = [0, 0]
        self.state = "play"
        self.timer = 0
        self.winner = None
        self.last_scorer = 0
        self.serve(random.choice((-1, 1)))

    def serve(self, side):
        self.p1.home()
        self.p2.home()
        self.puck.pos = V(CX + side * 170, CY)
        self.puck.vel = V(0, 0)
        self.puck.trail.clear()
        self.pin_timer = 0
        self.ai_release = 0
        self.state = "play"

    def burst(self, pos, color, n=24, speed=8):
        for _ in range(n):
            a = random.uniform(0, math.tau)
            s = random.uniform(1, speed)
            life = random.randint(20, 45)
            self.particles.append([V(pos), V(math.cos(a), math.sin(a)) * s, life, color, life])

    # --- yapay zeka
    def ai_target(self):
        p, m = self.puck, self.p2
        if self.ai_release > 0:
            return V(TX + TW - 230, CY)
        if p.pos.x > CX and near_corner(p.pos, 95) and p.vel.length() < 6:
            # koseye sikisan puck'a dokunma: geri cekil, puck disari ciksin
            return V(TX + TW - 230, CY)
        if p.pos.x > CX - 20:
            if m.pos.x > p.pos.x + 8:
                return V(p.pos.x - 12, p.pos.y)          # vur
            return V(p.pos.x + 75, p.pos.y)              # arkasina gec
        return V(TX + TW - 110, max(GOAL_TOP + 20, min(GOAL_BOT - 20, p.pos.y)))

    # --- fizik
    def walls(self):
        pk = self.puck
        r = PUCK_R
        hit = False
        R = 36  # masanin cizilen kose yaricapi ile ayni
        inner = R - r
        cx = TX + R if pk.pos.x < TX + R else (TX + TW - R if pk.pos.x > TX + TW - R else None)
        cy = TY + R if pk.pos.y < TY + R else (TY + TH - R if pk.pos.y > TY + TH - R else None)
        if cx is not None and cy is not None:
            # yuvarlak kose: puck yay boyunca kayip cikar
            c = V(cx, cy)
            d = pk.pos - c
            dist = d.length()
            if dist > inner:
                n = d / dist
                pk.pos = c + n * inner
                vn = pk.vel.dot(n)
                if vn > 0:
                    pk.vel -= 1.92 * vn * n
                    hit = True
        else:
            if pk.pos.y < TY + r:
                pk.pos.y = TY + r
                pk.vel.y = abs(pk.vel.y) * 0.92
                hit = True
            elif pk.pos.y > TY + TH - r:
                pk.pos.y = TY + TH - r
                pk.vel.y = -abs(pk.vel.y) * 0.92
                hit = True
            in_goal = GOAL_TOP + r <= pk.pos.y <= GOAL_BOT - r
            if not in_goal:
                if pk.pos.x < TX + r:
                    pk.pos.x = TX + r
                    pk.vel.x = abs(pk.vel.x) * 0.92
                    hit = True
                elif pk.pos.x > TX + TW - r:
                    pk.pos.x = TX + TW - r
                    pk.vel.x = -abs(pk.vel.x) * 0.92
                    hit = True
        if hit and pk.vel.length() > 4 and self.wall_cd <= 0:
            self.wall_cd = 6
            play("wall", pk.vel.length() / 25)
            self.burst(pk.pos, PURPLE, 5, 4)

    def collide(self, m):
        pk = self.puck
        rr = PUCK_R + MALLET_R
        d = pk.pos - m.pos
        dist = d.length()
        if dist >= rr:
            return
        n = d / dist if dist > 0 else V(-m.side, 0)

        # 1) puck'i raketin disina tasi (duvarlara gore sinirla)
        pk.pos = m.pos + n * rr
        self.walls()
        d = pk.pos - m.pos
        dist = d.length()

        if dist < rr - 0.5:
            # SIKISMA: puck duvarla raket arasinda kaldi.
            # Darbe / efekt YOK; sadece raketi geri cek ve puck'i yavaslat.
            n2 = d / dist if dist > 0 else n
            x0, x1, y0, y1 = m.bounds()
            want = pk.pos - n2 * rr
            m.pos = V(max(x0, min(x1, want.x)), max(y0, min(y1, want.y)))
            m.vel = V(0, 0)
            pk.vel *= 0.6
            d = pk.pos - m.pos
            if d.length() < rr - 0.5:
                # raket de geri gidemiyorsa puck'i duvar boyunca merkeze dogru kaydir
                nn = d.normalize() if d.length() > 0 else n
                t = V(-nn.y, nn.x)
                if t.dot(V(CX, CY) - pk.pos) < 0:
                    t = -t
                pk.pos += t * 3
                self.walls()
            return

        # 2) normal vurus
        n = d / dist
        vn = (pk.vel - m.vel).dot(n)
        if vn < 0:
            impact = -vn
            pk.vel -= 1.92 * vn * n
            if pk.vel.length() > MAX_PUCK:
                pk.vel.scale_to_length(MAX_PUCK)
            if impact > 4:
                play("hit", pk.vel.length() / 22)
                self.burst(pk.pos - n * PUCK_R, m.color, 10, 6)
                self.shake = max(self.shake, min(8, impact / 4))

    def goal_check(self):
        pk = self.puck
        if pk.pos.x < TX - 8:
            self.scored(1)
        elif pk.pos.x > TX + TW + 8:
            self.scored(0)

    def scored(self, who):
        self.score[who] += 1
        self.last_scorer = who
        self.state = "goal"
        self.timer = 80
        self.shake = 16
        col = CYAN if who == 0 else MAGENTA
        self.burst(self.puck.pos, col, 70, 12)
        self.burst(self.puck.pos, YELLOW, 40, 9)
        play("goal")

    # --- guncelleme
    def kb(self, keys, l, r, u, d, speed):
        v = V(int(keys[r]) - int(keys[l]), int(keys[d]) - int(keys[u]))
        if v.length() > 0:
            v.scale_to_length(speed)
        return v

    def update(self):
        self.shake *= 0.85
        self.wall_cd -= 1
        self.ai_release = max(0, self.ai_release - 1)
        for p in self.particles:
            p[0] += p[1]
            p[1] *= 0.95
            p[2] -= 1
        self.particles = [p for p in self.particles if p[2] > 0]

        if self.paused or self.state == "over":
            return

        keys = pygame.key.get_pressed()
        if self.mode == 1:
            self.p1.move_to(pygame.mouse.get_pos(), 36)
            self.p2.move_to(self.ai_target(), AI_SPEED[self.level])
        else:
            self.p1.move_to(self.p1.pos + self.kb(keys, pygame.K_a, pygame.K_d, pygame.K_w, pygame.K_s, 15), 15)
            self.p2.move_to(self.p2.pos + self.kb(keys, pygame.K_LEFT, pygame.K_RIGHT, pygame.K_UP, pygame.K_DOWN, 15), 15)

        if self.state == "goal":
            self.timer -= 1
            if self.timer <= 0:
                if max(self.score) >= WIN_SCORE:
                    self.state = "over"
                    self.winner = 0 if self.score[0] > self.score[1] else 1
                    play("win")
                else:
                    self.serve(-1 if self.last_scorer == 1 else 1)
            return

        pk = self.puck
        pk.vel *= 0.994
        if near_corner(pk.pos, 110) and pk.vel.length() < 4:
            pk.vel += (V(CX, CY) - pk.pos).normalize() * 0.5
        for _ in range(3):
            pk.pos += pk.vel / 3
            self.walls()
            self.collide(self.p1)
            self.collide(self.p2)
            self.walls()
            if pk.pos.x < TX - 8 or pk.pos.x > TX + TW + 8:
                self.goal_check()
                break
        pk.trail.append(V(pk.pos))

        # kosede 3 sn'den uzun sikisma / titresme olursa serbest birak
        rr = PUCK_R + MALLET_R + 4
        touching = [m for m in (self.p1, self.p2) if (pk.pos - m.pos).length() < rr]
        if touching and near_corner(pk.pos, 110) and pk.vel.length() < 4:
            self.pin_timer += 1
        else:
            self.pin_timer = 0
        if self.pin_timer >= 180:
            self.pin_timer = 0
            self.ai_release = 90
            to_center = (V(CX, CY) - pk.pos).normalize()
            pk.vel = to_center * 9
            for m in touching:
                away = (m.pos - pk.pos)
                away = away.normalize() if away.length() > 0 else V(-m.side, 0)
                x0, x1, y0, y1 = m.bounds()
                new = m.pos + away * 40
                m.pos = V(max(x0, min(x1, new.x)), max(y0, min(y1, new.y)))
                m.vel = V(0, 0)

    # --- cizim
    def draw(self):
        c = self.canvas
        c.blit(self.table, (0, 0))

        if self.state != "goal":
            self.puck.draw(c)
        self.p1.draw(c)
        self.p2.draw(c)

        for pos, _, life, col, total in self.particles:
            t = life / total
            pygame.draw.circle(c, dim(col, t), (int(pos.x), int(pos.y)), 1 + int(3 * t))

        # HUD
        neon_text(c, str(self.score[0]), self.f_big, CYAN, (TX + 90, 45))
        neon_text(c, str(self.score[1]), self.f_big, MAGENTA, (TX + TW - 90, 45))
        neon_text(c, "NEON AIR HOCKEY", self.f_mid, WHITE, (CX, 42))
        mode_txt = (f"1 OYUNCU  -  CPU: {LEVEL_NAME[self.level]}" if self.mode == 1
                    else "2 OYUNCU  -  WASD  vs  OKLAR")
        neon_text(c, mode_txt, self.f_small, PURPLE, (CX, TY + TH + 32))
        neon_text(c, "TAB mod   1-2-3 zorluk   P duraklat   R yeniden   ESC cikis",
                  self.f_small, dim(PURPLE, 0.7), (CX, TY + TH + 58))

        if self.state == "goal":
            col = CYAN if self.last_scorer == 0 else MAGENTA
            neon_text(c, "GOL!", self.f_big, col, (CX, CY))
        if self.paused or self.state == "over":
            ov = pygame.Surface((W, H), pygame.SRCALPHA)
            ov.fill((0, 0, 0, 150))
            c.blit(ov, (0, 0))
            if self.paused:
                neon_text(c, "DURAKLATILDI", self.f_big, WHITE, (CX, CY))
            else:
                col = CYAN if self.winner == 0 else MAGENTA
                if self.mode == 1:
                    name = "SEN KAZANDIN!" if self.winner == 0 else "CPU KAZANDI"
                else:
                    name = "OYUNCU 1 KAZANDI" if self.winner == 0 else "OYUNCU 2 KAZANDI"
                neon_text(c, name, self.f_big, col, (CX, CY - 20))
                neon_text(c, "SPACE ile tekrar oyna", self.f_mid, WHITE, (CX, CY + 60))

        ox = random.uniform(-self.shake, self.shake) if self.shake > 0.5 else 0
        oy = random.uniform(-self.shake, self.shake) if self.shake > 0.5 else 0
        self.screen.fill((0, 0, 0))
        self.screen.blit(c, (ox, oy))
        pygame.display.flip()


# ----------------------------------------------------------------- ANA DONGU
def main():
    pygame.mixer.pre_init(44100, -16, 1, 512)
    pygame.init()
    pygame.display.set_caption("NEON AIR HOCKEY")
    init_sounds()
    clock = pygame.time.Clock()
    game = Game()
    pygame.mouse.set_visible(False)

    while True:
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
            if e.type == pygame.KEYDOWN:
                if e.key == pygame.K_ESCAPE:
                    pygame.quit()
                    sys.exit()
                elif e.key == pygame.K_p:
                    game.paused = not game.paused
                elif e.key == pygame.K_r:
                    game.new_match()
                elif e.key == pygame.K_TAB:
                    game.mode = 2 if game.mode == 1 else 1
                    game.new_match()
                elif e.key in (pygame.K_1, pygame.K_2, pygame.K_3):
                    game.level = {pygame.K_1: 1, pygame.K_2: 2, pygame.K_3: 3}[e.key]
                elif e.key == pygame.K_SPACE and game.state == "over":
                    game.new_match()
        game.update()
        game.draw()
        clock.tick(60)


if __name__ == "__main__":
    main()

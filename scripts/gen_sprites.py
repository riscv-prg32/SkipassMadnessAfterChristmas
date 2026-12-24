#!/usr/bin/env python3
"""Generate the 4-bit indexed sprite sheet used by Skipass Madness.

Skiers, snowboarders, bobs and the seated snowboarder.  All sprites are original and drawn procedurally here from a small rear-view
skeleton (the camera sits behind and above the skier).  The script writes
``sprites.h`` with packed 4 bpp pixel data in three levels of detail:

* 24x32 (near), 12x16 (middle distance) and 6x8 (far), all sharing the same
  palette layout, so the cartridge only swaps the palette per character.

Palette layout (indices into the per-character palette built in game.c):

  0 transparent   1 outline       2 jacket        3 jacket shade
  4 trousers      5 trousers lit  6 helmet        7 goggles strap
  8 skis/board    9 poles        10 gloves/boots 11 white trim
 12 helmet shade 13 snow puff

Run ``python3 scripts/gen_sprites.py --preview out.png`` to inspect the
frames enlarged.
"""
from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
W, H = 24, 32

T, OUT, JK, JKS, TR, TRL, HL, GS, SKI, POLE, DARK, WHITE, HLS, PUFF = range(14)

# Frame order is the ABI between this script and game.c (SPR_* constants).
# Skis, snowboard and bob keep the same order for the first ten poses, so
# game.c finds a pose of any vehicle by adding the vehicle's first frame.
FRAMES = [
    ("straight", dict(lean=0)),
    ("lean_l1", dict(lean=-1)),
    ("lean_l2", dict(lean=-2)),
    ("lean_r1", dict(lean=1)),
    ("lean_r2", dict(lean=2)),
    ("tuck", dict(lean=0, tuck=True)),
    ("tuck_l", dict(lean=-1, tuck=True)),
    ("tuck_r", dict(lean=1, tuck=True)),
    ("plough", dict(lean=0, plough=True)),
    ("air", dict(lean=0, air=True)),
    ("fallen", dict(fallen=True)),
    ("push", dict(lean=0, push=True)),
    ("side_r", dict(kind="side", side=1)),
    ("front", dict(kind="front")),
    ("side_l", dict(kind="side", side=-1)),
    ("brd_straight", dict(kind="board")),
    ("brd_l1", dict(kind="board", lean=-1)),
    ("brd_l2", dict(kind="board", lean=-2)),
    ("brd_r1", dict(kind="board", lean=1)),
    ("brd_r2", dict(kind="board", lean=2)),
    ("brd_tuck", dict(kind="board", tuck=True)),
    ("brd_tuck_l", dict(kind="board", lean=-1, tuck=True)),
    ("brd_tuck_r", dict(kind="board", lean=1, tuck=True)),
    ("brd_brake", dict(kind="board", brake=True)),
    ("brd_air", dict(kind="board", air=True)),
    ("brd_fallen", dict(kind="board", fallen=True)),
    ("brd_push", dict(kind="board", push=True)),
    ("brd_side_r", dict(kind="boardside", side=1)),
    ("brd_front", dict(kind="boardside", side=0)),
    ("brd_side_l", dict(kind="boardside", side=-1)),
    ("bob_straight", dict(kind="bob")),
    ("bob_l1", dict(kind="bob", lean=-1)),
    ("bob_l2", dict(kind="bob", lean=-2)),
    ("bob_r1", dict(kind="bob", lean=1)),
    ("bob_r2", dict(kind="bob", lean=2)),
    ("bob_tuck", dict(kind="bob", tuck=True)),
    ("bob_tuck_l", dict(kind="bob", lean=-1, tuck=True)),
    ("bob_tuck_r", dict(kind="bob", lean=1, tuck=True)),
    ("bob_brake", dict(kind="bob", brake=True)),
    ("bob_air", dict(kind="bob", air=True)),
    ("bob_fallen", dict(kind="bob", fallen=True)),
    ("bob_push", dict(kind="bob", push=True)),
    ("boarder", dict(boarder=True)),
]


def capsule(d: ImageDraw.ImageDraw, a, b, width, color):
    d.line([a, b], fill=color, width=width)
    r = (width - 1) / 2
    for (x, y) in (a, b):
        if width > 2:
            d.ellipse([x - r, y - r, x + r, y + r], fill=color)


def skier(lean=0, tuck=False, plough=False, air=False, fallen=False, push=False, boarder=False):
    img = Image.new("P", (W, H), T)
    d = ImageDraw.Draw(img)
    poles: list[tuple] = []
    if fallen:
        # Sprawled on the snow: crossed skis, body lying across, snow puff.
        d.ellipse([1, 22, 22, 31], fill=PUFF)
        d.polygon([(2, 27), (21, 22), (22, 24), (3, 29)], fill=SKI)
        d.polygon([(4, 21), (20, 28), (19, 30), (3, 23)], fill=SKI)
        d.polygon([(5, 19), (15, 17), (17, 23), (6, 25)], fill=JK)
        d.polygon([(6, 23), (16, 21), (17, 23), (7, 25)], fill=JKS)
        capsule(d, (15, 21), (21, 25), 3, TR)
        capsule(d, (14, 19), (20, 18), 3, TR)
        d.ellipse([1, 17, 7, 23], fill=HL)
        d.line([(1, 20), (7, 20)], fill=GS)
        poles = [((9, 16), (2, 13)), ((15, 25), (22, 30))]
        return finish(img, poles)
    if boarder:
        # A snowboarder sitting on the piste, board across the slope.
        d.polygon([(1, 28), (23, 28), (23, 31), (1, 31)], fill=SKI)
        capsule(d, (7, 27), (10, 21), 4, TR)
        capsule(d, (17, 27), (14, 21), 4, TR)
        d.polygon([(7, 13), (17, 13), (18, 24), (6, 24)], fill=JK)
        d.polygon([(7, 20), (17, 20), (18, 24), (6, 24)], fill=JKS)
        capsule(d, (7, 15), (4, 23), 3, JK)
        capsule(d, (17, 15), (20, 23), 3, JK)
        d.ellipse([8, 5, 16, 13], fill=HL)
        d.line([(8, 9), (16, 9)], fill=GS)
        d.point([(4, 24), (20, 24)], fill=DARK)
        return finish(img, [])

    cx = 12
    ground = 31
    knee_drop = 0
    if tuck:
        knee_drop = 6
    if air:
        ground = 28
    # Ski stance: skis go to the outside of the turn, body to the inside.
    foot_shift = -lean * 1.3
    body_shift = lean * 1.4
    head_shift = lean * 3.0
    gap = 3 if not plough else 5
    lx, rx = cx - gap + foot_shift, cx + gap + foot_shift
    tilt = lean * 0.8
    # Skis: tails toward the camera, tips running up into the distance.
    for fx, side in ((lx, -1), (rx, 1)):
        if plough:
            tail, tip = fx + side * 3, fx - side * 1
        else:
            tail, tip = fx + tilt, fx + tilt * 0.5
        if air:
            d.polygon([(tail - 2, ground), (tail + 2, ground), (tip + 1, ground - 6), (tip - 1, ground - 6)], fill=SKI)
        else:
            d.polygon([(tail - 1.5, ground), (tail + 1.5, ground), (tip + 1, ground - 10), (tip - 1, ground - 10)], fill=SKI)
    boot_y = ground - 6
    hip_y = 17 + knee_drop
    hip_x = cx + body_shift
    sh_y = (9 if not tuck else 17) + (1 if air else 0)
    sh_x = cx + head_shift * 0.75
    # Legs (boot -> knee -> hip); knees press inward in the snowplough.
    for fx, side in ((lx, -1), (rx, 1)):
        kx = fx + (side * -1.5 if plough else lean * 0.6) + (side * 1 if tuck else 0)
        ky = boot_y - 5 + (2 if tuck else 0) - (1 if air else 0)
        capsule(d, (fx, boot_y), (kx, ky), 4, TR)
        capsule(d, (kx, ky), (hip_x + side * 2.5, hip_y), 5, TR)
        d.line([(kx + side, ky - 1), (kx + side, ky + 2)], fill=TRL)
        d.rectangle([fx - 2, boot_y - 1, fx + 1, boot_y + 1], fill=DARK)
    # Torso.
    if tuck:
        d.polygon([(hip_x - 6, hip_y - 1), (hip_x + 6, hip_y - 1), (sh_x + 7, sh_y - 5), (sh_x - 7, sh_y - 5)], fill=JK)
        d.polygon([(hip_x - 6, hip_y - 1), (hip_x + 6, hip_y - 1), (hip_x + 6, hip_y - 3), (hip_x - 6, hip_y - 3)], fill=JKS)
        d.line([(sh_x - 5, sh_y - 3), (sh_x + 5, sh_y - 3)], fill=WHITE)
    else:
        d.polygon([(hip_x - 4, hip_y), (hip_x + 4, hip_y), (sh_x + 5, sh_y + 1), (sh_x - 5, sh_y + 1)], fill=JK)
        d.polygon([(hip_x - 4, hip_y), (hip_x + 4, hip_y), (hip_x + 4, hip_y - 2), (hip_x - 4, hip_y - 2)], fill=JKS)
        d.line([(sh_x - 4, sh_y + 4), (sh_x + 4, sh_y + 4)], fill=WHITE)
        d.line([(hip_x, hip_y - 4), (sh_x, sh_y + 2)], fill=JKS)
    # Head: helmet with goggles strap, seen from behind.
    hx = cx + head_shift
    hy = sh_y - 7 if not tuck else sh_y - 9
    hy += 1
    d.ellipse([hx - 3, hy, hx + 3, hy + 6], fill=HL)
    d.line([(hx - 2, hy + 5), (hx + 2, hy + 5)], fill=HLS)
    d.line([(hx - 3, hy + 3), (hx + 3, hy + 3)], fill=GS)
    # Arms and poles.
    for side in (-1, 1):
        sx = sh_x + side * 4
        if tuck:
            hand = (sx + side * 1, sh_y + 1)
            capsule(d, (sx, sh_y - 3), hand, 3, JK)
            poles.append((hand, (hand[0] + side * 5, hand[1] - 5)))
        elif push:
            hand = (sx + side * 3, sh_y + 9)
            capsule(d, (sx, sh_y + 2), hand, 3, JK)
            poles.append((hand, (hand[0] + side * 1, ground)))
        elif air:
            hand = (sx + side * 5, sh_y + 3)
            capsule(d, (sx, sh_y + 2), hand, 3, JK)
            poles.append((hand, (hand[0] + side * 3, hand[1] + 9)))
        else:
            reach = 2 + (1 if side * lean > 0 else 0)
            hand = (sx + side * reach, sh_y + 8)
            capsule(d, (sx, sh_y + 2), hand, 3, JK)
            poles.append((hand, (hand[0] + side * 3, ground - 2 - (2 if side * lean > 0 else 0))))
    return finish(img, poles)


def helmet(d, hx, hy, look=0):
    """Helmet seen from behind (look 0), in profile (+-1) or from the front (2)."""
    d.ellipse([hx - 3, hy, hx + 3, hy + 6], fill=HL)
    if look == 0:
        d.line([(hx - 2, hy + 5), (hx + 2, hy + 5)], fill=HLS)
        d.line([(hx - 3, hy + 3), (hx + 3, hy + 3)], fill=GS)
    elif look == 2:
        d.rectangle([hx - 2, hy + 2, hx + 2, hy + 4], fill=DARK)
        d.line([(hx - 2, hy + 2), (hx + 2, hy + 2)], fill=GS)
        d.line([(hx - 1, hy + 5), (hx + 1, hy + 5)], fill=WHITE)
    else:
        d.line([(hx - 2 * look, hy + 3), (hx + look, hy + 3)], fill=GS)
        d.rectangle([min(hx + look * 2, hx + look * 3), hy + 2, max(hx + look * 2, hx + look * 3), hy + 4], fill=DARK)


def board(lean=0, tuck=False, brake=False, air=False, fallen=False, push=False):
    """Snowboarder from behind, regular stance: left foot in front, chest to
    the right. Right is the toe edge (hips over the snow in front of the
    board), left the heel edge (sitting back)."""
    img = Image.new("P", (W, H), T)
    d = ImageDraw.Draw(img)
    if fallen:
        d.ellipse([0, 21, 23, 31], fill=PUFF)
        d.polygon([(12, 14), (15, 13), (21, 27), (18, 29)], fill=SKI)
        d.polygon([(4, 20), (13, 18), (15, 24), (5, 26)], fill=JK)
        d.polygon([(5, 24), (14, 22), (15, 24), (5, 26)], fill=JKS)
        capsule(d, (13, 21), (18, 19), 3, TR)
        capsule(d, (13, 23), (19, 25), 3, TR)
        d.ellipse([0, 18, 6, 24], fill=HL)
        d.line([(0, 21), (6, 21)], fill=GS)
        capsule(d, (7, 19), (4, 14), 3, JK)
        return finish(img, [])
    cx, ground = 12, 31
    if air:
        ground = 28
    if brake:   # heel-side slip: the board across the slope, leaning back
        d.polygon([(1, 29), (22, 27), (23, 29), (2, 31)], fill=SKI)
        capsule(d, (7, 27), (10, 21), 4, TR)
        capsule(d, (17, 26), (13, 21), 4, TR)
        d.polygon([(7, 11), (16, 11), (16, 21), (8, 21)], fill=JK)
        d.polygon([(8, 19), (16, 19), (16, 21), (8, 21)], fill=JKS)
        d.line([(8, 14), (15, 14)], fill=WHITE)
        capsule(d, (7, 12), (2, 17), 3, JK)
        capsule(d, (16, 12), (21, 16), 3, JK)
        helmet(d, 11, 4)
        return finish(img, [])
    tilt = lean * 1.6
    foot = -lean * 1.2
    # Board: tail near the camera, nose up the picture; tilted on its edge.
    bx = cx + foot
    d.polygon([(bx - 3 - tilt * .3, ground), (bx + 4 - tilt * .3, ground), (bx + 5 - tilt * .2, ground - 3), (bx + 4 + tilt, ground - 13), (bx - 3 + tilt, ground - 13), (bx - 4 - tilt * .2, ground - 3)], fill=SKI)
    d.line([(bx - 1 - tilt * .3, ground - 1), (bx + 2 - tilt * .3, ground - 1)], fill=JK)
    drop = 5 if tuck else (4 if air else 0)
    hip = (cx + lean * 1.3 - (1 if lean < 0 else 0), 16 + drop)
    sh = (cx + lean * 2.4, 8 + drop + abs(lean) * .7)
    if push:    # back foot out of the binding, skating
        capsule(d, (bx, ground - 8), (hip[0] - 1, hip[1]), 4, TR)
        capsule(d, (cx + 7, ground - 2), (hip[0] + 2, hip[1]), 4, TR)
        d.rectangle([cx + 6, ground - 3, cx + 9, ground - 1], fill=DARK)
    else:
        knee = 2.5 if lean >= 0 else 1.2
        capsule(d, (bx - 1, ground - 10), (hip[0] - 1, hip[1]), 3, TR)
        capsule(d, (bx + 1, ground - 6), (hip[0] + knee, (ground - 6 + hip[1]) / 2 + 1), 4, TR)
        capsule(d, (hip[0] + knee, (ground - 6 + hip[1]) / 2 + 1), hip, 4, TR)
        d.line([(hip[0] + knee + 1, (ground - 6 + hip[1]) / 2), (hip[0] + knee + 1, (ground - 6 + hip[1]) / 2 + 2)], fill=TRL)
        d.rectangle([bx - 2, ground - 7, bx + 2, ground - 5], fill=DARK)
    # Torso side-on, chest toward the toe edge.
    d.polygon([(hip[0] - 3, hip[1]), (hip[0] + 3, hip[1]), (sh[0] + 4, sh[1]), (sh[0] - 4, sh[1])], fill=JK)
    d.polygon([(hip[0] - 3, hip[1]), (hip[0] - 1, hip[1]), (sh[0] - 1, sh[1]), (sh[0] - 4, sh[1])], fill=JKS)
    d.line([(sh[0], sh[1] + 3), (sh[0] + 3, sh[1] + 3)], fill=WHITE)
    # Arms balance over nose and tail; one grabs the board in the air.
    if air:
        capsule(d, (sh[0] + 3, sh[1] + 1), (bx + 4, ground - 6), 3, JKS)
        capsule(d, (sh[0] - 3, sh[1] + 1), (sh[0] - 9, sh[1] - 4), 3, JK)
    else:
        capsule(d, (sh[0] - 3, sh[1] + 2), (sh[0] - 7, sh[1] + 5 - lean * 1.5), 3, JK)
        capsule(d, (sh[0] + 3, sh[1] + 2), (sh[0] + 7, sh[1] + 5 + lean * 1.5), 3, JK)
        d.point([(sh[0] - 8, sh[1] + 6 - lean * 1.5), (sh[0] + 8, sh[1] + 6 + lean * 1.5)], fill=DARK)
    helmet(d, round(sh[0] + lean * .5), round(sh[1]) - 7, 0)
    d.line([(round(sh[0] + lean * .5) + 3, round(sh[1]) - 5), (round(sh[0] + lean * .5) + 3, round(sh[1]) - 3)], fill=DARK)
    return finish(img, [])


def turned(side, on_board=False):
    """A rider turned in the air: side 1 heads right, -1 left, 0 faces us."""
    img = Image.new("P", (W, H), T)
    d = ImageDraw.Draw(img)
    if side:
        x = [(1, 28), (22, 28), (23, 26), (22, 30), (1, 30)] if side > 0 else [(22, 28), (1, 28), (0, 26), (1, 30), (22, 30)]
        d.polygon(x, fill=SKI)
    elif on_board:
        d.polygon([(9, 31), (14, 31), (13, 18), (10, 18)], fill=SKI)
    else:
        d.polygon([(7, 31), (10, 31), (10, 22), (8, 22)], fill=SKI)
        d.polygon([(13, 31), (16, 31), (15, 22), (13, 22)], fill=SKI)
    spread = 5 if on_board and side else (2 if side else 3)
    capsule(d, (12 - spread, 26), (11, 18), 4, TR)
    capsule(d, (12 + spread, 26), (13, 18), 4, TR)
    d.polygon([(8, 9), (16, 9), (15, 19), (9, 19)], fill=JK)
    d.polygon([(9, 17), (15, 17), (15, 19), (9, 19)], fill=JKS)
    d.line([(12, 10), (12, 17)], fill=WHITE if not side else JKS)
    capsule(d, (8, 11), (3, 13), 3, JK)
    capsule(d, (16, 11), (21, 13), 3, JK)
    helmet(d, 12, 2, side if side else 2)
    return finish(img, [] if on_board else [((3, 13), (0, 21)), ((21, 13), (23, 21))])


def bob(lean=0, tuck=False, brake=False, air=False, fallen=False, push=False):
    """Two-seat steerable snow bob from behind: hull on two runners, the
    adult with the brake levers at the back, the child in front."""
    img = Image.new("P", (W, H), T)
    d = ImageDraw.Draw(img)
    if fallen:      # overturned, runners up
        d.ellipse([0, 20, 23, 31], fill=PUFF)
        d.polygon([(3, 21), (18, 19), (20, 26), (5, 28)], fill=SKI)
        d.line([(3, 20), (18, 18)], fill=DARK)
        d.line([(5, 24), (19, 22)], fill=POLE)
        d.polygon([(12, 25), (20, 25), (20, 30), (11, 30)], fill=JK)
        d.ellipse([17, 24, 23, 30], fill=HL)
        d.ellipse([1, 25, 6, 30], fill=GS)
        return finish(img, [])
    ground = 29 if air else 31
    if push:        # the adult runs behind, hands on the hull
        d.polygon([(5, 17), (18, 17), (17, 23), (6, 23)], fill=SKI)
        d.rectangle([6, 23, 7, 24], fill=DARK)
        d.rectangle([16, 23, 17, 24], fill=DARK)
        helmet(d, 12, 9)
        capsule(d, (10, 29), (11, 23), 4, TR)
        capsule(d, (15, 26), (13, 22), 4, TR)
        d.rectangle([8, 29, 11, 31], fill=DARK)
        d.polygon([(8, 14), (16, 14), (15, 23), (9, 23)], fill=JK)
        d.line([(9, 17), (15, 17)], fill=WHITE)
        capsule(d, (8, 15), (6, 18), 3, JK)
        capsule(d, (16, 15), (18, 18), 3, JK)
        helmet(d, 12, 7)
        return finish(img, [])
    t = lean * .9
    # Runners, hull and its back panel; the hull rolls a little in the turn.
    d.line([(4, ground), (4, ground - 3)], fill=DARK, width=2)
    d.line([(19, ground), (19, ground - 3)], fill=DARK, width=2)
    d.polygon([(4, ground - 2 + t * .4), (19, ground - 2 - t * .4), (21, ground - 9 - t), (2, ground - 9 + t)], fill=SKI)
    d.polygon([(6, ground - 3), (17, ground - 3), (18, ground - 6 - t * .5), (5, ground - 6 + t * .5)], fill=JKS)
    d.line([(6, ground - 4), (17, ground - 4)], fill=WHITE)
    sx = 12 + lean * 1.8
    sy = ground - (13 if tuck else 17)
    if not tuck:    # the child's helmet, just beyond the adult's shoulder
        d.ellipse([sx + 2 - 2, sy - 5, sx + 2 + 4, sy + 1], fill=GS)
    d.polygon([(8 + lean * .5, ground - 7), (16 + lean * .5, ground - 7), (sx + 5, sy + 1), (sx - 5, sy + 1)], fill=JK)
    d.line([(sx - 4, sy + 4), (sx + 4, sy + 4)], fill=WHITE)
    for side in (-1, 1):    # hands on the levers; hauling them up when braking
        hand = (12 + side * 9, ground - (13 if brake else 9))
        capsule(d, (sx + side * 5, sy + 2), hand, 3, JK)
        d.line([hand, (12 + side * 9, ground - 5)], fill=POLE)
    helmet(d, round(sx) - (0 if tuck else 1), round(sy) - 6)
    if brake:       # the claws throw snow
        for x, y in ((0, 30), (1, 28), (2, 31), (23, 30), (22, 28), (21, 31), (1, 26), (22, 26)):
            d.point([(x, y)], fill=PUFF)
    return finish(img, [])


def make(kind="ski", **kw):
    if kind == "board":
        return board(**kw)
    if kind == "bob":
        return bob(**kw)
    if kind == "side":
        return turned(kw["side"])
    if kind == "front":
        return turned(0)
    if kind == "boardside":
        return turned(kw["side"], on_board=True)
    return skier(**kw)


def finish(img: Image.Image, poles) -> Image.Image:
    px = img.load()
    body = [[px[x, y] for x in range(W)] for y in range(H)]
    for y in range(H):
        for x in range(W):
            if body[y][x] != T:
                continue
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = x + dx, y + dy
                if 0 <= nx < W and 0 <= ny < H and body[ny][nx] not in (T, PUFF, OUT):
                    px[x, y] = OUT
                    break
    d = ImageDraw.Draw(img)
    for a, b in poles:
        d.line([a, b], fill=POLE)
        d.point([b], fill=DARK)
        d.point([a], fill=DARK)
    return img


def downsample(img: Image.Image, w: int, h: int) -> Image.Image:
    """Majority-vote downsampling keeps outlines and small colour accents."""
    src = img.load()
    out = Image.new("P", (w, h), T)
    dst = out.load()
    fx, fy = W // w, H // h
    for y in range(h):
        for x in range(w):
            counts: dict[int, int] = {}
            for yy in range(fy):
                for xx in range(fx):
                    c = src[x * fx + xx, y * fy + yy]
                    counts[c] = counts.get(c, 0) + (1 if c in (T, OUT) else 2)
            best = max(counts.items(), key=lambda kv: kv[1])[0]
            dst[x, y] = best
    return out


def pack(img: Image.Image) -> list[int]:
    px = img.load()
    w, h = img.size
    data = []
    for y in range(h):
        for x in range(0, w, 2):
            data.append((px[x, y] << 4) | px[x + 1, y])
    return data


PREVIEW_PAL = [
    (0, 120, 140), (0, 0, 0), (200, 20, 30), (120, 0, 10), (20, 30, 90), (60, 80, 180), (240, 240, 240),
    (255, 160, 0), (255, 220, 0), (160, 160, 160), (40, 40, 40), (255, 255, 255), (170, 170, 190),
    (230, 240, 255),
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=ROOT / "sprites.h")
    ap.add_argument("--preview", type=Path)
    args = ap.parse_args()
    frames = [make(**kw) for _, kw in FRAMES]
    lods = [(24, 32, frames), (12, 16, [downsample(f, 12, 16) for f in frames]),
            (6, 8, [downsample(f, 6, 8) for f in frames])]
    lines = ["/* Generated by scripts/gen_sprites.py -- do not edit. */",
             "#ifndef SKIPASS_SPRITES_H", "#define SKIPASS_SPRITES_H", "#include <stdint.h>",
             f"#define SPR_FRAMES {len(frames)}"]
    for i, (name, _) in enumerate(FRAMES):
        lines.append(f"#define SPR_{name.upper()} {i}")
    for w, h, imgs in lods:
        data = [b for im in imgs for b in pack(im)]
        lines.append(f"static const uint8_t spr_{w}x{h}[{len(data)}] = {{")
        for i in range(0, len(data), 24):
            lines.append("  " + ",".join(f"0x{b:02x}" for b in data[i:i + 24]) + ",")
        lines.append("};")
    lines.append("#endif")
    args.out.write_text("\n".join(lines) + "\n")
    print(f"wrote {args.out} ({len(frames)} frames x 3 LODs)")
    if args.preview:
        scale, cols = 3, 15
        rows = (len(frames) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * (W + 2) * scale, rows * (H + 16 + 8 + 6) * scale), (0, 90, 110))
        flat = [c for rgb in PREVIEW_PAL for c in rgb] + [0] * (768 - 3 * len(PREVIEW_PAL))
        y = 0
        for w, h, imgs in lods:
            for i, im in enumerate(imgs):
                im = im.copy()
                im.putpalette(flat)
                sheet.paste(im.convert("RGB").resize((w * scale, h * scale), Image.NEAREST),
                            (i % cols * (W + 2) * scale, (y + i // cols * (H + 16 + 8 + 6)) * scale))
            y += h + 2
        sheet.save(args.preview)


if __name__ == "__main__":
    main()

"""Generates the recipe badge icons in GUI/assets/icons.

Each category has 3 levels drawn with the same design; a higher level is a fuller version:
  time_1..3        clock, one third / two thirds / fully filled
  steps_1..3       staircase, 1 / 2 / 3 steps filled
  equipment_1..3   1 pot / pot and pan / pot, pan and saucepan
  spice_1..3       1 / 2 / 3 chillies
  difficulty_1..3  chef hat with 1 / 2 / 3 gold stars
  prep             moon and stars: needs overnight or 3h+ advance prep
  agar_agar        spoon sprinkling with "≈": some amounts can be eyeballed

Run from the project folder:  python tools/make_recipe_icons.py
"""
import math
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "GUI" / "assets" / "icons"

TIME = ("#2B7A9E", "#9ED6EC")          # outline, fill
STEPS = ("#6D4FB8", "#E6DDF7")         # filled step, empty step
POT = ("#B4652A", "#8A4A1C")           # body, lid/handles
PAN = ("#4B5563", "#6B7280")           # outer, inner
CHILLI = ("#E2412D", "#2F9E44", "#FF8A73")   # body, stem, highlight
HAT = ("#FFFFFF", "#3F4A5A")           # hat fill, outline
STAR = ("#F2A516", "#E9E2CF")          # filled, empty
PREP = ("#5B5BD6", "#F2B705")          # moon, stars
AGAR = ("#0E8C7E", "#F08A24")          # spoon, sprinkles


def svg(body):
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" '
            'width="32" height="32">\n' + body + "\n</svg>\n")


# ---------- time: clock with a pie that fills up ----------
def clock(level):
    cx, cy, r = 16, 16, 12
    if level == 3:
        pie = f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{TIME[1]}"/>'
    else:
        angle = math.radians(120 * level)
        x, y = cx + r * math.sin(angle), cy - r * math.cos(angle)
        large = 1 if level == 2 else 0
        pie = (f'<path d="M{cx} {cy} L{cx} {cy - r} A{r} {r} 0 {large} 1 {x:.2f} {y:.2f} Z" '
               f'fill="{TIME[1]}"/>')
    return svg(
        f'{pie}\n<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{TIME[0]}" '
        f'stroke-width="2.4"/>\n'
        f'<path d="M16 9 V16 L21 19" fill="none" stroke="{TIME[0]}" stroke-width="2.4" '
        f'stroke-linecap="round" stroke-linejoin="round"/>\n'
        f'<circle cx="16" cy="16" r="1.6" fill="{TIME[0]}"/>')


# ---------- steps: a 3-step staircase, the first `level` steps filled ----------
def stairs(level):
    parts = []
    for i in range(3):
        height = 7 * (i + 1)
        colour = STEPS[0] if i < level else STEPS[1]
        parts.append(f'<rect x="{4 + 8 * i}" y="{28 - height}" width="8" height="{height}" '
                     f'rx="1.2" fill="{colour}"/>')
    # a tiny flag on the top step being reached
    top = 4 + 8 * (level - 1)
    flag_y = 28 - 7 * level
    parts.append(f'<path d="M{top + 4} {flag_y} V{flag_y - 6}" stroke="{STEPS[0]}" '
                 f'stroke-width="1.6" stroke-linecap="round"/>')
    parts.append(f'<path d="M{top + 4} {flag_y - 6} L{top + 8.5} {flag_y - 4.5} '
                 f'L{top + 4} {flag_y - 3} Z" fill="{CHILLI[0]}"/>')
    return svg("\n".join(parts))


# ---------- equipment: pots and pans ----------
def pot(x, y, s=1.0):
    return (f'<g transform="translate({x} {y}) scale({s})">'
            f'<rect x="5.5" y="-2.2" width="5" height="2.4" rx="1.2" fill="{POT[1]}"/>'
            f'<rect x="0" y="0" width="16" height="2.6" rx="1.3" fill="{POT[1]}"/>'
            f'<path d="M1.5 3.4 H14.5 V10.5 A3.5 3.5 0 0 1 11 14 H5 A3.5 3.5 0 0 1 1.5 10.5 Z" '
            f'fill="{POT[0]}"/>'
            f'<rect x="-1.8" y="5" width="3.6" height="2.4" rx="1.2" fill="{POT[1]}"/>'
            f'<rect x="14.2" y="5" width="3.6" height="2.4" rx="1.2" fill="{POT[1]}"/>'
            f'<rect x="3.5" y="6" width="9" height="1.4" rx="0.7" fill="#FFFFFF" opacity="0.35"/>'
            f'</g>')


def pan(x, y, s=1.0):
    return (f'<g transform="translate({x} {y}) scale({s})">'
            f'<rect x="10" y="5.6" width="12" height="2.8" rx="1.4" fill="{PAN[0]}"/>'
            f'<circle cx="7" cy="7" r="7" fill="{PAN[0]}"/>'
            f'<circle cx="7" cy="7" r="5" fill="{PAN[1]}"/>'
            f'</g>')


def saucepan(x, y, s=1.0):
    return (f'<g transform="translate({x} {y}) scale({s})">'
            f'<rect x="10" y="2" width="9" height="2.6" rx="1.3" fill="{POT[1]}"/>'
            f'<path d="M0 0.5 H11 V7.5 A3 3 0 0 1 8 10.5 H3 A3 3 0 0 1 0 7.5 Z" fill="{POT[0]}"/>'
            f'<rect x="-0.8" y="-0.6" width="12.6" height="2" rx="1" fill="{POT[1]}"/>'
            f'</g>')


def equipment(level):
    if level == 1:
        return svg(pot(7, 11.5, 1.1))
    if level == 2:
        return svg(pan(1.5, 3, 0.95) + pot(12, 15, 0.95))
    return svg(pan(4, 0.5, 0.8) + pot(2.2, 15, 0.8) + saucepan(18.5, 17.5, 0.72))


# ---------- spice: number of chillies ----------
def chilli(x, y, rotate, s=1.0):
    return (f'<g transform="translate({x} {y}) rotate({rotate}) scale({s})">'
            f'<path d="M4 4 C8.5 4 9.6 8.5 9 13.5 C8.4 18.5 5 23.5 0.8 25.4 '
            f'C-0.4 25.9 -0.9 24.6 0.1 23.6 C3 20.3 2.6 15.2 1.4 11.2 C0.5 7.8 0.6 4 4 4 Z" '
            f'fill="{CHILLI[0]}"/>'
            f'<path d="M3.2 8 C2.8 11 3.6 14 3.6 17" fill="none" stroke="{CHILLI[2]}" '
            f'stroke-width="1.1" stroke-linecap="round"/>'
            f'<ellipse cx="4.6" cy="4.4" rx="3.6" ry="1.8" fill="{CHILLI[1]}"/>'
            f'<path d="M4.8 3.6 C5 1.8 6 0.6 7.6 0" fill="none" stroke="{CHILLI[1]}" '
            f'stroke-width="1.6" stroke-linecap="round"/>'
            f'</g>')


def spice(level):
    if level == 1:
        return svg(chilli(11.5, 2.5, -8, 1.05))
    if level == 2:
        return svg(chilli(4, 4, -14, 0.95) + chilli(17, 2.5, 6, 0.95))
    return svg(chilli(1, 6, -22, 0.85) + chilli(11.5, 2, 0, 0.85) + chilli(22, 4.5, 18, 0.85))


# ---------- difficulty: chef hat with 1-3 gold stars ----------
def star(cx, cy, r, colour):
    points = []
    for i in range(10):
        radius = r if i % 2 == 0 else r * 0.45
        angle = math.radians(-90 + 36 * i)
        points.append(f"{cx + radius * math.cos(angle):.2f},{cy + radius * math.sin(angle):.2f}")
    return f'<polygon points="{" ".join(points)}" fill="{colour}"/>'


def difficulty(level):
    hat = (f'<path d="M9 18 V13.2 A5 5 0 0 1 8.6 4.6 A6 6 0 0 1 19.4 3.4 A5 5 0 0 1 23 13.2 '
           f'V18 Z" fill="{HAT[0]}" stroke="{HAT[1]}" stroke-width="1.8" stroke-linejoin="round"/>'
           f'<rect x="9" y="17.4" width="14" height="3.4" rx="1" fill="{HAT[0]}" '
           f'stroke="{HAT[1]}" stroke-width="1.8"/>')
    stars = "".join(star(8 + 8 * i, 26.6, 3.8, STAR[0] if i < level else STAR[1])
                    for i in range(3))
    return svg(hat + stars)


# ---------- prep: moon and stars (overnight / 3h+ ahead) ----------
def prep():
    return svg(
        f'<path d="M20 4.5 A11.5 11.5 0 1 0 27.5 22 A9.5 9.5 0 1 1 20 4.5 Z" fill="{PREP[0]}"/>'
        + star(24.5, 7.5, 3.4, PREP[1]) + star(28, 14.5, 2, PREP[1]))


# ---------- agar-agar: spoon sprinkling, with "≈" (no need to measure exactly) ----------
def agar_agar():
    wave = (f'fill="none" stroke="{AGAR[0]}" stroke-width="2" stroke-linecap="round"')
    return svg(
        f'<path d="M3.5 5.5 L13.5 12.5" stroke="{AGAR[0]}" stroke-width="3" '
        f'stroke-linecap="round"/>'
        f'<ellipse cx="18" cy="15.5" rx="7" ry="4.6" transform="rotate(35 18 15.5)" '
        f'fill="{AGAR[0]}"/>'
        f'<ellipse cx="17" cy="14.5" rx="3.6" ry="1.6" transform="rotate(35 17 14.5)" '
        f'fill="#FFFFFF" opacity="0.35"/>'
        f'<circle cx="21" cy="24" r="1.7" fill="{AGAR[1]}"/>'
        f'<circle cx="16" cy="26.5" r="1.5" fill="{AGAR[1]}"/>'
        f'<circle cx="23.5" cy="29" r="1.4" fill="{AGAR[1]}"/>'
        f'<path d="M21 5 q2 -2 4 0 t4 0" {wave}/>'
        f'<path d="M21 9.5 q2 -2 4 0 t4 0" {wave}/>')


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    files = {"prep.svg": prep(), "agar_agar.svg": agar_agar()}
    for level in (1, 2, 3):
        files[f"time_{level}.svg"] = clock(level)
        files[f"steps_{level}.svg"] = stairs(level)
        files[f"equipment_{level}.svg"] = equipment(level)
        files[f"spice_{level}.svg"] = spice(level)
        files[f"difficulty_{level}.svg"] = difficulty(level)
    for name, text in files.items():
        (OUT / name).write_text(text, encoding="utf-8")
    print(f"Wrote {len(files)} icons to {OUT}")


if __name__ == "__main__":
    main()

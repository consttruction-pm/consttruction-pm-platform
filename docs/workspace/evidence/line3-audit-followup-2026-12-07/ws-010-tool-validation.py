"""WS-010 independent validation (2 of 3): the contrast arithmetic, twice.

The tool under test is `apps/web/src/workspace-contrast.ts`. Its output is only evidence
if something outside it agrees, so this file re-implements WCAG 2.1 1.4.3 from the
published definition alone -- no shared code, nothing read from the TypeScript -- and
prints the same numbers three ways: the published golden vectors, the pairs the WS-010
fixes were chosen for, and the alpha composites the live engine was seen to paint.

    py -3 docs/workspace/evidence/line3-audit-followup-2026-12-07/ws-010-tool-validation.py

The reference values in GOLDEN are the ones WebAIM's contrast checker publishes for those
exact pairs, so a drift in the luminance curve fails here before it can fail a skin.
"""

def linear(channel: float) -> float:
    value = channel / 255.0
    return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4


def luminance(rgb) -> float:
    red, green, blue = (linear(channel) for channel in rgb)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def ratio(first, second) -> float:
    high, low = max(luminance(first), luminance(second)), min(luminance(first), luminance(second))
    return (high + 0.05) / (low + 0.05)


def over(top, alpha, bottom):
    return tuple(top[i] * alpha + bottom[i] * (1 - alpha) for i in range(3))


def hx(text):
    digits = text.lstrip("#")
    if len(digits) == 3:
        digits = "".join(char * 2 for char in digits)
    return tuple(int(digits[i:i + 2], 16) for i in (0, 2, 4))


def show(value, label, published=None):
    verdict = "AA pass" if value >= 4.5 else "AA FAIL"
    tail = f"  (published {published}:1, delta {abs(value - published):.2f})" if published is not None else ""
    print(f"{value:7.2f}:1  {verdict}  {label}{tail}")


GOLDEN = [
    ("black on white", "#000000", "#ffffff", 21.0),
    ("#767676 on white", "#767676", "#ffffff", 4.54),
    ("#949494 on white", "#949494", "#ffffff", 3.03),
    ("white on blue", "#ffffff", "#0000ff", 8.59),
    ("yellow on blue", "#ffff00", "#0000ff", 8.00),
    ("#777777 on #bbbbbb", "#777777", "#bbbbbb", 2.33),
]
print("================ published WCAG reference vectors ================")
for label, foreground, background, published in GOLDEN:
    show(ratio(hx(foreground), hx(background)), label, published)

PAIRS = [
    ("graphite filter band #57431f with skin ink #edf4fb", "#edf4fb", "#57431f"),
    ("graphite filter + selected #8a6a24 with #f8fdff", "#f8fdff", "#8a6a24"),
    ("midnight filter band #55431f with #eaf4ff", "#eaf4ff", "#55431f"),
    ("midnight filter + selected #8d6c26 with #f8fcff", "#f8fcff", "#8d6c26"),
    ("classic filter band #fff3c4 with #0e2a46", "#0e2a46", "#fff3c4"),
    ("classic filter + selected #ffe58f with #0e2a46", "#0e2a46", "#ffe58f"),
    ("pre-fix defect: graphite skin ink #edf4fb on the white table paper", "#edf4fb", "#ffffff"),
    ("pre-fix defect: classic white selection ink on the amber band", "#ffffff", "#fff3c4"),
    ("graphite selected row: table ink on the doubled skin tint over the table paper", "#000000", "#b9e9f0"),
]
print("\n================ the pairs the WS-010 fixes were chosen for ================")
for label, foreground, background in PAIRS:
    show(ratio(hx(foreground), hx(background)), label)

print("\n================ alpha compositing, the rule the probe and the engine share ================")
tint = (76, 200, 216)
white = (255, 255, 255)
surface = (26, 39, 54)
once = over(tint, 0.22, white)
twice = over(tint, 0.22, once)
wrong = over(tint, 0.22, surface)


def flat(color):
    return "#" + "".join(f"{round(channel):02x}" for channel in color)


print(f"rgba(76,200,216,.22) over the table paper #ffffff -> {flat(once)}")
print(f"the same tint again (.cp-p6 tr.is-selected under the cell rule) -> {flat(twice)} "
      f"= the {flat((185, 233, 240))} the live engine measured on graphite")
show(ratio((0, 0, 0), twice), "table ink on that doubled band")
show(ratio((0, 0, 0), wrong),
     "the same tint assumed over the dark skin surface #1a2736 -- rejected by the engine, "
     "because the table owns its paper")

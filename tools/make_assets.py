from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
ASSETS.mkdir(exist_ok=True)

# Crisp white check mark used by QCheckBox indicators.
size = 64
image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
draw = ImageDraw.Draw(image)
draw.line([(14, 34), (27, 47), (51, 18)], fill=(255, 255, 255, 255), width=9, joint="curve")
image.resize((14, 14), Image.LANCZOS).save(ASSETS / "check.png")

# Application icon: warm rounded tile with two linked nodes.
icon_size = 256
icon = Image.new("RGBA", (icon_size, icon_size), (0, 0, 0, 0))
draw = ImageDraw.Draw(icon)
for y in range(icon_size):
    t = y / max(1, icon_size - 1)
    color = (
        int(255 + (242 - 255) * t),
        int(155 + (95 - 155) * t),
        int(114 + (75 - 114) * t),
        255,
    )
    draw.line([(0, y), (icon_size, y)], fill=color)
mask = Image.new("L", (icon_size, icon_size), 0)
ImageDraw.Draw(mask).rounded_rectangle([0, 0, icon_size - 1, icon_size - 1], radius=58, fill=255)
rounded = Image.new("RGBA", (icon_size, icon_size), (0, 0, 0, 0))
rounded.paste(icon, (0, 0), mask)
draw = ImageDraw.Draw(rounded)
draw.ellipse([62, 68, 112, 118], outline=(255, 255, 255, 255), width=9)
draw.ellipse([144, 138, 194, 188], outline=(255, 255, 255, 255), width=9)
draw.line([(106, 106), (150, 150)], fill=(255, 255, 255, 255), width=9)
rounded.save(ASSETS / "warmlink.png")
rounded.save(
    ASSETS / "warmlink.ico",
    sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
)
print(f"assets written to {ASSETS}")

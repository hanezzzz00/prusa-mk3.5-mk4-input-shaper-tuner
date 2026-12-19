"""Vytvoří ikonu aplikace (icon.png 512 px a icon.ico). Spuštění: python make_icon.py"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402
from PIL import Image  # noqa: E402

out = Path(__file__).resolve().parent
fig = plt.figure(figsize=(4, 4), dpi=256)
fig.patch.set_alpha(0)
ax = fig.add_axes([0, 0, 1, 1])
ax.set_xlim(0, 1)
ax.set_ylim(0, 1)
ax.axis("off")

bg = FancyBboxPatch((0.03, 0.03), 0.94, 0.94, boxstyle="round,pad=0,rounding_size=0.2", lw=0, fc="none")
ax.add_patch(bg)
grad = np.linspace(0, 1, 256)[:, None]
cmap = LinearSegmentedColormap.from_list("bg", ["#0f1b2d", "#1e3a5f"])
im = ax.imshow(grad, extent=(0, 1, 1, 0), cmap=cmap, aspect="auto", zorder=0)
im.set_clip_path(bg)

t = np.linspace(0, 1, 800)
x = 0.13 + 0.74 * t
mid = 0.56
for y in (0.30, 0.82):
    ax.plot([0.13, 0.87], [y, y], color="white", alpha=0.10, lw=3, solid_capstyle="round")
raw = mid + 0.24 * np.exp(-2.0 * t) * np.sin(2 * np.pi * 5 * t)
ax.plot(x, raw, color="#94a3b8", alpha=0.55, lw=9, solid_capstyle="round")
shaped = mid + 0.24 * np.exp(-14 * t) * np.sin(2 * np.pi * 5 * t)
for w, a in ((34, 0.10), (22, 0.18)):
    ax.plot(x, shaped, color="#2dd4bf", alpha=a, lw=w, solid_capstyle="round")
ax.plot(x, shaped, color="#2dd4bf", lw=13, solid_capstyle="round")
# impulzy shaperu
for i, h in enumerate((0.10, 0.16, 0.10)):
    xi = 0.20 + i * 0.075
    ax.plot([xi, xi], [0.13, 0.13 + h], color="#fb923c", lw=14, solid_capstyle="round")

fig.savefig(out / "icon_big.png", transparent=True)
plt.close(fig)
img = Image.open(out / "icon_big.png").convert("RGBA").resize((512, 512), Image.LANCZOS)
img.save(out / "icon.png")
img.save(out / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
(out / "icon_big.png").unlink()
print("ok", out)

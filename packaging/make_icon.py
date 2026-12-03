"""Write packaging/prompt-dlp.ico from the same drawing the tray uses."""

from pathlib import Path

from prompt_dlp.platform.windows.icon import draw

out = Path(__file__).with_name("prompt-dlp.ico")
draw(256).save(out, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print(f"wrote {out}")

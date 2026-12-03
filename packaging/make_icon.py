"""Write the app icons from the same drawing the tray uses:
packaging/prompt-dlp.ico for Windows and packaging/prompt-dlp.png for macOS
(PyInstaller turns the PNG into the .icns the app bundle needs)."""

from pathlib import Path

from prompt_dlp.platform.windows.icon import draw

here = Path(__file__).parent
ico = here / "prompt-dlp.ico"
draw(256).save(ico, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
png = here / "prompt-dlp.png"
draw(1024).save(png)
print(f"wrote {ico} and {png}")

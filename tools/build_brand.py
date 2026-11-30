"""Generate original project brand assets (development only; requires Pillow)."""

from pathlib import Path


def build():
    from PIL import Image, ImageDraw

    target = Path(__file__).resolve().parents[1] / "custom_components/heatzone_pilot/brand"
    target.mkdir(exist_ok=True)
    roof = [(2, 108), (128, 2), (254, 108), (226, 108), (226, 254), (30, 254), (30, 108)]
    waves = [
        [(86, 220), (77, 198), (91, 175), (81, 150)],
        [(130, 220), (121, 198), (135, 175), (125, 150)],
        [(174, 220), (165, 198), (179, 175), (169, 150)],
    ]
    drawing = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
    draw = ImageDraw.Draw(drawing)

    def scale(points):
        return [(x * 4, y * 4) for x, y in points]

    draw.polygon(scale(roof), fill="#5269bb")
    for points in waves:
        draw.line(scale(points), fill="#ffc078", width=40, joint="curve")
        for x, y in (points[0], points[-1]):
            draw.ellipse((x * 4 - 20, y * 4 - 20, x * 4 + 20, y * 4 + 20), fill="#ffc078")
    for size, filename in ((256, "icon.png"), (512, "icon@2x.png")):
        drawing.resize((size, size), Image.Resampling.LANCZOS).save(target / filename, optimize=True)
    paths = "".join(
        '<polyline points="' + " ".join(f"{x},{y}" for x, y in points) + '"/>' for points in waves
    )
    svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256"><title>HeatZone Pilot</title>'
    svg += '<polygon fill="#5269bb" points="' + " ".join(f"{x},{y}" for x, y in roof) + '"/>'
    svg += '<g fill="none" stroke="#ffc078" stroke-width="10" stroke-linecap="round" stroke-linejoin="round">'
    source = target.parents[2] / "browser/icon.svg"
    source.write_text(svg + paths + "</g></svg>\n", encoding="utf-8")


if __name__ == "__main__":
    build()

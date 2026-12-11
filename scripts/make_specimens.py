"""Generate the synthetic specimen documents in demo_assets/.

Every image is invented, carries a diagonal "SPECIMEN / SYNTHETIC" watermark and
"NOT A REAL RECORD" in its title, and uses no real person's data. Run:
    py scripts/make_specimens.py
"""
from __future__ import annotations

import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parents[1] / "demo_assets"
FONT_DIRS = [Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts", Path("/usr/share/fonts/truetype/dejavu")]


def font(size: int, bold: bool = False):
    names = ["arialbd.ttf", "DejaVuSans-Bold.ttf"] if bold else ["arial.ttf", "DejaVuSans.ttf"]
    for d in FONT_DIRS:
        for n in names:
            if (d / n).exists():
                return ImageFont.truetype(str(d / n), size)
    return ImageFont.load_default()


def watermark(img: Image.Image) -> Image.Image:
    w, h = img.size
    layer = Image.new("RGBA", (w * 2, h * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    f = font(int(h / 9), bold=True)
    for y in range(0, h * 2, int(h / 3)):
        d.text((w * 0.2, y), "SPECIMEN / SYNTHETIC", font=f, fill=(200, 30, 30, 70))
    layer = layer.rotate(28, resample=Image.BICUBIC)
    layer = layer.crop((w // 2, h // 2, w // 2 + w, h // 2 + h))
    return Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")


def page(w: int, h: int, title: str, color=(240, 244, 248)):
    img = Image.new("RGB", (w, h), color)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w, 62], fill=(30, 60, 110))
    d.text((20, 16), title, font=font(26, True), fill="white")
    d.text((20, h - 30), "SAMPLE / SYNTHETIC - NOT A REAL RECORD - GharSetu demo", font=font(15), fill=(150, 30, 30))
    return img, d


def rows(d, start_y: int, pairs, x=30, gap=40, size=24):
    y = start_y
    for k, v in pairs:
        d.text((x, y), k, font=font(size), fill=(60, 70, 80))
        d.text((x + 300, y), v, font=font(size, True), fill=(10, 20, 30))
        y += gap


def aadhaar(name: str, father: str, fname: str):
    img, d = page(900, 520, "SPECIMEN ID CARD (Aadhaar-style) - NOT A REAL RECORD", (250, 247, 236))
    d.rectangle([30, 100, 210, 320], outline=(120, 120, 120), width=2)
    d.text((70, 200), "PHOTO", font=font(22), fill=(150, 150, 150))
    rows(d, 110, [("Name", name), ("S/O", father), ("DOB", "01/01/1980"), ("Gender", "Male"),
                  ("Number", "XXXX XXXX 0000")], x=240, gap=46)
    watermark(img).save(OUT / fname)


def khatiyan(raiyat: str, fname: str, note: str = ""):
    img, d = page(900, 520, "KHATIYAN / RECORD OF RIGHTS (specimen) - NOT A REAL RECORD")
    rows(d, 90, [("Village", "Sundarpur"), ("District", "Ranchi, Jharkhand"), ("Khata No.", "112")], gap=38)
    top = 220
    cols = [30, 180, 330, 520, 870]
    heads = ["Plot No.", "Area", "Type", "Raiyat (owner)"]
    d.rectangle([30, top, 870, top + 120], outline=(40, 40, 40), width=2)
    d.line([30, top + 44, 870, top + 44], fill=(40, 40, 40), width=2)
    for i, hd in enumerate(heads):
        d.text((cols[i] + 10, top + 10), hd, font=font(20, True), fill=(20, 20, 20))
        if i:
            d.line([cols[i], top, cols[i], top + 120], fill=(40, 40, 40), width=2)
    for i, v in enumerate(["457", "2.00 acre", "Irrigated", raiyat]):
        d.text((cols[i] + 10, top + 62), v, font=font(22), fill=(10, 10, 10))
    if note:
        d.text((30, top + 140), note, font=font(20), fill=(60, 60, 60))
    watermark(img).save(OUT / fname)


def passbook():
    img, d = page(900, 520, "BANK PASSBOOK (specimen) - NOT A REAL RECORD", (236, 246, 240))
    rows(d, 100, [("Bank", "Sample Gramin Bank"), ("Branch", "Sundarpur"), ("Account holder", "Ramesh Lal"),
                  ("Account No.", "XXXXXXXX4321"), ("IFSC", "SMPL0000000"), ("Balance", "Rs 40,000")], gap=46)
    watermark(img).save(OUT / "passbook_sample.png")


def stage(n: int):
    labels = {1: "Foundation (neev)", 2: "Plinth", 3: "Walls (lintel level)", 4: "Roof slab", 5: "Finishing"}
    img, d = page(900, 520, f"CONSTRUCTION STAGE {n} PHOTO (illustration) - SYNTHETIC", (225, 236, 245))
    d.rectangle([0, 400, 900, 490], fill=(150, 120, 80))  # ground
    x0, x1 = 250, 650
    if n >= 1:
        d.rectangle([x0 - 20, 380, x1 + 20, 405], fill=(120, 120, 120))
    if n >= 2:
        d.rectangle([x0, 350, x1, 380], fill=(170, 80, 60))
    if n >= 3:
        for y in range(200, 350, 18):
            for x in range(x0 + (0 if (y // 18) % 2 else 20), x1, 40):
                d.rectangle([x, y, min(x + 38, x1), y + 16], fill=(185, 90, 60), outline=(140, 60, 40))
        d.rectangle([x0 + 160, 260, x0 + 240, 350], fill=(225, 236, 245))
    if n >= 4:
        d.rectangle([x0 - 30, 180, x1 + 30, 200], fill=(130, 130, 130))
    if n >= 5:
        d.rectangle([x0, 200, x1, 350], fill=(236, 222, 190))
        d.rectangle([x0 + 160, 260, x0 + 240, 350], fill=(110, 70, 40))
        d.rectangle([x0 + 40, 240, x0 + 110, 290], fill=(120, 170, 210))
    d.text((30, 80), f"Stage {n}: {labels[n]}", font=font(28, True), fill=(20, 40, 60))
    watermark(img).save(OUT / f"stage_{n}.png")


def main():
    OUT.mkdir(exist_ok=True)
    aadhaar("Ramesh Lal", "Shyam Lal", "aadhaar_sample.png")
    khatiyan("Ramesh Kumar", "land_record_mismatch.png")
    khatiyan("Ramesh Lal", "land_record_corrected.png", "Name corrected as per Circle Office order (specimen).")
    passbook()
    khatiyan("Late Bhola Mahto", "land_record_sunita.png", "Applicant: Sunita Devi (daughter-in-law) - mutation pending.")
    aadhaar("Sunita Devi", "Mahesh Mahto", "aadhaar_sunita.png")
    for n in range(1, 6):
        stage(n)
    print("wrote", sorted(p.name for p in OUT.glob("*.png")))


if __name__ == "__main__":
    main()

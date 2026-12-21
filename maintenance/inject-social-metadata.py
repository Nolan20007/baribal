from __future__ import annotations

import base64
import re
from html import escape, unescape
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageFilter, ImageOps

ROOT = Path("dist")
SITE_BASE_URL = "https://baribal-studio.ru"
OG_IMAGE = SITE_BASE_URL + "/og.jpg"
OG_SOURCE_IMAGE = ROOT / "assets/images/brand/og-preview.png"
OG_OUTPUT_IMAGE = ROOT / "assets/images/brand/og-preview-wide.png"
FAVICON_SVG = "assets/images/brand/favicon-new.svg"
DEFAULT_DESCRIPTION = (
    "Студия защитных технологий BARIBAL в Перми: детейлинг, защита кузова "
    "и стёкол, плёнки, керамические покрытия и уход за автомобилем."
)


def attr(tag: str, name: str) -> str | None:
    match = re.search(rf'\b{name}\s*=\s*["\']([^"\']*)["\']', tag, re.I)
    return match.group(1) if match else None


def remove_old_social_and_icon_tags(document: str) -> str:
    tag_pattern = re.compile(r"<(?:meta|link)\b[^>]*>", re.I)

    def keep(match: re.Match[str]) -> str:
        tag = match.group(0)
        if tag.lower().startswith("<link"):
            rel = (attr(tag, "rel") or "").lower().split()
            return "" if any(value in {"icon", "shortcut"} for value in rel) else tag
        key = (attr(tag, "property") or attr(tag, "name") or "").lower()
        return "" if key.startswith(("og:", "twitter:")) else tag

    return tag_pattern.sub(keep, document)


def page_url(page: Path) -> str:
    relative = page.relative_to(ROOT).as_posix()
    if relative == "index.html":
        route = "/"
    elif relative.endswith("/index.html"):
        route = "/" + relative[: -len("/index.html")] + "/"
    else:
        route = "/" + relative
    return SITE_BASE_URL + route


def generate_raster_icons(source_svg_path: Path) -> None:
    import cairosvg

    svg_bytes = source_svg_path.read_bytes()
    png_bytes = cairosvg.svg2png(bytestring=svg_bytes, output_width=512, output_height=512)
    with Image.open(BytesIO(png_bytes)) as opened:
        master = opened.convert("RGBA")

    rendered = {
        size: master.resize((size, size), Image.Resampling.LANCZOS)
        for size in (16, 32, 48)
    }
    rendered[16].save(ROOT / "favicon-16.png", format="PNG", optimize=True)
    rendered[32].save(ROOT / "favicon-32.png", format="PNG", optimize=True)
    rendered[48].save(ROOT / "favicon.ico", format="ICO", sizes=[(16, 16), (32, 32), (48, 48)])

    with Image.open(ROOT / "favicon.ico") as icon:
        if icon.format != "ICO":
            raise SystemExit("Generated favicon.ico is not a valid ICO file")
    for filename, expected_size in (("favicon-16.png", (16, 16)), ("favicon-32.png", (32, 32))):
        with Image.open(ROOT / filename) as icon:
            if icon.size != expected_size:
                raise SystemExit(f"{filename} has unexpected dimensions: {icon.size}")
    print("Gold-on-black BARIBAL favicons generated from the approved SVG: SVG, ICO, 16px and 32px.")

def create_wide_social_preview(source_path: Path, output_path: Path) -> tuple[int, int]:
    """Create a 1200x630 share image without stretching or distorting the original artwork."""
    target_width, target_height = 1200, 630
    with Image.open(source_path) as opened:
        image = ImageOps.exif_transpose(opened).convert("RGB")
        source_width, source_height = image.size
        if source_width <= 0 or source_height <= 0:
            raise SystemExit("Social preview source has invalid dimensions")

        resized_height = round(source_height * target_width / source_width)
        image = image.resize((target_width, resized_height), Image.Resampling.LANCZOS)
        if resized_height < target_height:
            raise SystemExit(
                f"Social preview source is too wide to create {target_width}x{target_height} "
                "without adding blank space"
            )

        # Keep the brand header and all service rows; trim only the bottom contact strip.
        image = image.crop((0, 0, target_width, target_height))
        output_path.parent.mkdir(parents=True, exist_ok=True)
        image.save(output_path, format="PNG", optimize=True)

    with Image.open(output_path) as result:
        if result.size != (target_width, target_height):
            raise SystemExit(f"Generated social preview has unexpected dimensions: {result.size}")
    print(f"Generated social preview: {output_path} ({target_width}x{target_height}).")
    return target_width, target_height


def main() -> None:
    if not ROOT.is_dir():
        raise SystemExit("dist/ does not exist; assemble the site first")

    required_assets = (OG_SOURCE_IMAGE, ROOT / FAVICON_SVG, ROOT / "og.jpg")
    missing = [str(path.relative_to(ROOT)) for path in required_assets if not path.is_file() or path.stat().st_size == 0]
    if missing:
        raise SystemExit("Social preview assets missing or empty: " + ", ".join(missing))

    generate_raster_icons(ROOT / FAVICON_SVG)
    og_width, og_height = create_wide_social_preview(OG_SOURCE_IMAGE, OG_OUTPUT_IMAGE)
    with Image.open(ROOT / "og.jpg") as opened_og:
        og_format = opened_og.format
        og_image = ImageOps.exif_transpose(opened_og)
        og_width, og_height = og_image.size
        if og_format != "JPEG" or (og_width, og_height) != (1200, 630):
            raise SystemExit(
                f"Published OG image must be a 1200x630 JPEG; got {og_format} {og_width}x{og_height}"
            )

    pages = sorted(set(ROOT.rglob("index.html")) | ({ROOT / "404.html"} if (ROOT / "404.html").is_file() else set()))
    if not pages:
        raise SystemExit("No published HTML pages found in dist/")

    for page in pages:
        document = page.read_text(encoding="utf-8")
        document = document.replace("https://nolan20007.github.io/baribal", SITE_BASE_URL)
        title_match = re.search(r"<title\b[^>]*>(.*?)</title>", document, re.I | re.S)
        title = re.sub(r"\s+", " ", unescape(title_match.group(1))).strip() if title_match else "BARIBAL — студия защитных технологий"
        description_match = re.search(
            r'<meta\b(?=[^>]*\bname=["\']description["\'])(?=[^>]*\bcontent=["\']([^"\']*)["\'])[^>]*>',
            document,
            re.I,
        )
        description = unescape(description_match.group(1)).strip() if description_match else DEFAULT_DESCRIPTION
        if not description:
            description = DEFAULT_DESCRIPTION

        depth = len(page.parent.relative_to(ROOT).parts)
        prefix = "../" * depth if depth else "./"
        url = page_url(page)
        title_attr = escape(title, quote=True)
        description_attr = escape(description, quote=True)
        image_alt = escape("BARIBAL — студия защитных технологий в Перми", quote=True)

        document = remove_old_social_and_icon_tags(document)
        metadata = f"""
  <link rel="canonical" href="{escape(url, quote=True)}">
  <link rel="icon" href="{prefix}favicon.ico" sizes="any">
  <link rel="icon" type="image/svg+xml" href="{prefix}{FAVICON_SVG}">
  <link rel="icon" type="image/png" sizes="32x32" href="{prefix}favicon-32.png">
  <link rel="icon" type="image/png" sizes="16x16" href="{prefix}favicon-16.png">
  <link rel="apple-touch-icon" sizes="180x180" href="{prefix}apple-touch-icon.png">
  <meta property="og:locale" content="ru_RU">
  <meta property="og:site_name" content="BARIBAL">
  <meta property="og:type" content="website">
  <meta property="og:title" content="{title_attr}">
  <meta property="og:description" content="{description_attr}">
  <meta property="og:url" content="{escape(url, quote=True)}">
  <meta property="og:image" content="{OG_IMAGE}">
  <meta property="og:image:secure_url" content="{OG_IMAGE}">
  <meta property="og:image:type" content="image/jpeg">
  <meta property="og:image:width" content="{og_width}">
  <meta property="og:image:height" content="{og_height}">
  <meta property="og:image:alt" content="{image_alt}">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="{title_attr}">
  <meta name="twitter:description" content="{description_attr}">
  <meta name="twitter:image" content="{OG_IMAGE}">
  <meta name="twitter:image:alt" content="{image_alt}">
"""
        if not re.search(r"</head\s*>", document, re.I):
            raise SystemExit(f"HTML page has no closing </head>: {page.relative_to(ROOT)}")
        document = re.sub(r"</head\s*>", metadata + "</head>", document, count=1, flags=re.I)
        page.write_text(document, encoding="utf-8")

    print(f"Social metadata and BARIBAL favicons injected into {len(pages)} HTML pages.")


if __name__ == "__main__":
    main()

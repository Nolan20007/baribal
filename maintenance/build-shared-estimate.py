from pathlib import Path
import re

ROOT = Path("dist")
COMPONENT = ROOT / "components" / "estimate-calculator.html"
SLOT = "<!-- BARIBAL_SHARED_ESTIMATE -->"

PAGES = {
    Path("index.html"): "Главная",
    Path("tehnology/index.html"): "Все услуги и технологии",
    Path("kuzov/index.html"): "Защита кузова",
}


def find_estimate_section(html: str):
    opening = re.compile(r"<section\b[^>]*class=[\"']estimate[\"'][^>]*>", re.I)
    tokens = re.compile(r"</?section\b[^>]*>", re.I)
    match = opening.search(html)
    if not match:
        return None
    depth = 0
    for token in tokens.finditer(html, match.start()):
        if token.group(0).lower().startswith("</"):
            depth -= 1
        else:
            depth += 1
        if depth == 0:
            return match.start(), token.end()
    raise SystemExit("Unclosed estimate section.")


if not COMPONENT.is_file():
    raise SystemExit(f"Shared calculator component is missing: {COMPONENT}")

component = COMPONENT.read_text(encoding="utf-8").strip()
if not re.match(r"<section\b[^>]*class=[\"']estimate[\"']", component, re.I):
    raise SystemExit("Shared calculator component must start with section.estimate.")
if not re.search(r"</section>\s*$", component, re.I):
    raise SystemExit("Shared calculator component must end with </section>.")

for relative_path, source_label in PAGES.items():
    page = ROOT / relative_path
    if not page.is_file():
        raise SystemExit(f"Required calculator page is missing: {page}")

    html = page.read_text(encoding="utf-8")
    body = re.search(r"<body\b[^>]*>", html, re.I)
    if not body:
        raise SystemExit(f"Body tag is missing: {page}")
    source_match = re.search(r"\bdata-page-source=[\"']([^\"']*)[\"']", body.group(0), re.I)
    if not source_match or source_match.group(1) != source_label:
        raise SystemExit(f"Incorrect data-page-source on {page}; expected {source_label!r}")

    if relative_path in (Path("index.html"), Path("tehnology/index.html")):
        if html.count(SLOT) != 1:
            raise SystemExit(f"Expected exactly one shared-calculator slot in {page}")
        html = html.replace(SLOT, component, 1)
    else:
        if SLOT in html:
            raise SystemExit(f"Unexpected shared-calculator slot in {page}")
        if find_estimate_section(html):
            raise SystemExit(f"An estimate section already exists on {page}")
        main_close = re.search(r"</main\s*>", html, re.I)
        if not main_close:
            raise SystemExit(f"Closing main tag is missing on {page}")
        html = html[:main_close.start()] + component + "\n" + html[main_close.start():]

    if find_estimate_section(html) is None:
        raise SystemExit(f"Shared calculator was not inserted on {page}")
    if SLOT in html:
        raise SystemExit(f"Unprocessed shared-calculator slot remains on {page}")

    page.write_text(html, encoding="utf-8")

COMPONENT.unlink()
print("One shared estimate calculator injected and verified on: home, technology, and кузов pages.")

"""La page montrée par HACS est le README de la version *installée* : elle ne doit jamais être en retard."""

import json
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
VERSION = json.loads(next(ROOT.glob("custom_components/*/manifest.json")).read_text(encoding="utf-8"))["version"]
MAIN = "https://raw.githubusercontent.com/JVmaisGpeur/ha-rentabilite-solaire/main/"
PAGES = sorted(ROOT.glob("README*.md"))


def test_la_version_est_la_meme_partout():
    for page in PAGES:
        for badge in re.findall(r"badge/version-([\d.]+)-", page.read_text(encoding="utf-8")):
            assert badge == VERSION, f"{page.name} : version {badge} au lieu de {VERSION}"
    journal = ROOT / "CHANGELOG.md"
    if journal.exists():
        titre = re.search(r"^## v?([\d.]+)", journal.read_text(encoding="utf-8"), re.M)
        assert titre.group(1) == VERSION, f"CHANGELOG : {titre.group(1)} au lieu de {VERSION}"


def test_les_images_suivent_la_derniere_version():
    for page in PAGES:
        texte = page.read_text(encoding="utf-8")
        images = re.findall(r'<img[^>]+src="([^"]+)"', texte) + re.findall(r"!\[[^]]*\]\(([^)]+)\)", texte)
        cartes = [image for image in images if not image.startswith(("https://img.shields.io/", "https://my.home-assistant.io/"))]
        assert cartes, f"{page.name} : aucune image"
        for image in cartes:
            assert image.startswith(MAIN), f"{page.name} : HACS montrerait l'image de la version installée ({image})"
            assert (ROOT / image.removeprefix(MAIN)).is_file(), f"{page.name} : image absente ({image})"


if __name__ == "__main__":
    test_la_version_est_la_meme_partout()
    test_les_images_suivent_la_derniere_version()
    print("Page publique : OK")

"""Search metadata for the public Randopolis pages."""

import ipaddress
import os
import xml.etree.ElementTree as ElementTree
from urllib.parse import urlsplit

from flask import Response, request, url_for
from werkzeug.routing import BuildError
from werkzeug.utils import secure_filename

from worlds.AutoWorld import AutoWorldRegister

from . import app
from .misc import FRENCH_TUTORIALS, RANDOPOLIS_GUIDES, tutorial_directory


PUBLIC_ENDPOINTS = frozenset({
    "landing",
    "start_playing",
    "games",
    "game_info",
    "tutorial_landing",
    "tutorial",
    "faq",
    "glossary",
    "stats",
    "get_sitemap",
})

SOCIAL_IMAGE = "static/branding/randopolis-city.webp"
SITEMAP_NAMESPACE = "http://www.sitemaps.org/schemas/sitemap/0.9"


def canonical_origin() -> str | None:
    """Use the configured public web address, with HOST_ADDRESS as the deployment default."""
    public_web_url = app.config.get("PUBLIC_WEB_URL")
    configured_address = str(public_web_url or app.config.get("HOST_ADDRESS", "")).strip()
    if not configured_address or any(ord(character) < 32 for character in configured_address):
        return None

    try:
        parsed = urlsplit(configured_address if "://" in configured_address else f"//{configured_address}")
        hostname = parsed.hostname
        port = parsed.port
    except ValueError:
        return None
    if parsed.scheme and parsed.scheme.lower() not in {"http", "https"}:
        return None
    if parsed.username is not None or parsed.password is not None:
        return None
    if parsed.path not in {"", "/"} or parsed.query or parsed.fragment:
        return None

    if not hostname:
        return None
    if port is not None and port == 0:
        return None

    try:
        address = ipaddress.ip_address(hostname)
        if not public_web_url and not address.is_global:
            return None
    except ValueError:
        try:
            hostname = hostname.encode("idna").decode("ascii")
        except UnicodeError:
            return None
        labels = hostname.rstrip(".").split(".")
        if any(not label or len(label) > 63 or label.startswith("-") or label.endswith("-")
               or not all(character.isalnum() or character == "-" for character in label)
               for label in labels):
            return None
        if len(hostname) > 253:
            return None
        if not public_web_url and ("." not in hostname or hostname.endswith((".localhost", ".local"))):
            return None

    if ":" in hostname:  # IPv6 literals need brackets in an authority.
        hostname = f"[{hostname}]"
    authority = hostname
    scheme = parsed.scheme.lower() or "https"
    default_port = 80 if scheme == "http" else 443
    if port is not None and port != default_port:
        authority += f":{port}"
    return f"{scheme}://{authority}"


def _document_exists(game: str, filename: str) -> bool:
    safe_game = secure_filename(game)
    safe_filename = secure_filename(filename)
    if not safe_game or not safe_filename:
        return False
    path = os.path.join(app.static_folder, tutorial_directory(game, safe_filename), f"{safe_filename}.md")
    return os.path.isfile(path)


def _is_public_request(endpoint: str | None, arguments: dict) -> bool:
    if request.method not in {"GET", "HEAD"} or endpoint not in PUBLIC_ENDPOINTS:
        return False
    if endpoint == "game_info":
        game = arguments.get("game", "")
        world = AutoWorldRegister.world_types.get(game)
        return bool(world and not world.hidden and _document_exists(game, f"{arguments.get('lang', '')}_{secure_filename(game)}"))
    if endpoint == "tutorial":
        game = arguments.get("game", "")
        filename = arguments.get("file", "")
        world = AutoWorldRegister.world_types.get(game)
        if game == "Archipelago" and filename in RANDOPOLIS_GUIDES:
            return _document_exists(game, filename)
        return bool(world and not world.hidden and _document_exists(game, filename))
    if endpoint in {"faq", "glossary"}:
        section = "faq" if endpoint == "faq" else "glossary"
        language = secure_filename(arguments.get("lang", ""))
        return bool(language and os.path.isfile(os.path.join(app.static_folder, "assets", section, f"{language}.md")))
    return True


def _page_metadata(endpoint: str | None, arguments: dict) -> tuple[str, str]:
    game = arguments.get("game", "")
    file_name = arguments.get("file", "").removesuffix(".md")
    if endpoint == "landing":
        return (
            "Randopolis | Randomizer multijeu",
            "Jouez ensemble à plusieurs jeux : générez une partie Archipelago, partagez des objets et hébergez votre multimonde.",
        )
    if endpoint == "start_playing":
        return ("Commencer à jouer", "Installez Randopolis, rejoignez une salle ou préparez votre première seed multimonde.")
    if endpoint == "games":
        return ("Jeux pris en charge", "Parcourez les jeux disponibles sur Randopolis, leurs options et leurs guides d’installation.")
    if endpoint == "game_info":
        return (f"Présentation de {game}", f"Découvrez {game} sur Randopolis et les réglages utiles pour jouer en multimonde.")
    if endpoint == "tutorial_landing":
        return ("Guides d’installation", "Apprenez à utiliser Randopolis, à configurer vos YAML et à rejoindre une partie dans chaque jeu.")
    if endpoint == "tutorial":
        guide = file_name.replace("_", " ")
        world = AutoWorldRegister.world_types.get(game)
        if world:
            for tutorial in world.web.tutorials:
                if secure_filename(tutorial.file_name).rsplit(".", 1)[0] == file_name:
                    guide, _ = FRENCH_TUTORIALS.get(
                        tutorial.tutorial_name, (tutorial.tutorial_name, tutorial.description))
                    if guide == "Multiworld Setup Guide":
                        guide = "Guide d’installation pour le multimonde"
                    break
        if game == "Archipelago":
            return (guide, f"Consultez le guide « {guide} » de Randopolis pour préparer votre multimonde.")
        return (f"{guide} — {game}", f"Consultez « {guide} » pour configurer {game} et jouer en multimonde sur Randopolis.")
    if endpoint == "faq":
        return ("Foire aux questions", "Trouvez des réponses sur Randopolis, la génération de seeds et le jeu en multimonde.")
    if endpoint == "glossary":
        return ("Glossaire du multimonde", "Retrouvez les termes employés par les joueurs de Randopolis et d’Archipelago.")
    if endpoint == "stats":
        return ("Statistiques des parties Archipelago", "Consultez les statistiques récentes des parties et des emplacements de joueur hébergés sur Randopolis.")
    if endpoint == "get_sitemap":
        return ("Plan du site", "Parcourez les pages principales, jeux pris en charge et guides disponibles sur Randopolis.")
    if endpoint == "host_room":
        return (f"Salle multimonde {arguments.get('room', '')}", "Informations de connexion à une salle multimonde Archipelago hébergée sur Randopolis.")
    return ("Randopolis", "Randopolis, un site communautaire pour générer, configurer et héberger des parties Archipelago.")


@app.context_processor
def provide_seo_metadata() -> dict[str, str | bool | None]:
    endpoint = request.endpoint
    arguments = request.view_args or {}
    page_title, description = _page_metadata(endpoint, arguments)
    title = page_title if endpoint == "landing" or page_title == "Randopolis" else f"{page_title} | Randopolis"
    origin = canonical_origin()
    indexable = _is_public_request(endpoint, arguments)

    canonical = None
    if indexable and origin:
        try:
            path = (f"{request.script_root.rstrip('/')}/sitemap" if endpoint == "get_sitemap"
                    else url_for(endpoint, **arguments))
            canonical = f"{origin}{path}"
        except (BuildError, TypeError):
            pass

    image = f"{origin}{url_for('static', filename=SOCIAL_IMAGE)}" if origin else None
    return {
        "seo_title": title,
        "seo_description": description,
        "seo_canonical": canonical,
        "seo_image": image,
        "seo_indexable": indexable,
    }


@app.after_request
def mark_unindexed_responses(response: Response) -> Response:
    if response.status_code >= 400 or (
        request.endpoint != "static" and not _is_public_request(request.endpoint, request.view_args or {})
    ):
        response.headers["X-Robots-Tag"] = "noindex"
    return response


def _public_sitemap_paths() -> list[str]:
    paths = [
        url_for("landing"),
        url_for("start_playing"),
        url_for("games"),
        url_for("tutorial_landing"),
        url_for("stats"),
    ]

    for endpoint, language in (("faq", "fr"), ("glossary", "fr")):
        section = "faq" if endpoint == "faq" else "glossary"
        if os.path.isfile(os.path.join(app.static_folder, "assets", section, f"{language}.md")):
            paths.append(url_for(endpoint, lang=language))

    for filename in sorted(RANDOPOLIS_GUIDES):
        if _document_exists("Archipelago", filename):
            paths.append(url_for("tutorial", game="Archipelago", file=filename))

    for game, world in AutoWorldRegister.world_types.items():
        if world.hidden:
            continue

        for language in ("fr", "en"):
            if _document_exists(game, f"{language}_{secure_filename(game)}"):
                paths.append(url_for("game_info", game=game, lang=language))
                break

        for tutorial in world.web.tutorials:
            filename = secure_filename(tutorial.file_name).rsplit(".", 1)[0]
            if filename and _document_exists(game, filename):
                paths.append(url_for("tutorial", game=game, file=filename))

    return list(dict.fromkeys(paths))


@app.get("/sitemap.xml")
def get_xml_sitemap() -> Response:
    origin = canonical_origin()
    root = ElementTree.Element(f"{{{SITEMAP_NAMESPACE}}}urlset")
    if origin:
        for path in _public_sitemap_paths():
            entry = ElementTree.SubElement(root, f"{{{SITEMAP_NAMESPACE}}}url")
            ElementTree.SubElement(entry, f"{{{SITEMAP_NAMESPACE}}}loc").text = f"{origin}{path}"
    xml = ElementTree.tostring(root, encoding="utf-8", xml_declaration=True)
    response = Response(xml, mimetype="application/xml")
    response.headers["X-Robots-Tag"] = "noindex"
    return response

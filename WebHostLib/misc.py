import datetime
import os
from typing import Any, IO, Dict, Iterator, List, Tuple, Union

import jinja2.exceptions
from flask import request, redirect, url_for, render_template, Response, session, abort
from pony.orm import count, commit, db_session
from werkzeug.utils import secure_filename


from worlds.AutoWorld import AutoWorldRegister, World
from . import app, cache
from .markdown import render_markdown
from .models import Seed, Room, Command, UUID, uuid4
from Utils import title_sorted, utcnow

FRENCH_TUTORIALS = {
    "Getting Started": ("Premiers pas", "Installer Randopolis, générer une seed, créer une salle et la rejoindre."),
    "Advanced YAML Guide": ("Guide YAML avancé", "Lire et modifier les fichiers YAML pour personnaliser une partie."),
    "Archipelago Server and Client Commands": (
        "Commandes du serveur et du client", "Consulter les commandes disponibles pendant une partie."),
    "Archipelago Setup Guide for Mac": (
        "Installation sur Mac", "Rejoindre Randopolis avec les clients Archipelago sur macOS."),
    "Archipelago Plando Guide": ("Guide du plando", "Planifier le placement des objets et d’autres éléments de la partie."),
    "Archipelago Triggers Guide": (
        "Guide des déclencheurs", "Utiliser les déclencheurs dans la configuration d’une partie."),
    "Other Games and Tools": ("Autres jeux et outils", "Ajouter des APWorlds à Randopolis et suivre sa progression."),
}
TUTORIAL_LANGUAGES = {"English": "Anglais", "French": "Français", "German": "Deutsch"}

# Retain the original /tutorial/Archipelago/... URLs. Only the WebHost supplies
# these adaptations, leaving the authors' original files in the APWorlds.
RANDOPOLIS_GUIDES = {"setup_fr", "setup_en", "other_fr", "other_en"}
WINDOWS_GUIDE_NAMES = {
    "ArchipelagoLauncher.exe": "Randopolis.exe",
    "ArchipelagoGenerate.exe": "RandopolisGenerate.exe",
    "ArchipelagoServer.exe": "RandopolisServer.exe",
    "ArchipelagoTextClient.exe": "RandopolisTextClient.exe",
    "ArchipelagoBizHawkClient.exe": "RandopolisBizHawkClient.exe",
    "ArchipelagoSNIClient.exe": "RandopolisSNIClient.exe",
    "ArchipelagoZelda1Client.exe": "RandopolisZelda1Client.exe",
    "ArchipelagoStarcraft2Client.exe": "Bibliothèque → Client StarCraft II",
    r"C:\ProgramData\Archipelago": "Mes fichiers → Dossier Randopolis",
}


def get_visible_worlds() -> dict[str, type(World)]:
    worlds = {}
    for game, world in AutoWorldRegister.world_types.items():
        if not world.hidden:
            worlds[game] = world
    return worlds


@app.errorhandler(404)
@app.errorhandler(jinja2.exceptions.TemplateNotFound)
def page_not_found(err):
    return render_template('404.html'), 404


# Start Playing Page
@app.route('/start-playing')
@cache.cached()
def start_playing():
    return render_template(f"startPlaying.html")


@app.route('/games/<string:game>/info/<string:lang>')
@cache.cached()
def game_info(game, lang):
    """Game Info Pages"""
    try:
        secure_game_name = secure_filename(game)
        lang = secure_filename(lang)
        file_dir = os.path.join(app.static_folder, "generated", "docs", secure_game_name)
        file_dir_url = url_for("static", filename=f"generated/docs/{secure_game_name}")
        filename = os.path.join(file_dir, f"{lang}_{secure_game_name}.md")
        if lang == "fr" and not os.path.isfile(filename):
            return redirect(url_for("game_info", game=game, lang="en"))
        document = render_markdown(filename, file_dir_url)
        return render_template(
            "markdown_document.html",
            title=f"Présentation de {game}",
            html_from_markdown=document,
            document_language=lang,
        )
    except FileNotFoundError:
        return abort(404)


@app.route('/games')
@cache.cached()
def games():
    """List of supported games"""
    return render_template("supportedGames.html", worlds=get_visible_worlds())


def tutorial_directory(game: str, file: str) -> str:
    """Return a path relative to the WebHost static directory."""
    if game == "Archipelago" and file in RANDOPOLIS_GUIDES:
        return "assets/guides"
    return f"generated/docs/{secure_filename(game)}"


@app.route('/tutorial/<string:game>/<string:file>')
@cache.cached()
def tutorial(game: str, file: str):
    try:
        file = secure_filename(file)
        directory = tutorial_directory(game, file)
        document = render_markdown(os.path.join(app.static_folder, directory, f"{file}.md"),
                                   url_for("static", filename=directory))
        language = file.rsplit("_", 1)[-1] if "_" in file else None
        if file.endswith("_pt_br"):
            language = "pt-BR"
        # Show equivalents alongside the guide without rewriting filenames, commands or downloads.
        folded = document.casefold().replace("/", "\\")
        names = {old: new for old, new in WINDOWS_GUIDE_NAMES.items() if old.casefold() in folded}
        return render_template(
            "markdown_document.html",
            title="Guide Randopolis" if game == "Archipelago" else f"Guide {game}",
            html_from_markdown=document,
            document_language=language,
            tutorial_game=game,
            tutorial_file=file,
            windows_guide_names=names,
            has_address_example="archipelago.gg:" in folded,
        )
    except FileNotFoundError:
        return abort(404)


@app.route('/tutorial/<string:game>/<string:file>/<string:lang>')
def tutorial_redirect(game: str, file: str, lang: str):
    """
    Permanent redirect old tutorial URLs to new ones to keep search engines happy.
    e.g. /tutorial/Archipelago/setup/en -> /tutorial/Archipelago/setup_en
    """
    return redirect(url_for("tutorial", game=game, file=f"{file}_{lang}"), code=301)


@app.route('/tutorial/')
@cache.cached()
def tutorial_landing():
    tutorials = {}
    worlds = AutoWorldRegister.world_types
    for world_name, world_type in worlds.items():
        current_world = tutorials[world_name] = {}
        for tutorial in world_type.web.tutorials:
            title, description = FRENCH_TUTORIALS.get(tutorial.tutorial_name,
                                                      (tutorial.tutorial_name, tutorial.description))
            if title == "Multiworld Setup Guide":
                title = "Guide d’installation pour le multimonde"
                description = f"Configurer {world_name} pour jouer en multimonde."
            current_tutorial = current_world.setdefault(title, {"description": description, "files": {}})
            current_tutorial["files"][secure_filename(tutorial.file_name).rsplit(".", 1)[0]] = {
                "authors": tutorial.authors,
                "language": TUTORIAL_LANGUAGES.get(tutorial.language, tutorial.language),
            }

    worlds = dict(
        title_sorted(
            worlds.items(), key=lambda element: "\x00" if element[0] == "Archipelago" else worlds[element[0]].game
        )
    )

    return render_template("tutorialLanding.html", worlds=worlds, tutorials=tutorials,
                           randopolis_guides=RANDOPOLIS_GUIDES)


@app.route('/faq/<string:lang>/')
@cache.cached()
def faq(lang: str):
    document = render_markdown(os.path.join(app.static_folder, "assets", "faq", secure_filename(lang)+".md"))
    return render_template(
        "markdown_document.html",
        title="Foire aux questions",
        html_from_markdown=document,
        document_language=lang,
    )


@app.route('/glossary/<string:lang>/')
@cache.cached()
def glossary(lang: str):
    document = render_markdown(os.path.join(app.static_folder, "assets", "glossary", secure_filename(lang)+".md"))
    return render_template(
        "markdown_document.html",
        title="Glossaire",
        html_from_markdown=document,
        document_language=lang,
    )


@app.route('/seed/<suuid:seed>')
def view_seed(seed: UUID):
    seed = Seed.get(id=seed)
    if not seed:
        abort(404)
    return render_template("viewSeed.html", seed=seed, slot_count=count(seed.slots))


@app.route('/new_room/<suuid:seed>')
def new_room(seed: UUID):
    seed = Seed.get(id=seed)
    if not seed:
        abort(404)
    room = Room(seed=seed, owner=session["_id"], tracker=uuid4())
    commit()
    return redirect(url_for("host_room", room=room.id))


def _read_log(log: IO[Any], offset: int = 0) -> Iterator[bytes]:
    marker = log.read(3)  # skip optional BOM
    if marker != b'\xEF\xBB\xBF':
        log.seek(0, os.SEEK_SET)
    log.seek(offset, os.SEEK_CUR)
    yield from log
    log.close()  # free file handle as soon as possible


@app.route('/log/<suuid:room>')
def display_log(room: UUID) -> Union[str, Response, Tuple[str, int]]:
    room = Room.get(id=room)
    if room is None:
        return abort(404)
    if room.owner == session["_id"]:
        file_path = os.path.join("logs", str(room.id) + ".txt")
        try:
            log = open(file_path, "rb")
            range_header = request.headers.get("Range")
            if range_header:
                range_type, range_values = range_header.split('=')
                start, end = map(str.strip, range_values.split('-', 1))
                if range_type != "bytes" or end != "":
                    return "Plage d’octets non prise en charge.", 500
                # NOTE: we skip Content-Range in the response here, which isn't great but works for our JS
                return Response(_read_log(log, int(start)), mimetype="text/plain", status=206)
            return Response(_read_log(log), mimetype="text/plain")
        except FileNotFoundError:
            return Response(f"Le journal {file_path} est introuvable. "
                            "La salle est peut-être en cours de démarrage ou n’a pas pu démarrer.",
                            mimetype="text/plain")

    return "Accès refusé.", 403


@app.post("/room/<suuid:room>")
def host_room_command(room: UUID):
    room: Room = Room.get(id=room)
    if room is None:
        return abort(404)

    if room.owner == session["_id"]:
        cmd = request.form["cmd"]
        if cmd:
            Command(room=room, commandtext=cmd)
            commit()
    return redirect(url_for("host_room", room=room.id))


@app.get("/room/<suuid:room>")
def host_room(room: UUID):
    room: Room = Room.get(id=room)
    if room is None:
        return abort(404)

    now = utcnow()
    # indicate that the page should reload to get the assigned port
    should_refresh = (
        (not room.last_port and now - room.creation_time < datetime.timedelta(seconds=3))
        or room.last_activity < now - datetime.timedelta(seconds=room.timeout)
    )
    if now - room.last_activity > datetime.timedelta(minutes=1):
        # we only set last_activity if needed, otherwise parallel access on /room will cause an internal server error
        # due to "pony.orm.core.OptimisticCheckError: Object Room was updated outside of current transaction"
        room.last_activity = now  # will trigger a spinup, if it's not already running

    browser_tokens = "Mozilla", "Chrome", "Safari"
    automated = ("update" in request.args
                 or "Discordbot" in request.user_agent.string
                 or not any(browser_token in request.user_agent.string for browser_token in browser_tokens))

    def get_log(max_size: int = 0 if automated else 1024000) -> Tuple[str, int]:
        if max_size == 0:
            return "…", 0
        try:
            with open(os.path.join("logs", str(room.id) + ".txt"), "rb") as log:
                raw_size = 0
                fragments: List[str] = []
                for block in _read_log(log):
                    if raw_size + len(block) > max_size:
                        fragments.append("…")
                        break
                    raw_size += len(block)
                    fragments.append(block.decode("utf-8"))
                return "".join(fragments), raw_size
        except FileNotFoundError:
            return "", 0

    return render_template("hostRoom.html", room=room, should_refresh=should_refresh, get_log=get_log)


@app.route('/static/static/favicon.ico')
@app.route('/favicon.ico')
def favicon():
    return app.send_static_file('static/branding/randopolis-mark.png')


@app.route('/discord')
def discord():
    return redirect("https://discord.com/invite/SM95hX9v5z")


@app.route('/datapackage')
@cache.cached()
def get_datapackage():
    """A pretty print version of /api/datapackage"""
    from worlds import network_data_package
    import json
    return Response(json.dumps(network_data_package, indent=4), mimetype="text/plain")


@app.route('/index')
@app.route('/sitemap')
@cache.cached()
def get_sitemap():
    available_games: List[Dict[str, Union[str, bool]]] = []
    for game, world in AutoWorldRegister.world_types.items():
        if not world.hidden:
            has_settings: bool = isinstance(world.web.options_page, bool) and world.web.options_page
            available_games.append({ 'title': game, 'has_settings': has_settings })
    return render_template("siteMap.html", games=available_games)

import os
import zipfile
import base64
from collections.abc import Set

from flask import request, flash, redirect, url_for, render_template
from markupsafe import Markup

from WebHostLib import app
from WebHostLib.upload import allowed_options, allowed_options_extensions, banned_file

from Generate import roll_settings, PlandoOptions
from Utils import parse_yamls

FRENCH_YAML_MESSAGES = {
    "Uploaded data contained a rom file, which is likely to contain copyrighted material. Your file was deleted.":
        "Votre envoi contenait un fichier ROM susceptible d’être protégé par le droit d’auteur. Il a été supprimé.",
    "No selected file.": "Aucun fichier sélectionné.",
    "Conflicting files named {filename} submitted.": "Plusieurs fichiers portent le même nom : {filename}.",
    "Uploaded file {filename} is not a valid .zip file and cannot be opened.":
        "Le fichier {filename} n’est pas une archive ZIP valide et ne peut pas être ouvert.",
    'Error: Your .zip file contains an .archipelago file. Did you mean to <a href="/uploads">host a game</a>?':
        'Votre archive ZIP contient un fichier .archipelago. Voulez-vous <a href="/uploads">héberger une partie</a> ?',
    "Nested .zip files inside a .zip are not supported.": "Les archives ZIP imbriquées ne sont pas prises en charge.",
    "Did not find any valid files to process. Accepted formats: {formats}":
        "Aucun fichier valide trouvé. Formats acceptés : {formats}",
    "Failed to parse YAML data in {filename}: {error}": "Impossible de lire le YAML dans {filename} : {error}",
    "Failed to generate options in {filename}: {error}": "Impossible de valider les options de {filename} : {error}",
}


def _yaml_message(message: str, french: bool, **values: str) -> str:
    return (FRENCH_YAML_MESSAGES[message] if french else message).format(**values)


@app.route('/check', methods=['GET', 'POST'])
def check():
    if request.method == 'POST':
        # check if the post request has the file part
        if 'file' not in request.files:
            flash('Aucun fichier envoyé.')
        else:
            files = request.files.getlist('file')
            options = get_yaml_data(files, french=True)
            if isinstance(options, str):
                flash(options)
            else:
                results, _ = roll_options(options, french=True)
                if len(options) > 1:
                    # offer combined file back
                    combined_yaml = "\n---\n".join(f"# Fichier d’origine : {file_name}\n{file_content.decode('utf-8-sig')}"
                                                 for file_name, file_content in options.items())
                    combined_yaml = base64.b64encode(combined_yaml.encode("utf-8-sig")).decode()
                else:
                    combined_yaml = ""
                return render_template("checkResult.html",
                                       results=results, combined_yaml=combined_yaml)
    return render_template("check.html")


@app.route('/mysterycheck')
def mysterycheck():
    return redirect(url_for("check"), 301)


def get_yaml_data(files, *, french: bool = False) -> dict[str, str] | str | Markup:
    options = {}
    rom_message = ("Uploaded data contained a rom file, which is likely to contain copyrighted material. "
                   "Your file was deleted.")
    for uploaded_file in files:
        if banned_file(uploaded_file.filename):
            return _yaml_message(rom_message, french)
        # If the user does not select file, the browser will still submit an empty string without a file name.
        elif uploaded_file.filename == "":
            return _yaml_message("No selected file.", french)
        elif uploaded_file.filename in options:
            return _yaml_message("Conflicting files named {filename} submitted.", french, filename=uploaded_file.filename)
        elif uploaded_file and allowed_options(uploaded_file.filename):
            if uploaded_file.filename.endswith(".zip"):
                if not zipfile.is_zipfile(uploaded_file):
                    return _yaml_message("Uploaded file {filename} is not a valid .zip file and cannot be opened.",
                                         french, filename=uploaded_file.filename)

                uploaded_file.seek(0)  # offset from is_zipfile check
                with zipfile.ZipFile(uploaded_file, "r") as zfile:
                    for file in zfile.infolist():
                        # Remove folder pathing from str (e.g. "__MACOSX/" folder paths from archives created by macOS).
                        base_filename = os.path.basename(file.filename)

                        if base_filename.endswith(".archipelago"):
                            return Markup(_yaml_message("Error: Your .zip file contains an .archipelago file. "
                                                       'Did you mean to <a href="/uploads">host a game</a>?', french))
                        elif base_filename.endswith(".zip"):
                            return _yaml_message("Nested .zip files inside a .zip are not supported.", french)
                        elif banned_file(base_filename):
                            return _yaml_message(rom_message, french)
                        # Ignore dot-files.
                        elif not base_filename.startswith(".") and allowed_options(base_filename):
                            options[file.filename] = zfile.open(file, "r").read()
            else:
                options[uploaded_file.filename] = uploaded_file.read()

    if not options:
        formats = ", ".join(sorted(allowed_options_extensions)) if french else str(allowed_options_extensions)
        return _yaml_message("Did not find any valid files to process. Accepted formats: {formats}",
                             french, formats=formats)
    return options


def roll_options(options: dict[str, dict | str],
                 plando_options: Set[str] = frozenset({"bosses", "items", "connections", "texts"}),
                 *, french: bool = False) -> \
        tuple[dict[str, str | bool], dict[str, dict]]:
    plando_options = PlandoOptions.from_set(set(plando_options))
    results: dict[str, str | bool] = {}
    rolled_results: dict[str, dict] = {}
    for filename, text in options.items():
        try:
            if type(text) is dict:
                yaml_datas = (text, )
            else:
                yaml_datas = tuple(parse_yamls(text))
        except Exception as e:
            results[filename] = _yaml_message("Failed to parse YAML data in {filename}: {error}",
                                              french, filename=filename, error=str(e))
        else:
            try:
                if len(yaml_datas) == 1:
                    rolled_results[filename] = roll_settings(yaml_datas[0],
                                                             plando_options=plando_options)
                else:
                    for i, yaml_data in enumerate(yaml_datas):
                        if yaml_data is not None:
                            rolled_results[f"{filename}/{i + 1}"] = roll_settings(yaml_data,
                                                                                  plando_options=plando_options)
            except Exception as e:
                error = f"{e} - {e.__cause__}" if e.__cause__ else str(e)
                results[filename] = _yaml_message("Failed to generate options in {filename}: {error}",
                                                  french, filename=filename, error=error)
            else:
                results[filename] = True
    return results, rolled_results

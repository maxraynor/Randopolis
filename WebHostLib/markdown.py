import re
from collections import Counter
from urllib.parse import unquote

import mistune
from werkzeug.utils import secure_filename


__all__ = [
    "ImgUrlRewriteInlineParser",
    'render_markdown',
]


def _heading_slug(text: str) -> str:
    return re.sub(r"[^\w\- ]", "", text.lower()).replace(" ", "-").strip("-")


# Map obsolete fragments and hosted actions in game guides to this WebHost.
# Keep upstream downloads, documentation and APWorld files intact.
_GUIDE_LINKS = {
    "../../Archipelago/setup/en#generating-a-game": "/tutorial/Archipelago/setup_en#generating-a-game",
    "/tutorial/Archipelago/commands/en#remote-commands": "/tutorial/Archipelago/commands_en#server-commands",
    "/glossary/en/#burger-king-/-bk-mode": "/glossary/en/#burger-king--bk-mode",
    "https://archipelago.gg/generate": "/generate",
    "https://archipelago.gg/games/Kingdom%20Hearts/player-options": "/games/Kingdom%20Hearts/player-options",
}


class ImgUrlRewriteInlineParser(mistune.InlineParser):
    relative_url_base: str

    def __init__(self, relative_url_base: str, hard_wrap: bool = False) -> None:
        super().__init__(hard_wrap)
        self.relative_url_base = relative_url_base

    @staticmethod
    def _find_game_name_by_folder_name(name: str) -> str | None:
        from worlds.AutoWorld import AutoWorldRegister

        for world_name, world_type in AutoWorldRegister.world_types.items():
            if world_type.__module__ == f"worlds.{name}":
                return world_name
        return None

    def parse_link(self, m: re.Match[str], state: mistune.InlineState) -> int | None:
        res = super().parse_link(m, state)
        if res is None or not state.tokens:
            return res

        token = state.tokens[-1]
        if token["type"] == "link":
            attrs = token["attrs"]
            target = attrs["url"]
            if target in _GUIDE_LINKS:
                attrs["url"] = _GUIDE_LINKS[target]
            elif target.startswith("#"):
                fragment = unquote(target[1:])
                headings = state.env.get("heading_ids", ())
                slug = _heading_slug(fragment)
                if fragment not in headings and slug in headings:
                    attrs["url"] = "#" + slug
        elif token["type"] == "image":
            url: str = token["attrs"]["url"]
            if not url.startswith("/") and not "://" in url:
                # replace relative URL to another world's doc folder with the webhost folder layout
                if url.startswith("../../") and "/docs/" in self.relative_url_base:
                    parts = url.split("/", 4)
                    if parts[2] != ".." and parts[3] == "docs":
                        game_name = self._find_game_name_by_folder_name(parts[2])
                        if game_name is not None:
                            url = "/".join(parts[1:2] + [secure_filename(game_name)] + parts[4:])
                # change relative URL to point to deployment folder
                url = f"{self.relative_url_base}/{url}"
                token["attrs"]["url"] = url
        return res


def render_markdown(path: str, img_url_base: str | None = None) -> str:
    markdown = mistune.create_markdown(
        escape=False,
        plugins=[
            "strikethrough",
            "footnotes",
            "table",
            "speedup",
        ],
    )

    heading_id_count: Counter[str] = Counter()

    def heading_id(text: str) -> str:
        s = _heading_slug(text)
        n = heading_id_count[s]
        heading_id_count[s] += 1
        if n > 0:
            s += f"-{n}"
        return s

    def id_hook(_: mistune.Markdown, state: mistune.BlockState) -> None:
        state.env["heading_ids"] = set()
        for tok in state.tokens:
            if tok["type"] == "heading":
                text = tok["text"]
                assert isinstance(text, str)
                unique_id = heading_id(text)
                state.env["heading_ids"].add(unique_id)
                tok["attrs"]["id"] = unique_id
                if tok["attrs"]["level"] < 4:
                    tok["text"] = f"<a href=\"#{unique_id}\">{text}</a>"  # make header link to itself

    markdown.before_render_hooks.append(id_hook)
    if img_url_base:
        markdown.inline = ImgUrlRewriteInlineParser(img_url_base)

    with open(path, encoding="utf-8-sig") as f:
        document = f.read()
    html = markdown(document)
    assert isinstance(html, str), "Unexpected mistune renderer in render_markdown"
    return html

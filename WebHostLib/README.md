# Randopolis WebHost

Randopolis is a fork of [Archipelago](https://github.com/ArchipelagoMW/Archipelago). This WebHost retains upstream route names and client-facing identifiers for compatibility. The top-level [LICENSE](../LICENSE) keeps the repository copyright and license notices.

## Asset License

The former archipelago.gg page-design images are not part of this WebHost. The interface uses Randopolis visuals in `./static/static/branding/`.

The Cinzel, Lexend Deca and Londrina Solid fonts retain their SIL Open Font License 1.1 terms.
See `./static/static/fonts/Cinzel-OFL.txt` and the license notices embedded in the font files.

## Maintaining the guides

The Windows V1 guides in [static/assets/guides](static/assets/guides/) use the existing
`/tutorial/Archipelago/setup_fr`, `setup_en`, `other_fr` and `other_en` routes.
For individual games, [guideLauncher.html](templates/guideLauncher.html) adds the Randopolis controls,
client names and links for each supported language above the original APWorld article.
Linux and macOS players follow the Archipelago instructions and connect to the same Randopolis room.

Keep the guide authors, language codes, inbound links and existing heading IDs intact.
The WebHost rebuilds `static/generated/docs` from game packages. Make site-specific changes in the
guides and template above. To check the routes and Markdown rendering, run
`python -m pytest test/webhost/test_docs.py test/webhost/test_markdown.py` from the repository root
after [setting up the development environment](../docs/running%20from%20source.md).

## Contribution Guidelines

Pages should preferably be rendered on the server side with Jinja. Features should work with noscript if feasible.
Design changes have to fit the overall design.

Introduction of JS dependencies should first be discussed on the [Randopolis Discord](https://discord.com/invite/SM95hX9v5z) or in a draft PR.

See also the [style guide](../docs/style.md).

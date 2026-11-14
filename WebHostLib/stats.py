from collections import Counter, defaultdict
from colorsys import hsv_to_rgb
from datetime import datetime, timedelta, date
from math import tau

from bokeh.colors import RGB
from bokeh.embed import components
from bokeh.models import HoverTool, Range1d
from bokeh.plotting import figure, ColumnDataSource
from bokeh.resources import INLINE
from flask import render_template
from pony.orm import count, select
from Utils import utcnow

from . import app
from .models import Room, Slot

PLOT_WIDTH = 600
PLOT_HEIGHT = 440
PLOT_BACKGROUND = "#17152d"
PLOT_BORDER = "#514060"
PLOT_TEXT = "#f3edf9"
PLOT_MUTED = "#c3bad6"
PLOT_GOLD = "#f3d09a"
PLOT_PALETTE = (
    "#f3d09a",  # gold
    "#b9a2ff",  # violet
    "#7ddde1",  # cyan
    "#f19abe",  # rose
    "#f4a261",  # orange
    "#91b7ff",  # blue
    "#91d6a2",  # green
    "#df9be8",  # magenta
)


def style_figure(plot: figure) -> None:
    plot.background_fill_color = PLOT_BACKGROUND
    plot.border_fill_color = PLOT_BACKGROUND
    plot.outline_line_color = PLOT_BORDER
    plot.min_border_left = 12
    plot.min_border_right = 12
    plot.min_border_top = 12
    plot.min_border_bottom = 12

    for axis in plot.axis:
        axis.axis_line_color = PLOT_BORDER
        axis.major_tick_line_color = PLOT_BORDER
        axis.minor_tick_line_color = PLOT_BORDER
        axis.major_label_text_color = PLOT_MUTED
        axis.major_label_text_font = "LexendDeca-Light"
        axis.major_label_text_font_size = "9pt"
        axis.axis_label_text_color = PLOT_TEXT
        axis.axis_label_text_font = "LexendDeca-Regular"
        axis.axis_label_text_font_size = "10pt"
        axis.axis_label_text_font_style = "normal"

    for grid in plot.grid:
        grid.grid_line_color = PLOT_BORDER
        grid.grid_line_alpha = 0.48
        grid.minor_grid_line_color = PLOT_BORDER
        grid.minor_grid_line_alpha = 0.2

    for legend in plot.legend:
        legend.background_fill_color = PLOT_BACKGROUND
        legend.background_fill_alpha = 0.88
        legend.border_line_color = PLOT_BORDER
        legend.label_text_color = PLOT_TEXT
        legend.label_text_font = "LexendDeca-Light"
        legend.label_text_font_size = "8pt"
        legend.padding = 8
        legend.spacing = 5


def get_db_data(known_games: set[str]) -> tuple[Counter[str], defaultdict[date, dict[str, int]], int]:
    games_played: defaultdict[date, dict[str, int]] = defaultdict(Counter)
    total_games: Counter[str] = Counter()
    cutoff = datetime.combine(utcnow().date() - timedelta(days=30), datetime.min.time())
    room_count = select(room for room in Room if room.creation_time >= cutoff).count()

    # Group by room as well as day/game: the same seed can be hosted in more
    # than one room, and every room contributes its own player slots. Pony
    # counts distinct entities, so omitting room.id would undercount a reused
    # seed's slots across rooms.
    room_game_slots = select(
        (room.id, room.creation_time.date(), slot.game, count(slot))
        for room in Room
        for slot in Slot
        if slot.seed == room.seed and room.creation_time >= cutoff
    )
    for _room_id, play_day, slot_game, slot_count in room_game_slots:
        current_game = slot_game if slot_game in known_games else "Autres"
        total_games[current_game] += slot_count
        games_played[play_day][current_game] += slot_count

    return total_games, games_played, room_count


def get_color_palette(colors_needed: int) -> list[RGB]:
    colors = [
        RGB(int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16))
        for color in PLOT_PALETTE[:colors_needed]
    ]

    # Keep the palette distinct when a data set contains more games than the
    # named accents, without the old 360 // colors_needed zero-step failure.
    for index in range(len(colors), colors_needed):
        hue = (0.35 + (index - len(PLOT_PALETTE)) * 0.61803398875) % 1.0
        colors.append(RGB(*(channel * 255 for channel in hsv_to_rgb(hue, 0.55, 0.97))))

    return colors


def create_game_played_figure(all_games_data: dict[date, dict[str, int]], game: str, color: RGB) -> figure:
    days = sorted(day for day, game_data in all_games_data.items() if game_data[game])
    date_values = [datetime.combine(day, datetime.min.time()) for day in days]
    data = {
        "days": date_values,
        "played": [all_games_data[day][game] for day in days],
    }

    plot = figure(
        x_axis_type='datetime', x_axis_label="Date",
        y_axis_label="Emplacements de joueur", sizing_mode="stretch_width", width=PLOT_WIDTH, height=PLOT_HEIGHT,
        toolbar_location=None, tools="",
        x_range=Range1d(start=date_values[0] - timedelta(days=0.5),
                        end=date_values[-1] + timedelta(days=0.5)),
    )

    hover = HoverTool(tooltips=[("Date", "@days{%d/%m/%Y}"), ("Emplacements de joueur", "@played")],
                      formatters={"@days": "datetime"})
    plot.add_tools(hover)
    plot.vbar(x="days", top="played", legend_label=game, color=color, source=ColumnDataSource(data=data),
              width=0.8 * 24 * 60 * 60 * 1000)
    style_figure(plot)
    return plot


@app.route('/stats')
def stats():
    from worlds import network_data_package
    known_games = set(network_data_package["games"])
    total_games, games_played, room_count = get_db_data(known_games)
    total_slots = sum(total_games.values())
    summary = {
        "room_count": room_count,
        "total_slots": total_slots,
        "totals_by_game": total_games.most_common(),
    }

    if not total_slots:
        return render_template("stats.html", **summary, charts=[])

    days = sorted(games_played)
    date_values = [datetime.combine(day, datetime.min.time()) for day in days]
    plot = figure(x_axis_type='datetime', x_axis_label="Date", y_axis_label="Emplacements de joueur",
                  sizing_mode="stretch_width", width=PLOT_WIDTH, height=PLOT_HEIGHT,
                  x_range=Range1d(start=date_values[0] - timedelta(days=0.5),
                                  end=date_values[-1] + timedelta(days=0.5)))

    color_palette = get_color_palette(len(total_games))
    game_to_color: dict[str, RGB] = {game: color for game, color in zip(total_games, color_palette)}

    for game in sorted(total_games):
        occurrences = [games_played[day][game] for day in days]
        plot.line(date_values, occurrences, legend_label=game, line_width=2, color=game_to_color[game])
        if len(days) == 1:
            plot.scatter(date_values, occurrences, marker="circle", size=9, color=game_to_color[game])

    style_figure(plot)

    pie = figure(toolbar_location=None, tools="hover", tooltips=[("Jeu", "@games"), ("Emplacements de joueur", "@count")],
                 sizing_mode="stretch_width", width=PLOT_WIDTH, height=PLOT_HEIGHT, x_range=(-0.5, 1.2))
    pie.axis.visible = False
    pie.xgrid.visible = False
    pie.ygrid.visible = False

    data = {
        "games": [],
        "count": [],
        "start_angles": [],
        "end_angles": [],
    }
    current_angle = 0
    for game, slot_count in summary["totals_by_game"]:
        data["games"].append(game)
        data["count"].append(slot_count)
        data["start_angles"].append(current_angle)
        angle = slot_count / total_slots * tau
        current_angle += angle
        data["end_angles"].append(current_angle)

    data["colors"] = [game_to_color[game] for game in data["games"]]

    pie.wedge(x=0, y=0, radius=0.5,
              start_angle="start_angles", end_angle="end_angles", fill_color="colors",
              source=ColumnDataSource(data=data), legend_field="games")
    style_figure(pie)

    chart_games = [game for game in sorted(total_games, key=lambda game: (total_games[game], game))
                   if total_games[game] > 1]
    per_game_charts = [create_game_played_figure(games_played, game, game_to_color[game]) for game in chart_games]

    script, charts = components((plot, pie, *per_game_charts))
    chart_titles = ["Activité par jour", "Répartition par jeu", *chart_games]
    return render_template("stats.html", **summary, js_resources=INLINE.render_js(),
                           css_resources=INLINE.render_css(), chart_data=script, charts=list(zip(chart_titles, charts)))

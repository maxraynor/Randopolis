from datetime import timedelta

from flask import render_template
from pony.orm import count

from Utils import utcnow
from WebHostLib import app
from .models import Room, Seed


@app.route('/', methods=['GET', 'POST'])
def landing():
    cutoff = utcnow() - timedelta(days=7)
    rooms = count(room for room in Room if room.creation_time >= cutoff)
    seeds = count(seed for seed in Seed if seed.creation_time >= cutoff)
    return render_template("landing.html", rooms=rooms, seeds=seeds)

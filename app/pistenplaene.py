"""Modul Pistenpläne: noch ohne Funktion. Es zeigt, wie ein Modul an die Rechte angeschlossen ist."""
from flask import Blueprint, render_template

from app.access import requires

bp = Blueprint("pistenplaene", __name__, url_prefix="/pistenplaene")


@bp.get("/")
@requires("pistenplaene")
def index():
    return render_template("pistenplaene.html")

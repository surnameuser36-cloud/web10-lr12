"""Точка входа Flask-RESTX API каталога музыкальных произведений."""

import hashlib
import os
import re
from datetime import date

from flask import Flask, make_response, render_template
from flask_restx import Api

from models.musical_works import api as music_api
from models.statistic import api as stats_api

app = Flask(__name__)
VERIFY_TOKEN = 'TUSUR-CHERENKOV-20261108-1087F48E'
app.config["RESTX_MASK_SWAGGER"] = False

api = Api(
    app=app,
    version="1.0",
    title="Musical Works API",
    description="REST API для каталога музыкальных произведений с CRUD-операциями и статистикой",
    doc="/",
)

api.add_namespace(music_api)
api.add_namespace(stats_api)

def normalize_html(html):
    lines = (line.strip() for line in html.split("\n"))
    return "\n".join(re.sub(r"\s+", " ", line) for line in lines if line)


@app.get("/verify")
def verify():
    today = date.today().isoformat()
    html = render_template("verify.html", token=VERIFY_TOKEN, today=today)
    normalized = normalize_html(html)
    response = make_response(html)
    response.headers["X-Verify-Hash"] = hashlib.sha256(
        normalized.encode("utf-8")
    ).hexdigest()
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/health")
def health():
    return {"status": "ok"}


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")))

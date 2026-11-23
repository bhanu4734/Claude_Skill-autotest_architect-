from flask import Flask, jsonify

from notes.models import Note  # noqa: F401  (Café notes: UTF-8 in a comment)

app = Flask(__name__)


@app.route("/api/notes", methods=["GET"])
def list_notes():
    return jsonify([])


@app.route("/api/notes", methods=["POST"])
def create_note():
    return jsonify({}), 201

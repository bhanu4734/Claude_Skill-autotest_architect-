from flask import Blueprint, jsonify

items_bp = Blueprint("items", __name__)


@items_bp.get("/")
def list_items():
    return jsonify([])


@items_bp.delete("/<int:item_id>")
def delete_item(item_id):
    return "", 204

from flask import Blueprint, jsonify, request

from .services import InventoryService

bp = Blueprint("inventory", __name__, url_prefix="/api/inventory")
service = InventoryService()


@bp.route("/products", methods=["GET", "POST"])
def products():
    if request.method == "POST":
        return jsonify(service.add_product(request.get_json())), 201
    return jsonify([])


@bp.post("/movements")
def move_stock():
    return jsonify(service.move(request.get_json()))

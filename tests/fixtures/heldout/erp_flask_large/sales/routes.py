from flask import Blueprint, jsonify, request
from flask_login import login_required

from .schemas import CustomerCreate
from .services import SalesService

bp = Blueprint("sales", __name__, url_prefix="/api/sales")
service = SalesService()


@bp.route("/customers", methods=["GET"])
def list_customers():
    return jsonify([])


@bp.route("/customers", methods=["POST"])
def create_customer():
    payload = CustomerCreate(**request.get_json())
    return jsonify(payload.model_dump()), 201


@bp.get("/orders")
def list_orders():
    return jsonify([])


@bp.post("/orders")
@login_required
def create_order():
    return jsonify(service.create_order(request.get_json())), 201


@bp.post("/orders/<int:order_id>/confirm")
@login_required
def confirm_order(order_id):
    return jsonify(service.confirm(order_id))


@bp.post("/orders/<int:order_id>/cancel")
def cancel_order(order_id):
    return jsonify(service.cancel(order_id))

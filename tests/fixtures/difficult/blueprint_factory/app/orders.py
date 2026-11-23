from flask import Blueprint, jsonify
from flask_login import login_required

orders_bp = Blueprint("orders", __name__)


@orders_bp.post("/")
@login_required
def create_order():
    return jsonify({}), 201

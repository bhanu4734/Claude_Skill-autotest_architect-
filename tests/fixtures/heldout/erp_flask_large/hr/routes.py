from flask import Blueprint, jsonify
from flask_login import login_required

bp = Blueprint("hr", __name__, url_prefix="/api/hr")


@bp.get("/employees")
def list_employees():
    return jsonify([])


@bp.post("/leave-requests")
@login_required
def request_leave():
    return jsonify({}), 201


@bp.put("/leave-requests/<int:req_id>")
def update_leave(req_id):
    return jsonify({"id": req_id})

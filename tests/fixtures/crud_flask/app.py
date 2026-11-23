from flask import Blueprint, Flask, jsonify, request
from flask_login import login_required

from services.employee_service import EmployeeService

app = Flask(__name__)
employees_bp = Blueprint("employees", __name__, url_prefix="/api/employees")
service = EmployeeService()


@employees_bp.route("/", methods=["GET"])
def list_employees():
    return jsonify(service.list_all())


@employees_bp.route("/", methods=["POST"])
@login_required
def create_employee():
    payload = request.get_json()
    return jsonify(service.create(payload)), 201


@employees_bp.route("/<int:employee_id>", methods=["PUT"])
@login_required
def update_employee(employee_id):
    return jsonify(service.update(employee_id, request.get_json()))


@employees_bp.route("/<int:employee_id>", methods=["DELETE"])
@login_required
def delete_employee(employee_id):
    service.delete(employee_id)
    return "", 204


app.register_blueprint(employees_bp)

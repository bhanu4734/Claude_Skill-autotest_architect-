from flask import Flask, jsonify, request

app = Flask(__name__)
ORDERS = []


@app.route("/api/orders", methods=["GET", "POST"])
def orders():
    if request.method == "POST":
        ORDERS.append(request.get_json())
        return jsonify(ORDERS[-1]), 201
    return jsonify(ORDERS)

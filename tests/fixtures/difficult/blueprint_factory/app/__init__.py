from flask import Flask

from app.items import items_bp
from app.orders import orders_bp


def create_app():
    app = Flask(__name__)
    app.register_blueprint(items_bp, url_prefix="/api/items")
    app.register_blueprint(orders_bp, url_prefix="/api/orders")
    return app

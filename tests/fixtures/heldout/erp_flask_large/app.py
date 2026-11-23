from flask import Flask

from hr.routes import bp as hr_bp
from inventory.routes import bp as inventory_bp
from sales.routes import bp as sales_bp

app = Flask(__name__)
app.register_blueprint(sales_bp)
app.register_blueprint(inventory_bp)
app.register_blueprint(hr_bp)

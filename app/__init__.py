import os
from flask import Flask

def create_app():
    app = Flask(__name__)

    # needed for flash() messages; set SECRET_KEY in the environment when deploying
    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev")

    # DEMO=1 python run.py -> simulated prices, no internet needed (see sample_data.py)
    app.config["DEMO_MODE"] = os.environ.get("DEMO") == "1"

    # instantiate database (SQLite)
    app.config["DATABASE"] = os.path.join(app.instance_path, "main.db")
    os.makedirs(app.instance_path, exist_ok=True) # create instance folder

    # re-download a ticker automatically once its data is older than this
    app.config["CACHE_MAX_AGE_HOURS"] = 24

    # db setup: auto close connections, create tables, add `flask init-db`
    from . import data
    data.init_app(app)

    # register routes/pages
    from .routes import bp
    app.register_blueprint(bp)

    return app

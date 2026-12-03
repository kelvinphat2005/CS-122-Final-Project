import os

from app import create_app

app = create_app()

if __name__ == "__main__":
    # 5001, not Flask's default 5000: macOS AirPlay Receiver uses port 5000
    app.run(debug=True, port=int(os.environ.get("PORT", 5001)))

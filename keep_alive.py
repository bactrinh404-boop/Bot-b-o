from flask import Flask
from threading import Thread

app = Flask('')

@app.route('/')
def home():
    return "Bot is alive!"

def run():
    # Render thường yêu cầu chạy trên 0.0.0.0
    # Port 10000 là port mặc định bạn đã set (theo log hình số 4)
    app.run(host='0.0.0.0', port=10000)

def keep_alive():
    t = Thread(target=run)
    t.start()

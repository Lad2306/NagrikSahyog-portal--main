from asgiref.wsgi import WsgiToAsgi

from app import create_app
from app.routes.auth import lan_ip

flask_app = create_app()
app = WsgiToAsgi(flask_app)

if __name__ == "__main__":
    import uvicorn

    host = "0.0.0.0"
    port = 8000
    ip = lan_ip()
    print(f"Local:  http://127.0.0.1:{port}")
    print(f"Phone:  http://{ip}:{port}")
    uvicorn.run("run:app", host=host, port=port, reload=True)

"""Inside the box: passes a local port to the socket that leads to the outside."""
import socket, sys, threading

def pipe(a, b):
    try:
        while data := a.recv(65536):
            b.sendall(data)
    except OSError:
        pass
    finally:
        for s in (a, b):
            try: s.shutdown(socket.SHUT_RDWR)
            except OSError: pass

def serve(client):
    out = socket.socket(socket.AF_UNIX); out.connect(sys.argv[2])
    threading.Thread(target=pipe, args=(client, out), daemon=True).start()
    pipe(out, client)

server = socket.create_server(("127.0.0.1", int(sys.argv[1])))
while True:
    threading.Thread(target=serve, args=(server.accept()[0],), daemon=True).start()

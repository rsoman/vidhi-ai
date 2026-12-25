"""On the runner: a proxy on a socket that only opens connections to listed names."""
import socket, socketserver, sys, threading

ALLOWED = {"pypi.org", "files.pythonhosted.org"}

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

class Proxy(socketserver.BaseRequestHandler):
    def handle(self):
        head = self.request.recv(65536).split(b"\r\n")[0].decode()
        method, target = head.split(" ")[:2]
        host, _, port = target.partition(":")
        if method != "CONNECT" or host not in ALLOWED or port != "443":
            print("refused", target, flush=True)
            return self.request.sendall(b"HTTP/1.1 403 Forbidden\r\n\r\n")
        out = socket.create_connection((host, 443), 20)
        self.request.sendall(b"HTTP/1.1 200 OK\r\n\r\n")
        threading.Thread(target=pipe, args=(self.request, out), daemon=True).start()
        pipe(out, self.request)

socketserver.ThreadingUnixStreamServer.daemon_threads = True
socketserver.ThreadingUnixStreamServer(sys.argv[1], Proxy).serve_forever()

"""Finto ASIAIR per provare l'interfaccia senza camera.

Si avvia con un doppio clic su questo file, con "python simulatore.py" oppure con "python app.py --sim".
"""
import json, math, random, socket, threading, time
import astro

RA, DEC = 23.4621, 30.66    # M33
LAT, LON = 45.0, 10.0      # posizione di prova (Nord Italia)
stato = {"pier": "pier_west", "app": "Guiding", "pancia": 0.0, "lost": 0}


def guida_client(c):
    c.sendall(b'{"Event":"Version","name":"ASI AIR guider (SIM)"}\r\n')
    stop = threading.Event()

    def lettore():
        buf = b""
        while not stop.is_set():
            try:
                d = c.recv(4096)
            except Exception:
                break
            if not d:
                break
            buf += d
            while b"\n" in buf:
                r, buf = buf.split(b"\n", 1)
                try:
                    q = json.loads(r)
                except ValueError:
                    continue
                m = q.get("method")
                if m == "get_app_state":
                    res = stato["app"]
                elif m == "scope_get_horiz_coord":
                    a, z = astro.radec_to_altaz(RA, DEC, time.time(), LAT, LON)
                    res = [a, z]
                elif m == "scope_get_pierside":
                    res = stato["pier"]
                else:
                    c.sendall((json.dumps({"jsonrpc": "2.0", "method": m, "error": "method not found",
                                           "code": 103, "id": q.get("id")}) + "\r\n").encode())
                    continue
                c.sendall((json.dumps({"jsonrpc": "2.0", "method": m, "result": res, "code": 0,
                                       "id": q.get("id")}) + "\r\n").encode())
    threading.Thread(target=lettore, daemon=True).start()
    i = 0
    try:
        while True:
            time.sleep(2)
            i += 1
            if stato["app"] != "Guiding":
                continue
            if random.random() < 0.004:
                stato["lost"] = 4
            if stato["lost"]:
                stato["lost"] -= 1
                c.sendall(b'{"Event":"StarLost","Status":-1}\r\n')
                continue
            if random.random() < 0.01:
                stato["pancia"] = 2.5
            stato["pancia"] *= 0.93
            ra = random.gauss(0, 0.35) + 0.25 * math.sin(i / 60)
            de = random.gauss(0, 0.25) + stato["pancia"] * (1 if (i // 200) % 2 else -1)
            dith = 1 if i % 150 == 0 else 0
            ev = {"Event": "GuideStep", "Frame": i, "RADistanceRaw": round(ra, 3),
                  "DECDistanceRaw": round(de, 3), "IsSettle": 0, "IsDither": dith, "SNR": 25.1}
            if abs(ra) > 0.3:
                ev.update(RADuration=int(abs(ra) * 60), RADirection="West" if ra > 0 else "East")
            if abs(de) > 0.3:
                ev.update(DECDuration=int(abs(de) * 70), DECDirection="North" if de < 0 else "South")
            c.sendall((json.dumps(ev) + "\r\n").encode())
            if dith:
                c.sendall(b'{"Event":"GuidingDithered","dx":3,"dy":2}\r\n')
    except Exception:
        stop.set()


def camera_client(c):
    try:
        c.sendall(b'{"Event":"Version","name":"ASI AIR imager (SIM)","firmware_ver_string":"45.21"}\r\n')
        while True:
            c.sendall((json.dumps({"Event": "Station", "sig_lev": random.randint(-84, -70)}) + "\r\n").encode())
            c.sendall((json.dumps({"Event": "PiStatus", "temp": round(random.uniform(20, 24), 1),
                                   "is_overtemp": False, "is_undervolt": False}) + "\r\n").encode())
            c.sendall((json.dumps({"Event": "CoolerPower", "value": random.randint(45, 55)}) + "\r\n").encode())
            time.sleep(3)
    except Exception:
        pass


def server(porta, gestore):
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("127.0.0.1", porta))
    s.listen(4)
    while True:
        c, _ = s.accept()
        threading.Thread(target=gestore, args=(c,), daemon=True).start()


def avvia():
    threading.Thread(target=server, args=(14400, guida_client), daemon=True).start()
    threading.Thread(target=server, args=(14700, camera_client), daemon=True).start()
    time.sleep(0.3)
    return 14400, 14700


if __name__ == "__main__":
    # doppio clic su simulatore.py: apre Guida Monitor collegato al finto ASIAIR
    import sys
    import app
    if "--sim" not in sys.argv:
        sys.argv.append("--sim")
    app.main()

#!/usr/bin/env python3
"""
mumble_talk_logger.py - Bot Mumble qui enregistre qui parle, et quand.

Le bot se connecte au serveur comme un client normal (sans micro), écoute
le salon et écrit dans un fichier :
  - le début et la fin de chaque prise de parole (avec la durée),
  - les connexions, déconnexions et changements de salon.

Testé avec Python 3.13 (Debian 13) et pymumble 1.6.1.

Robustesse (v2) : une erreur dans un événement Mumble (ex. KeyError 'name' quand le pseudo n'est
pas encore connu) ne tue plus le fil de réception ; elle est écrite dans le journal du service.
Si la connexion à Mumble reste coupée plus de 2 minutes, le bot s'arrête pour que systemd le relance.
"""
import os
os.environ.setdefault("PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION", "python")

import argparse
import functools
import logging
import ssl
import sys
import threading
import time
import traceback
from logging.handlers import TimedRotatingFileHandler

# --- Correctif : ssl.wrap_socket n'existe plus depuis Python 3.12 -----------
if not hasattr(ssl, "wrap_socket"):
    def _wrap_socket(sock, keyfile=None, certfile=None, ssl_version=None, **_):
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE   # Mumble utilise souvent un certificat auto-signé
        if certfile:
            ctx.load_cert_chain(certfile, keyfile)
        return ctx.wrap_socket(sock)
    ssl.wrap_socket = _wrap_socket

import pymumble_py3 as pymumble
from pymumble_py3.constants import (
    PYMUMBLE_CLBK_SOUNDRECEIVED, PYMUMBLE_CLBK_USERCREATED,
    PYMUMBLE_CLBK_USERREMOVED, PYMUMBLE_CLBK_USERUPDATED,
    PYMUMBLE_CLBK_CONNECTED, PYMUMBLE_CLBK_DISCONNECTED,
)
try:
    from pymumble_py3.constants import PYMUMBLE_CONN_STATE_CONNECTED
except ImportError:      # ancienne version de pymumble
    PYMUMBLE_CONN_STATE_CONNECTED = 2

DOWN_MAX_SEC = 120   # connexion Mumble coupée plus longtemps : le bot s'arrête, systemd le relance


def safe(func):
    """Un événement ne doit jamais faire planter le bot : l'erreur est affichée (journal systemd) puis ignorée."""
    @functools.wraps(func)
    def wrapper(*a, **kw):
        try:
            return func(*a, **kw)
        except Exception:
            print("ERREUR dans %s :\n%s" % (func.__name__, traceback.format_exc()), file=sys.stderr, flush=True)
    return wrapper


def parse_args():
    p = argparse.ArgumentParser(description="Journalise qui parle sur un serveur Mumble")
    p.add_argument("--host", default=os.getenv("MUMBLE_HOST", "127.0.0.1"))
    p.add_argument("--port", type=int, default=int(os.getenv("MUMBLE_PORT", "64738")))
    p.add_argument("--user", default=os.getenv("MUMBLE_USER", "BOT-RNFA"))
    p.add_argument("--password", default=os.getenv("MUMBLE_PASSWORD", ""))
    p.add_argument("--channel", default=os.getenv("MUMBLE_CHANNEL", ""),
                   help="Salon à rejoindre (vide = salon racine)")
    p.add_argument("--log", default=os.getenv("MUMBLE_LOG", "mumble_talk.log"))
    p.add_argument("--silence", type=float, default=float(os.getenv("MUMBLE_SILENCE", "0.6")),
                   help="Secondes sans son avant de considérer la parole terminée")
    p.add_argument("--certfile", default=os.getenv("MUMBLE_CERT") or None)
    p.add_argument("--keyfile", default=os.getenv("MUMBLE_KEY") or None)
    return p.parse_args()


def setup_logger(path):
    log = logging.getLogger("talk")
    log.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(message)s", "%Y-%m-%d %H:%M:%S")
    fh = TimedRotatingFileHandler(path, when="midnight", backupCount=30, encoding="utf-8")
    fh.setFormatter(fmt)
    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt)
    log.addHandler(fh)
    log.addHandler(sh)
    return log


class TalkLogger:
    def __init__(self, args):
        self.args = args
        self.log = setup_logger(args.log)
        self.talking = {}          # session -> {"name", "start", "last", "channel"}
        self.lock = threading.Lock()
        self.m = pymumble.Mumble(args.host, args.user, port=args.port, password=args.password,
                                 certfile=args.certfile, keyfile=args.keyfile, reconnect=True)
        cb = self.m.callbacks
        cb.set_callback(PYMUMBLE_CLBK_SOUNDRECEIVED, self.on_sound)
        cb.set_callback(PYMUMBLE_CLBK_USERCREATED, self.on_user_join)
        cb.set_callback(PYMUMBLE_CLBK_USERREMOVED, self.on_user_leave)
        cb.set_callback(PYMUMBLE_CLBK_USERUPDATED, self.on_user_update)
        cb.set_callback(PYMUMBLE_CLBK_CONNECTED, lambda: self.log.info("BOT     connecté à %s:%s", args.host, args.port))
        cb.set_callback(PYMUMBLE_CLBK_DISCONNECTED, lambda: self.log.info("BOT     déconnecté, nouvelle tentative..."))
        self.m.set_receive_sound(True)
        self.down_since = None

    def uname(self, user):
        """Pseudo de l'utilisateur, ou None s'il n'est pas encore connu (le pseudo arrive parfois après l'utilisateur)."""
        try:
            n = user.get("name")
        except Exception:
            n = None
        if not n:
            try:
                n = self.m.users[user["session"]].get("name")
            except Exception:
                n = None
        return n or None

    def channel_name(self, user):
        try:
            return self.m.channels[user["channel_id"]]["name"]
        except Exception:
            return "?"

    # --- Événements ------------------------------------------------------
    @safe
    def on_sound(self, user, chunk):
        now = time.time()
        sess = user["session"]
        with self.lock:
            t = self.talking.get(sess)
            if t is None:
                name = self.uname(user)
                if name is None:      # pseudo pas encore connu : on attendra le prochain paquet audio
                    return
                t = {"name": name, "start": now, "last": now, "channel": self.channel_name(user)}
                self.talking[sess] = t
                self.log.info("PARLE   %-20s [%s]", t["name"], t["channel"])
            t["last"] = now

    @safe
    def on_user_join(self, user):
        name = self.uname(user)
        if name is None:
            return
        self.log.info("ARRIVE  %-20s [%s]", name, self.channel_name(user))

    @safe
    def on_user_leave(self, user, _msg):
        self.end_talk(user["session"], time.time())
        name = self.uname(user)
        if name is not None:
            self.log.info("PART    %-20s", name)

    @safe
    def on_user_update(self, user, actions):
        name = self.uname(user)
        if name is not None and "channel_id" in actions:
            self.log.info("SALON   %-20s -> [%s]", name, self.channel_name(user))

    # --- Fin de parole ---------------------------------------------------
    def end_talk(self, sess, now):
        with self.lock:
            t = self.talking.pop(sess, None)
        if t:
            dur = t["last"] - t["start"]
            self.log.info("SILENCE %-20s [%s] durée %.1f s", t["name"], t["channel"], max(dur, 0.1))

    def watcher(self):
        while True:
            time.sleep(0.1)
            try:
                now = time.time()
                with self.lock:
                    done = [s for s, t in self.talking.items() if now - t["last"] > self.args.silence]
                for s in done:
                    self.end_talk(s, now)
            except Exception:
                print("ERREUR watcher :\n%s" % traceback.format_exc(), file=sys.stderr, flush=True)

    def run(self):
        self.m.start()
        self.m.is_ready()
        if self.m.users.myself:
            self.m.users.myself.mute()  # le bot ne parle jamais
        if self.args.channel:
            try:
                self.m.channels.find_by_name(self.args.channel).move_in()
            except Exception:
                self.log.info("BOT     salon '%s' introuvable, reste à la racine", self.args.channel)
        threading.Thread(target=self.watcher, daemon=True).start()
        while True:
            time.sleep(1)
            # Surveillance : si le fil Mumble est mort ou la connexion reste coupée trop longtemps, on s'arrête (systemd relance le service)
            try:
                ok = self.m.is_alive() and self.m.connected == PYMUMBLE_CONN_STATE_CONNECTED
            except Exception:
                ok = False
            if ok:
                self.down_since = None
            else:
                self.down_since = self.down_since or time.time()
                if time.time() - self.down_since > DOWN_MAX_SEC:
                    self.log.info("BOT     connexion Mumble perdue depuis plus de %d s : arrêt pour relance", DOWN_MAX_SEC)
                    os._exit(1)


if __name__ == "__main__":
    try:
        TalkLogger(parse_args()).run()
    except KeyboardInterrupt:
        pass

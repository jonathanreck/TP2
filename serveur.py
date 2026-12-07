import os
import socket
import sqlite3
import threading
from datetime import datetime

HOST = "127.0.0.1"
PORT = 6000
MENU = "1 : écrire un message   2 : voir la conversation   3 : qui est là >"
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "chat.db")

conversation = []
pseudos_connectes = set()
lock = threading.Lock()
db_conn = None


def initialiser_bdd():
    """Ouvre la base SQLite chat.db, crée la table et recharge l'historique."""
    global db_conn
    db_conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    db_conn.execute(
        "CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY AUTOINCREMENT, ligne TEXT NOT NULL)"
    )
    db_conn.commit()
    curseur = db_conn.execute("SELECT ligne FROM messages ORDER BY id ASC")
    conversation.clear()
    conversation.extend(row[0] for row in curseur.fetchall())


def lire_ligne(sock, buffer):
    """Lit une ligne terminée par '\\n' depuis le socket, ou None si fermé."""
    while b"\n" not in buffer:
        chunk = sock.recv(1024)
        if not chunk:
            if buffer:
                ligne = buffer.decode("utf-8", errors="replace").rstrip("\r\n")
                buffer.clear()
                return ligne
            return None
        buffer.extend(chunk)
    idx = buffer.index(b"\n")
    ligne_bytes = bytes(buffer[:idx])
    del buffer[: idx + 1]
    return ligne_bytes.decode("utf-8", errors="replace").rstrip("\r\n")


def envoyer_lignes(sock, *lignes):
    """Envoie une ou plusieurs lignes UTF-8 terminées par '\\n'."""
    contenu = "\n".join(lignes) + "\n"
    sock.sendall(contenu.encode("utf-8"))


def ajouter_a_conversation(ligne):
    """Ajoute une ligne à la conversation, la persiste en SQLite et l'affiche."""
    with lock:
        conversation.append(ligne)
        if db_conn is not None:
            db_conn.execute("INSERT INTO messages (ligne) VALUES (?)", (ligne,))
            db_conn.commit()
        print(ligne, flush=True)


def nettoyer_message(texte):
    """Retire les '>' et espaces en fin de message pour éviter toute fausse invite."""
    return texte.strip().rstrip(" >").rstrip()


def gerer_client(client_sock):
    """Gère le cycle de vie complet d'un client connecté."""
    buffer = bytearray()
    pseudo = None
    try:
        envoyer_lignes(client_sock, "Choisissez un pseudo >")
        while True:
            ligne = lire_ligne(client_sock, buffer)
            if ligne is None:
                return
            candidat = nettoyer_message(ligne)
            if not candidat:
                envoyer_lignes(client_sock, "Pseudo invalide.", "Choisissez un pseudo >")
                continue
            with lock:
                if candidat in pseudos_connectes:
                    deja_pris = True
                else:
                    pseudos_connectes.add(candidat)
                    deja_pris = False
            if deja_pris:
                envoyer_lignes(
                    client_sock, "Ce pseudo est déjà connecté.", "Choisissez un pseudo >"
                )
                continue
            pseudo = candidat
            break

        ajouter_a_conversation(f"*** {pseudo} s'est connecté(e)")
        envoyer_lignes(client_sock, f"Bienvenue {pseudo} !", MENU)

        while True:
            choix = lire_ligne(client_sock, buffer)
            if choix is None:
                break
            choix = choix.strip()

            if choix == "1":
                envoyer_lignes(client_sock, "Votre message >")
                brut = lire_ligne(client_sock, buffer)
                if brut is None:
                    break
                message = nettoyer_message(brut)
                if not message:
                    envoyer_lignes(client_sock, "Message vide.", MENU)
                else:
                    heure = datetime.now().strftime("%H:%M")
                    ajouter_a_conversation(f"[{heure}] {pseudo} : {message}")
                    envoyer_lignes(client_sock, "Message envoyé.", MENU)
            elif choix == "2":
                with lock:
                    lignes_conv = list(conversation)
                if not lignes_conv:
                    envoyer_lignes(
                        client_sock, "--- conversation ---", "(vide)", "--- fin ---", MENU
                    )
                else:
                    envoyer_lignes(
                        client_sock, "--- conversation ---", *lignes_conv, "--- fin ---", MENU
                    )
            elif choix == "3":
                with lock:
                    connectes = sorted(pseudos_connectes)
                if not connectes:
                    envoyer_lignes(
                        client_sock, "--- connectés ---", "(aucun)", "--- fin ---", MENU
                    )
                else:
                    envoyer_lignes(
                        client_sock, "--- connectés ---", *connectes, "--- fin ---", MENU
                    )
            else:
                envoyer_lignes(client_sock, "Choix invalide.", MENU)
    except (ConnectionResetError, BrokenPipeError, OSError):
        pass
    finally:
        if pseudo is not None:
            with lock:
                pseudos_connectes.discard(pseudo)
            ajouter_a_conversation(f"*** {pseudo} s'est déconnecté(e)")
        try:
            client_sock.close()
        except OSError:
            pass


def main():
    global db_conn
    initialiser_bdd()
    serveur = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            serveur.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            serveur.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            serveur.bind((HOST, PORT))
        except OSError as err:
            print(f"Impossible d'écouter sur {HOST}:{PORT} ({err}).", flush=True)
            return
        serveur.listen()
        serveur.settimeout(1.0)
        print(f"Serveur en écoute sur {HOST}:{PORT}", flush=True)

        while True:
            try:
                client_sock, _ = serveur.accept()
            except socket.timeout:
                continue
            client_sock.settimeout(None)
            thread = threading.Thread(target=gerer_client, args=(client_sock,), daemon=True)
            thread.start()
    except KeyboardInterrupt:
        pass
    finally:
        serveur.close()
        with lock:
            if db_conn is not None:
                db_conn.close()
                db_conn = None


if __name__ == "__main__":
    main()

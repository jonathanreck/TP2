import socket

HOST = "127.0.0.1"
PORT = 6000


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


def main():
    client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        client.connect((HOST, PORT))
    except ConnectionRefusedError:
        print("Connexion refusée.")
        return
    except OSError as err:
        print(f"Erreur de connexion : {err}")
        return

    buffer = bytearray()
    try:
        while True:
            ligne = lire_ligne(client, buffer)
            if ligne is None:
                break
            if ligne.endswith(" >"):
                reponse = input(f"{ligne} ")
                client.sendall(f"{reponse}\n".encode("utf-8"))
            else:
                print(ligne)
    except (KeyboardInterrupt, EOFError):
        pass
    except (ConnectionResetError, BrokenPipeError, OSError):
        pass
    finally:
        try:
            client.close()
        except OSError:
            pass


if __name__ == "__main__":
    main()

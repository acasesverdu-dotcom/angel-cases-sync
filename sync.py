import json
import re
import time
import hashlib
from pathlib import Path
from datetime import datetime, timezone
from urllib.request import Request, urlopen
from urllib.parse import urlencode

CHESSCOM_USER = "angel-cases"
LICHESS_USER = "Angel-cases"

OUTPUT = Path("data/games.json")
USER_AGENT = "AngelChessAI/4.0 (public game history synchronizer)"

def download(url, accept="application/json"):
    request = Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": accept
        }
    )
    with urlopen(request, timeout=60) as response:
        return response.read().decode("utf-8")

def parse_pgn(text):
    games = []
    chunks = re.split(r"(?=^\[Event )", text.strip(), flags=re.MULTILINE)

    for chunk in chunks:
        chunk = chunk.strip()
        if not chunk.startswith("[Event "):
            continue

        headers = dict(
            re.findall(r'^\[([A-Za-z0-9_]+)\s+"(.*)"\]',
                       chunk, re.MULTILINE)
        )

        link = headers.get("Link") or headers.get("Site")
        if not link:
            link = hashlib.sha256(chunk.encode()).hexdigest()

        games.append({
            "id": link,
            "date": headers.get("UTCDate", headers.get("Date", "")),
            "white": headers.get("White", ""),
            "black": headers.get("Black", ""),
            "white_elo": headers.get("WhiteElo", ""),
            "black_elo": headers.get("BlackElo", ""),
            "result": headers.get("Result", "*"),
            "opening": headers.get("Opening", ""),
            "eco": headers.get("ECO", ""),
            "pgn": chunk
        })

    return games

def chesscom_games():
    print("Consultando Chess.com...")
    base = f"https://api.chess.com/pub/player/{CHESSCOM_USER}"

    archives_data = json.loads(download(base + "/games/archives"))
    all_games = []

    for archive_url in archives_data.get("archives", []):
        data = json.loads(download(archive_url))
        for game in data.get("games", []):
            pgn = game.get("pgn")
            if pgn:
                parsed = parse_pgn(pgn)
                for item in parsed:
                    item["platform"] = "Chess.com"
                    item["id"] = game.get("url", item["id"])
                    all_games.append(item)
        time.sleep(0.25)

    return all_games

def lichess_games():
    print("Consultando Lichess...")
    base = f"https://lichess.org/api/games/user/{LICHESS_USER}"
    all_games = []
    until = None

    while True:
        params = {
            "max": 300,
            "sort": "oldest",
            "clocks": "false",
            "evals": "false"
        }
        if until is not None:
            params["until"] = until

        url = base + "?" + urlencode(params)
        pgn_text = download(url, "application/x-chess-pgn")
        page = parse_pgn(pgn_text)

        if not page:
            break

        for item in page:
            item["platform"] = "Lichess"
            all_games.append(item)

        print(f"  Partidas de Lichess recuperadas: {len(all_games)}")

        if len(page) < 300:
            break

        oldest = page[0]
        date = oldest.get("date", "")
        try:
            moment = datetime.strptime(
                date, "%Y.%m.%d"
            ).replace(tzinfo=timezone.utc)
            until = int(moment.timestamp() * 1000) - 1
        except ValueError:
            print("No se pudo continuar la paginación de Lichess.")
            break

        time.sleep(1)

    return all_games

def main():
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)

    if OUTPUT.exists():
        try:
            database = json.loads(OUTPUT.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            database = {"games": []}
    else:
        database = {"games": []}

    saved = {
        game["platform"] + ":" + game["id"]: game
        for game in database.get("games", [])
    }

    chesscom = chesscom_games()
    lichess = lichess_games()

    for game in chesscom + lichess:
        key = game["platform"] + ":" + game["id"]
        saved[key] = game

    result = {
        "last_sync_utc": datetime.now(timezone.utc).isoformat(),
        "accounts": {
            "chesscom": CHESSCOM_USER,
            "lichess": LICHESS_USER
        },
        "total_games": len(saved),
        "games": list(saved.values())
    }

    OUTPUT.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    print("Sincronización terminada.")
    print(f"Partidas guardadas: {len(saved)}")
    print(f"Archivo actualizado: {OUTPUT}")

if __name__ == "__main__":
    main()

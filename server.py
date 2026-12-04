#!/usr/bin/env python3
"""Serveur du Musée du Numérique : sert index.html et l'API du Cyber Escape.

Les énigmes sont tirées au hasard ICI, à chaque nouvelle partie, et les réponses ne quittent
jamais le serveur : le navigateur ne reçoit que les énoncés, les indices demandés et le verdict.

Lancer :  python server.py      puis ouvrir  http://localhost:8000
(Python 3.8+, aucune installation : uniquement la bibliothèque standard.)
"""
import base64, json, os, random, re, secrets, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent
HOTE, PORT = os.environ.get("HOST", "127.0.0.1"), int(os.environ.get("PORT", "8000"))
RNG = random.SystemRandom()
PARTIES, VERROU = {}, threading.Lock()
MAX_PARTIES, MAX_CORPS, DELAI_ESSAIS = 5000, 4096, 0.35   # anti-saturation et anti-force brute


def generer():
    """Fabrique les 3 énigmes d'une partie (message, mot de passe et IP différents à chaque fois)."""
    r = RNG
    # 1 · Cryptographie : mot de la Salle du Passé, chiffré avec un décalage de César aléatoire
    mot, dec = r.choice(["ENIAC", "ARPANET", "CERN", "WEB"]), r.randint(2, 9)
    chiffre = "".join(chr((ord(c) - 65 + dec) % 26 + 65) for c in mot)

    # 2 · Web Security : menace de la Salle du Présent, cachée dans le code en base64 ou en hexadécimal
    mdp, defn = r.choice([
        ("phishing", "faux messages qui poussent à donner ses identifiants"),
        ("ransomware", "logiciel qui chiffre vos fichiers et réclame une rançon"),
        ("spyware", "logiciel espion qui observe votre activité"),
        ("trojan", "programme piégé déguisé en logiciel utile (cheval de Troie)"),
        ("botnet", "réseau de machines infectées pilotées à distance")])
    hexa = r.random() < .5
    code = " ".join(f"{ord(c):x}" for c in mdp) if hexa else base64.b64encode(mdp.encode()).decode()

    # 3 · Network Security : journal de connexions avec une IP de pirate aléatoire
    pir = f"10.{r.randint(10, 209)}.{r.randint(0, 199)}.{r.randint(10, 209)}"
    l1, l2 = f"192.168.1.{r.randint(10, 209)}", f"172.16.{r.randint(0, 9)}.{r.randint(10, 209)}"
    sec, lignes = r.randint(2, 4) * 3600 + r.randint(0, 2999), []

    def log(ip, m, u, c, extra="", pas=None):
        nonlocal sec
        sec += pas or r.randint(1, 40)
        lignes.append(f"{sec // 3600:02d}:{sec // 60 % 60:02d}:{sec % 60:02d}  {ip:<15} {m:<4} {u:<20} {c}" + (f"  {extra}" if extra else ""))

    log(l1, "GET", "/salle/passe", 200)
    log(l2, "POST", "/api/connexion", 401); log(l2, "POST", "/api/connexion", 200)
    for _ in range(r.randint(3, 5)):
        log(pir, "POST", "/api/connexion", 401, pas=1)
    log(pir, "POST", "/api/connexion", 200, pas=2)
    log(l1, "GET", "/api/export/rapport", 200, f"{r.randint(1, 3)} Mo")
    log(pir, "GET", "/api/export/donnees", 200, f"{r.randint(30, 99)} Mo")
    log(l1, "GET", "/salle/present", 200)

    return [
        {"salle": "passe", "titre": "Verrou n°1 · Archives chiffrées", "cat": "Cryptographie", "reponse": mot, "cle": mot,
         "enigme": f"""<p>Le pirate a chiffré le premier code avec la méthode de Jules César (chaque lettre décalée de <b>{dec}</b> dans l'alphabet).</p>
<pre>Message : <code>{chiffre}</code></pre>
<p>Le code est un nom cité dans la <a href="#passe">Salle du Passé</a> (une œuvre, un lieu ou une organisation).</p>""",
         "indices": [f"Pour lire le message, reculez chaque lettre de {dec} : {chiffre[0]} devient {mot[0]}.",
                     "Visitez la Salle du Passé : cherchez un nom qui a le bon nombre de lettres.",
                     f"Le mot a {len(mot)} lettres et commence par {mot[0]}."]},
        {"salle": "present", "titre": "Verrou n°2 · Le stagiaire distrait", "cat": "Web Security", "reponse": mdp, "cle": mdp.upper(),
         "enigme": f"""<p>Le second code a été laissé dans le code de cette page par un stagiaire distrait, mais encodé.</p>
<p>Il désigne une menace présentée dans la <a href="#present">Salle du Présent</a> (Cybersécurité) : {defn} (nom anglais).</p>
<!-- TODO stagiaire : supprimer avant la mise en ligne ! mot de passe ({"hexadécimal" if hexa else "base64"}) : {code} -->""",
         "indices": ["Ouvrez l'inspecteur avec F12, onglet Éléments, et cherchez un commentaire.",
                     "Chaque nombre hexadécimal est le code ASCII d'une lettre (70 = p). Console : String.fromCharCode(0x70)." if hexa
                     else 'Le texte est en Base64 : dans la console, tapez atob("…") avec la valeur trouvée.',
                     f"Le mot décrit : {defn}. Il a {len(mdp)} lettres."]},
        {"salle": "futur", "titre": "Verrou n°3 · Trace du pirate", "cat": "Network Security", "reponse": pir, "cle": pir,
         "enigme": f"""<p>Dernier verrou : le serveur du musée garde la trace de l'attaque. Retrouvez l'adresse IP du pirate : celle qui force la connexion par plusieurs essais ratés, puis aspire le plus de données de la <a href="#futur">Salle du Futur</a>.</p>
<pre>{chr(10).join(lignes)}</pre>
<p>Code attendu : l'adresse IP complète, avec les points.</p>""",
         "indices": ["Un utilisateur normal se trompe parfois une fois, pas plusieurs fois de suite.",
                     "Cherchez qui réussit à se connecter juste après plusieurs échecs rapprochés.",
                     "Et surtout : qui exporte le plus gros volume de données ?"]},
    ]


def etat(p):
    """Ce que le navigateur a le droit de voir : jamais les réponses."""
    fini = p["etape"] >= len(p["enigmes"])
    e = None if fini else p["enigmes"][p["etape"]]
    return {"id": p["id"], "etape": p["etape"], "total": len(p["enigmes"]), "fini": fini, "indices_utilises": p["indices_total"],
            "enigme": None if fini else {k: e[k] for k in ("titre", "cat", "salle", "enigme")},
            "indices": [] if fini else e["indices"][:p["vus"]],
            "indices_restants": 0 if fini else len(e["indices"]) - p["vus"],
            "cles": [x["cle"] for x in p["enigmes"]] if fini else None,
            "duree_s": int(p["fin"] - p["debut"]) if fini else None}


def normaliser(s):
    return re.sub(r"\s+", "", str(s)).lower()


class Handler(BaseHTTPRequestHandler):
    server_version = "MuseeNumerique/1.0"

    def _envoyer(self, code, corps, type_="application/json; charset=utf-8"):
        if not isinstance(corps, bytes):
            corps = json.dumps(corps, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", type_)
        self.send_header("Content-Length", str(len(corps)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(corps)

    def do_GET(self):
        chemin = self.path.split("?")[0]
        if chemin in ("/", "/index.html"):      # seul index.html est servi : server.py reste inaccessible
            page = DOSSIER / "index.html"
            if page.is_file():
                return self._envoyer(200, page.read_bytes(), "text/html; charset=utf-8")
            return self._envoyer(404, {"erreur": "index.html introuvable à côté de server.py"})
        m = re.fullmatch(r"/api/partie/([\w-]{10,40})", chemin)
        if m:
            with VERROU:
                p = PARTIES.get(m.group(1))
                return self._envoyer(200, etat(p)) if p else self._envoyer(404, {"erreur": "Partie introuvable"})
        self._envoyer(404, {"erreur": "Introuvable"})

    def do_POST(self):
        chemin = self.path.split("?")[0]
        taille = int(self.headers.get("Content-Length") or 0)
        if taille > MAX_CORPS:
            return self._envoyer(413, {"erreur": "Requête trop grande"})
        try:
            corps = json.loads(self.rfile.read(taille) or b"{}")
            assert isinstance(corps, dict)
        except Exception:
            return self._envoyer(400, {"erreur": "JSON invalide"})

        with VERROU:
            if chemin == "/api/partie":
                while len(PARTIES) >= MAX_PARTIES:
                    PARTIES.pop(next(iter(PARTIES)))
                p = {"id": secrets.token_urlsafe(16), "enigmes": generer(), "etape": 0, "vus": 0, "indices_total": 0,
                     "debut": time.time(), "fin": None, "dernier": 0.0}
                PARTIES[p["id"]] = p
                return self._envoyer(200, etat(p))

            if chemin in ("/api/indice", "/api/verifier"):
                p = PARTIES.get(str(corps.get("id", "")))
                if not p:
                    return self._envoyer(404, {"erreur": "Partie introuvable"})
                fini = p["etape"] >= len(p["enigmes"])
                if chemin == "/api/indice":
                    if not fini and p["vus"] < len(p["enigmes"][p["etape"]]["indices"]):
                        p["vus"] += 1; p["indices_total"] += 1
                    return self._envoyer(200, etat(p))
                if fini:
                    return self._envoyer(200, {"correct": False, **etat(p)})
                maintenant = time.time()
                if maintenant - p["dernier"] < DELAI_ESSAIS:
                    return self._envoyer(429, {"erreur": "Trop rapide"})
                p["dernier"] = maintenant
                attendu = normaliser(p["enigmes"][p["etape"]]["reponse"]).encode()
                donne = normaliser(str(corps.get("reponse", ""))[:100]).encode()
                if secrets.compare_digest(attendu, donne):
                    p["etape"] += 1; p["vus"] = 0
                    if p["etape"] >= len(p["enigmes"]):
                        p["fin"] = maintenant
                    return self._envoyer(200, {"correct": True, **etat(p)})
                return self._envoyer(200, {"correct": False, **etat(p)})
        self._envoyer(404, {"erreur": "Introuvable"})


if __name__ == "__main__":
    print(f"Musée du Numérique : http://localhost:{PORT}   (Ctrl+C pour arrêter)")
    try:
        ThreadingHTTPServer((HOTE, PORT), Handler).serve_forever()
    except KeyboardInterrupt:
        print("\nServeur arrêté.")

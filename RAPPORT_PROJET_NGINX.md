# Projet DevOps — Nginx Open Source
## Reverse proxy et répartition de charge

**Matière :** Plateforme collaborative et intégration continue (DevOps)
**Enseignante de TP :** Siwar CHAABENE
**Auditoires :** D-INFO / D-IITWM
**Année universitaire :** 2026 – 2027
**Sujet choisi :** n° 9 — Nginx Open Source : configuration d'un reverse proxy et répartition de charge
**Application support :** application FastAPI développée durant les TP (TP2 / TP3 / TP4)
**Date de réalisation :** 10 décembre 2026
**Dépôt :** https://github.com/Marwen-Daoud/projet-devops-nginx
**Environnement :** Windows 11, Docker Desktop 29.10.1 (moteur Linux), Docker Compose v5.8.1, Nginx 1.27.5

---

## Sommaire

1. [Le projet en bref](#1-le-projet-en-bref)
2. [Architecture de la solution](#2-architecture-de-la-solution)
3. [Installation et configuration](#3-installation-et-configuration)
4. [Mise en œuvre pratique](#4-mise-en-œuvre-pratique)
5. [Tests et vérification du fonctionnement](#5-tests-et-vérification-du-fonctionnement)
6. [Difficultés rencontrées et solutions](#6-difficultés-rencontrées-et-solutions)
7. [Hébergement : est-ce nécessaire ?](#7-hébergement--est-ce-nécessaire-)
8. [Conclusion](#8-conclusion)
9. [Annexe — Arborescence du dépôt](#annexe--arborescence-du-dépôt)

---

## 1. Le projet en bref

### 1.1 Ce qui a été construit

Une pile de **trois conteneurs Docker** qui met l'application FastAPI des TP
derrière un reverse proxy Nginx, avec deux instances de l'application en
parallèle :

```
                        ┌─────────────────────────────┐
   Navigateur / curl    │                             │
   ────────────────────►│      Nginx 1.27.5           │
      http://            │      (reverse proxy)        │
      localhost:8089     │      port interne 80        │
                        │                             │
                        │  • fichiers statiques       │
                        │  • limitation de débit      │
                        │  • gzip                     │
                        │  • en-têtes de sécurité     │
                        └──────────┬──────────────────┘
                                   │  upstream fastapi_backend
                                   │  (least_conn)
                        ┌──────────┴──────────┐
                        │                     │
                   ┌────▼─────┐         ┌─────▼────┐
                   │  api1    │         │  api2    │
                   │ FastAPI  │         │ FastAPI  │
                   │ Uvicorn  │         │ Uvicorn  │
                   │  :80     │         │  :80     │
                   └──────────┘         └──────────┘
                   (réseau Docker interne — non exposé à l'hôte)
```

Concrètement, ce que ça change par rapport au TP4 :

| Avant (TP4) | Après (ce projet) |
|---|---|
| Un seul conteneur FastAPI exposé directement | Deux conteneurs FastAPI, aucun exposé à l'hôte |
| Le client parle directement à Uvicorn | Le client parle à Nginx, qui parle à Uvicorn |
| Un seul point de panne | Si une instance tombe, l'autre prend le relais |
| Aucune limite de débit | 10 requêtes/seconde par IP |
| Pas de compression | gzip actif (−56 % sur la page d'accueil) |
| Pas d'en-têtes de sécurité | 4 en-têtes + version masquée |

### 1.2 Le problème que le projet résout

Une application web exposée directement, c'est trois fragilités en même temps.

**Elle tombe si elle plante.** Une seule instance signifie un seul point de
panne. Si le processus meurt, ou si la machine sature, le service est
indisponible. Le projet montre qu'ajouter une deuxième instance derrière un
répartiteur supprime ce point de panne unique — et le test 5 le démontre
concrètement : arrêter un conteneur n'a produit **aucune erreur côté client**.

**Elle est attaquable.** Exposer Uvicorn directement à Internet, c'est exposer
un serveur applicatif qui n'a pas été conçu pour ça. Nginx, lui, est fait pour
recevoir du trafic hostile : il absorbe les connexions lentes, les requêtes
malformées, les pics. Le test 6 le montre : sur 60 requêtes en rafale, 29 ont
été rejetées **avant d'atteindre l'application** (`upstream=-` dans les
journaux). L'application n'a jamais eu à absorber le pic.

**Elle est ingérable.** Sans point d'entrée unique, chaque politique (TLS,
compression, en-têtes, limitation) doit être réimplémentée dans chaque
application, de façon divergente. Avec Nginx, elle est écrite une fois, au même
endroit, pour toutes les instances.

### 1.3 Pourquoi Nginx pour ce sujet

Le sujet n° 9 porte spécifiquement sur deux fonctions : le **reverse proxy** et
la **répartition de charge**. Nginx est l'outil qui les fournit tous les deux,
en Open Source, sans licence. Trois raisons techniques ont guidé ce choix :

- **Il fait les deux dans un seul binaire.** Pas besoin d'ajouter HAProxy pour
  répartir et Nginx pour proxifier : un seul composant couvre le sujet.
- **Sa configuration est lisible et versionnable.** Un fichier texte, deux
  niveaux (`nginx.conf` global, `conf.d/*.conf` pour les sites). Il se relit en
  revue de code et se valide avec `nginx -t` avant application.
- **Il est déployable en conteneur sans effort.** L'image officielle
  `nginx:1.27-alpine` pèse quelques dizaines de Mo et se configure par montage
  de volumes en lecture seule.

La version utilisée est **Nginx Open Source 1.27.5**, pas NGINX Plus. Ce choix a
une conséquence assumée sur le projet : pas de health-check actif, pas de
découverte dynamique de services. La détection de panne repose sur le
health-check **passif** (`max_fails`, `fail_timeout`), qui est la seule
mécanique disponible en Open Source. C'est suffisant pour ce projet et c'est
documenté comme limite en section 8.3.

### 1.4 L'application support

L'application FastAPI du TP4 est reprise **sans modification de ses endpoints**.
Elle expose huit routes : racine, addition, multiplication, division,
suppression, mise à jour, soustraction, et un endpoint protégé par clé API.

Une seule addition a été faite, et elle est nécessaire au projet :

```python
INSTANCE_ID = os.getenv("INSTANCE_ID", socket.gethostname())

@app.get("/whoami")
def whoami():
    """Return which instance served this request (load-balancing proof)."""
    return {
        "instance": INSTANCE_ID,
        "hostname": socket.gethostname(),
        "pid": os.getpid(),
    }
```

**Pourquoi cet endpoint était indispensable.** Les deux réplicas renvoient
exactement la même réponse sur toutes les routes existantes. Sans `/whoami`,
la répartition de charge serait **invérifiable** : impossible de distinguer
« Nginx alterne correctement entre deux instances » de « Nginx envoie tout à
une seule instance ». Cet endpoint rend la preuve visible dans la réponse
elle-même, sans avoir à fouiller les journaux.

L'identité de l'instance est injectée par variable d'environnement dans
`docker-compose.yml` (`INSTANCE_ID=api1` / `api2`), ce qui évite de construire
deux images différentes pour un seul caractère de différence.

### 1.5 Les livrables

| Livrable | Emplacement |
|---|---|
| Code source et fichiers de configuration | `https://github.com/Marwen-Daoud/projet-devops-nginx` |
| Rapport de réalisation (ce document) | `RAPPORT_PROJET_NGINX.docx` |
| Version Markdown du rapport | `RAPPORT_PROJET_NGINX.md` |
| Captures d'écran des tests | `captures/` (5 captures PNG) |
| Script de test automatisé | `scripts/test_load_balancing.ps1` |
| Script de génération du rapport | `scripts/build_docx.py` |

---

## 2. Architecture de la solution

### 2.1 Principes de conception retenus

- **Deux réplicas strictement identiques** de la même image Docker. C'est la
  condition pour que le répartiteur ait un sens : si les instances différaient,
  la requête changerait de comportement selon celle qui la sert.
- **Seul Nginx publie un port sur l'hôte** (`8089`). Les deux API sont en
  `expose`, donc joignables uniquement depuis le réseau Docker interne. C'est le
  principe même du reverse proxy : une seule porte d'entrée.
- **Le préfixe `/api/` est retiré** avant transmission. FastAPI continue de
  servir `/`, `/addition`, `/secure`… sans modification de l'application. Le
  routage par préfixe permet de cohabiter avec des fichiers statiques sur le
  même nom de domaine.
- **Un endpoint `/whoami` a été ajouté** pour rendre la répartition observable.

### 2.2 Répartition de charge : le choix de `least_conn`

Nginx Open Source propose plusieurs algorithmes. Le projet utilise
**`least_conn`** : la requête part vers le backend ayant le moins de connexions
actives.

| Méthode | Directive | Comportement |
|---|---|---|
| Round-robin | *(défaut)* | Chaque serveur reçoit une requête à tour de rôle. |
| **Least connections** | **`least_conn`** | La requête va au serveur le moins chargé. |
| IP hash | `ip_hash` | La même IP cliente va toujours au même serveur. |
| Hash générique | `hash $clé` | Distribution selon une clé arbitraire. |
| Pondération | `server ... weight=N` | Un serveur plus puissant reçoit plus de trafic. |

Sur deux instances identiques et des requêtes rapides, `least_conn` et le
round-robin donnent un résultat très proche — et le test 4 montre une
alternance parfaite. La différence apparaît quand une instance ralentit :
`least_conn` cesse de lui envoyer du travail, le round-robin continue. C'est la
raison du choix.

---

## 3. Installation et configuration

### 3.1 Prérequis

| Outil | Version utilisée | Vérification |
|---|---|---|
| Docker Desktop | 29.10.1 | `docker --version` |
| Docker Compose | v5.8.1 | `docker compose version` |
| Nginx (image) | 1.27.5-alpine | `docker exec projet-nginx nginx -v` |
| Python (dans l'image) | 3.12-slim | `python:3.12-slim` |

Docker Desktop a été démarré avant toute manipulation. Le moteur Linux doit être
actif : `docker info` doit répondre sans erreur de connexion au *named pipe*
`dockerDesktopLinuxEngine`.

### 3.2 Création de l'arborescence

```powershell
mkdir C:\Users\marwe\projet-nginx
cd C:\Users\marwe\projet-nginx
mkdir app, nginx\conf.d, nginx\html, scripts, captures, logs
```

### 3.3 Récupération de l'application support

```powershell
Copy-Item C:\Users\marwe\tp4-fastapi\app\main.py        .\app\main.py
Copy-Item C:\Users\marwe\tp4-fastapi\requirements.txt   .\requirements.txt
New-Item -ItemType File .\app\__init__.py
```

`requirements.txt` :

```
fastapi==0.143.2
uvicorn[standard]==0.42.0
```

### 3.4 Le `Dockerfile` de l'application

```dockerfile
FROM python:3.12-slim

WORKDIR /code

COPY ./requirements.txt /code/requirements.txt

RUN pip install --no-cache-dir --upgrade -r /code/requirements.txt

COPY ./app /code/app

EXPOSE 80

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "80"]
```

Le TP4 utilisait `python:3.10-alpine`. Le passage à `python:3.12-slim` est
volontaire : Alpine repose sur musl libc, ce qui provoque régulièrement des
échecs de compilation pour les dépendances Python natives. `slim` (Debian)
reste léger tout en évitant cette classe de problèmes. L'image finale pèse
environ 150 Mo contre 120 Mo pour Alpine — un écart négligeable au regard de la
fiabilité gagnée.

### 3.5 Configuration de Nginx — `nginx/nginx.conf`

Le fichier est découpé en deux niveaux : `nginx.conf` porte la configuration
globale (journalisation, performance, compression, définition de l'`upstream`),
et `conf.d/default.conf` porte le site.

```nginx
worker_processes auto;

events {
    worker_connections 1024;
}

http {
    include       /etc/nginx/mime.types;
    default_type  application/octet-stream;

    # ---------- Journalisation ----------
    log_format  main  '$remote_addr - $remote_user [$time_local] "$request" '
                      '$status $body_bytes_sent "$http_referer" '
                      '"$http_user_agent" '
                      'upstream=$upstream_addr rt=$request_time urt=$upstream_response_time';

    access_log  /var/log/nginx/access.log  main;
    error_log   /var/log/nginx/error.log   warn;

    # ---------- Performance ----------
    sendfile        on;
    tcp_nopush      on;
    tcp_nodelay     on;
    keepalive_timeout  65;
    server_tokens   off;

    # ---------- Compression ----------
    gzip              on;
    gzip_vary         on;
    gzip_min_length   256;
    gzip_comp_level   6;
    gzip_types        text/plain text/css application/json application/javascript
                      text/xml application/xml image/svg+xml;

    # ---------- Limitation de débit ----------
    limit_req_zone $binary_remote_addr zone=api_limit:10m rate=10r/s;

    # ---------- Pool de backends ----------
    upstream fastapi_backend {
        least_conn;
        server api1:80 max_fails=3 fail_timeout=10s;
        server api2:80 max_fails=3 fail_timeout=10s;
        keepalive 32;
    }

    include /etc/nginx/conf.d/*.conf;
}
```

Points importants :

- **`log_format` personnalisé** : `$upstream_addr` indique quel backend a servi
  la requête, `$upstream_response_time` combien de temps il a mis. Sans ces deux
  variables, un diagnostic de répartition de charge est impossible.
- **`server_tokens off`** : masque le numéro de version dans l'en-tête `Server`.
  Un attaquant qui connaît la version exacte peut cibler une CVE précise.
- **`least_conn`** : voir section 2.2.
- **`max_fails=3 fail_timeout=10s`** : health-check **passif**. Après 3 échecs,
  Nginx retire le backend du pool pendant 10 secondes. C'est le mécanisme de
  tolérance aux pannes disponible en Open Source.
- **`keepalive 32`** : maintient 32 connexions persistantes vers les backends,
  ce qui évite de rouvrir une connexion TCP à chaque requête.

### 3.6 Configuration du site — `nginx/conf.d/default.conf`

```nginx
server {
    listen 80;
    server_name localhost;

    # ---------- En-têtes de sécurité ----------
    add_header X-Frame-Options           "SAMEORIGIN"        always;
    add_header X-Content-Type-Options    "nosniff"           always;
    add_header Referrer-Policy           "no-referrer-when-downgrade" always;
    add_header X-Proxy-By                "nginx-projet-devops" always;

    client_max_body_size 2m;

    # ---------- Page d'accueil statique ----------
    location = / {
        root /usr/share/nginx/html;
        try_files /index.html =404;
    }

    # ---------- Proxy vers FastAPI ----------
    location /api/ {
        limit_req zone=api_limit burst=20 nodelay;

        rewrite ^/api/(.*)$ /$1 break;

        proxy_pass http://fastapi_backend;

        proxy_http_version 1.1;
        proxy_set_header Connection        "";
        proxy_set_header Host              $host;
        proxy_set_header X-Real-IP         $remote_addr;
        proxy_set_header X-Forwarded-For   $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        proxy_connect_timeout 5s;
        proxy_send_timeout    30s;
        proxy_read_timeout    30s;

        proxy_next_upstream error timeout http_502 http_503 http_504;

        add_header X-Upstream-Addr $upstream_addr always;
    }

    # ---------- Santé du proxy ----------
    location = /nginx-health {
        access_log off;
        return 200 "nginx ok\n";
        add_header Content-Type text/plain;
    }

    location / {
        return 404;
    }
}
```

Points importants :

- **`rewrite ^/api/(.*)$ /$1 break;`** — le préfixe `/api` est retiré avant
  transmission. `/api/addition` devient `/addition` côté FastAPI. Le `break`
  empêche Nginx de réévaluer les règles de `location` après la réécriture.
- **`proxy_set_header X-Forwarded-For`** — sans cet en-tête, l'application voit
  toutes les requêtes comme venant de l'IP du proxy. Indispensable pour toute
  journalisation ou limitation par client côté application.
- **`proxy_set_header Connection ""`** — nécessaire pour que le `keepalive` de
  l'`upstream` soit réellement utilisé en HTTP/1.1.
- **`proxy_next_upstream`** — si un backend échoue (timeout, 502, 503, 504),
  Nginx rejoue la requête sur l'autre backend. C'est ce qui rend la panne d'un
  réplica transparente pour le client.
- **`limit_req zone=api_limit burst=20 nodelay`** — 10 requêtes/seconde par IP,
  avec une tolérance de rafale de 20. Au-delà : `503 Service Temporarily
  Unavailable`. Le `nodelay` fait rejeter immédiatement l'excédent au lieu de le
  mettre en file (ce qui aurait ajouté de la latence).

### 3.7 Le fichier `docker-compose.yml`

```yaml
name: projet-nginx

services:
  api1:
    build: .
    container_name: projet-api1
    environment:
      - INSTANCE_ID=api1
    expose:
      - "80"
    restart: unless-stopped
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request;urllib.request.urlopen('http://localhost:80/')"]
      interval: 10s
      timeout: 3s
      retries: 5
      start_period: 10s

  api2:
    build: .
    container_name: projet-api2
    environment:
      - INSTANCE_ID=api2
    expose:
      - "80"
    restart: unless-stopped
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request;urllib.request.urlopen('http://localhost:80/')"]
      interval: 10s
      timeout: 3s
      retries: 5
      start_period: 10s

  nginx:
    image: nginx:1.27-alpine
    container_name: projet-nginx
    ports:
      - "8089:80"
    volumes:
      - ./nginx/nginx.conf:/etc/nginx/nginx.conf:ro
      - ./nginx/conf.d:/etc/nginx/conf.d:ro
      - ./nginx/html:/usr/share/nginx/html:ro
      - ./logs:/var/log/nginx
    depends_on:
      api1:
        condition: service_healthy
      api2:
        condition: service_healthy
    restart: unless-stopped
```

Points importants :

- **`expose` vs `ports`** — `expose: "80"` rend le port visible sur le réseau
  Docker interne uniquement. `ports: "8089:80"` publie sur l'hôte. Seul Nginx
  publie. C'est la traduction concrète de l'architecture en entonnoir.
- **`depends_on: condition: service_healthy`** — Nginx ne démarre qu'une fois
  les deux API réellement capables de répondre. Sans cela, Nginx démarre en
  premier, échoue à joindre les backends, et les premières requêtes renvoient
  `502 Bad Gateway`.
- **`restart: unless-stopped`** — un conteneur qui plante redémarre seul.
- **Montages en `:ro`** — les fichiers de configuration sont montés en lecture
  seule. Un processus compromis dans le conteneur Nginx ne peut pas les modifier.

### 3.8 Choix du port 8089

Les ports 80, 8080 et 8088 étaient déjà occupés sur la machine (services Windows
et une autre application). Le port **8089** a été retenu pour l'exposé public. La
configuration interne reste sur le port 80 : seul le mapping `8089:80` change.
Sur un serveur dédié, on utiliserait `80:80` et `443:443`.

---

## 4. Mise en œuvre pratique

### 4.1 Construction et démarrage de la pile

```powershell
cd C:\Users\marwe\projet-nginx
docker compose up -d --build
```

Sortie observée :

```
 Image projet-nginx-api1 Built
 Image projet-nginx-api2 Built
 Network projet-nginx_default Created
 Container projet-api1 Created
 Container projet-api2 Created
 Container projet-nginx Created
 Container projet-api1 Started
 Container projet-api2 Started
 Container projet-api1 Healthy
 Container projet-api2 Healthy
 Container projet-nginx Started
```

L'ordre est significatif : les deux API passent à `Healthy` **avant** que Nginx
ne démarre. C'est l'effet de `depends_on: condition: service_healthy`.

### 4.2 État de la pile

```powershell
docker compose ps
```

```
NAME           IMAGE               STATUS                        PORTS
projet-api1    projet-nginx-api1   Up About a minute (healthy)   80/tcp
projet-api2    projet-nginx-api2   Up About a minute (healthy)   80/tcp
projet-nginx   nginx:1.27-alpine   Up About a minute             0.0.0.0:8089->80/tcp, [::]:8089->80/tcp
```

Les trois conteneurs tournent. Seul `projet-nginx` expose un port à l'hôte.

### 4.3 Validation de la configuration

```powershell
docker exec projet-nginx nginx -t
```

```
nginx: the configuration file /etc/nginx/nginx.conf syntax is ok
nginx: configuration file /etc/nginx/nginx.conf test is successful
```

Cette commande doit être exécutée **avant** tout rechargement. Elle analyse la
syntaxe et la cohérence de la configuration sans l'appliquer. Un
`nginx -s reload` sur une configuration invalide laisse le serveur dans un état
indéterminé ; `nginx -t` d'abord évite ce cas.

### 4.4 Rechargement à chaud

Après modification d'un fichier de configuration :

```powershell
docker exec projet-nginx nginx -t
docker exec projet-nginx nginx -s reload
```

Le rechargement est **gracieux** : les workers existants terminent leurs requêtes
en cours avant d'être remplacés. Aucune requête n'est coupée, aucun redémarrage
de conteneur n'est nécessaire.

---

## 5. Tests et vérification du fonctionnement

Tous les tests ci-dessous ont été exécutés sur la machine le 10 décembre 2026.
Les sorties sont reproduites telles quelles.

### Test 1 — Page statique servie par Nginx

```powershell
curl.exe -s -o NUL -w "%{http_code}`n" http://localhost:8089/
```

```
200
```

La page d'accueil est servie directement par Nginx depuis
`/usr/share/nginx/html/index.html`. L'application FastAPI n'est pas sollicitée.

> **Capture :** `captures/01_page_accueil_nginx.png`

### Test 2 — Reverse proxy vers FastAPI

```powershell
curl.exe http://localhost:8089/api/
```

```json
{"message":"it works !"}
```

La requête a bien été transmise à FastAPI. Le préfixe `/api` a été retiré :
FastAPI a reçu `/`, pas `/api/`.

> **Capture :** `captures/02_proxy_api_root.png`

### Test 3 — Endpoints de l'application à travers le proxy

```powershell
curl.exe "http://localhost:8089/api/addition?a=2&b=3"
curl.exe "http://localhost:8089/api/soustraction?a=5&b=3"
curl.exe -X POST "http://localhost:8089/api/multiply?a=3&b=4"
curl.exe -X POST "http://localhost:8089/api/divide?a=6&b=3"
```

```json
{"result a+b=":5,"developer":"Dev1"}
{"resultat":2}
{"result a*b=":12,"developer":"Dev2"}
{"result a/b=":2.0,"developer":"Leader"}
```

Les quatre méthodes (GET et POST) traversent le proxy correctement. Les
paramètres de requête sont préservés.

> **Capture :** `captures/04_proxy_addition.png`

### Test 4 — Répartition de charge

Douze requêtes successives sur `/api/whoami`, en relevant l'en-tête
`X-Upstream-Addr` ajouté par Nginx :

```powershell
for ($i=1; $i -le 12; $i++) {
  $r = Invoke-WebRequest -Uri http://localhost:8089/api/whoami -UseBasicParsing
  $j = $r.Content | ConvertFrom-Json
  "{0,2}  instance={1}  upstream={2}" -f $i, $j.instance, $r.Headers['X-Upstream-Addr']
}
```

```
 1  instance=api1  upstream=172.19.0.2:80
 2  instance=api2  upstream=172.19.0.3:80
 3  instance=api1  upstream=172.19.0.2:80
 4  instance=api2  upstream=172.19.0.3:80
 5  instance=api1  upstream=172.19.0.2:80
 6  instance=api2  upstream=172.19.0.3:80
 7  instance=api1  upstream=172.19.0.2:80
 8  instance=api2  upstream=172.19.0.3:80
 9  instance=api1  upstream=172.19.0.2:80
10  instance=api2  upstream=172.19.0.3:80
11  instance=api1  upstream=172.19.0.2:80
12  instance=api2  upstream=172.19.0.3:80
```

**Résultat :** alternance parfaite, 6 requêtes sur chaque instance. Les deux
adresses IP internes distinctes (`172.19.0.2` et `172.19.0.3`) confirment qu'il
s'agit bien de deux conteneurs différents, pas d'un seul qui se renommerait.

> **Capture :** `captures/03_whoami_api1.png`

### Test 5 — Tolérance aux pannes (failover)

Arrêt volontaire du réplica `api2` :

```powershell
docker stop projet-api2
```

Puis huit requêtes consécutives :

```
 1  instance=api1  status=200
 2  instance=api1  status=200
 3  instance=api1  status=200
 4  instance=api1  status=200
 5  instance=api1  status=200
 6  instance=api1  status=200
 7  instance=api1  status=200
 8  instance=api1  status=200
```

**Résultat : 8 requêtes sur 8 servies, 0 erreur.** Après trois échecs sur `api2`,
Nginx l'a retiré du pool (`max_fails=3`) et a routé tout le trafic vers `api1`.
Le client n'a jamais vu d'erreur.

Redémarrage du réplica :

```powershell
docker start projet-api2
```

Après le délai de `fail_timeout` (10 s), `api2` réintègre automatiquement le pool
et la répartition reprend son alternance. Aucune intervention sur Nginx n'est
nécessaire.

### Test 6 — Limitation de débit

Soixante requêtes envoyées en rafale, sans pause :

```powershell
for ($i=1; $i -le 60; $i++) { Invoke-WebRequest http://localhost:8089/api/whoami }
```

```
200 OK        : 31
503 limite    : 29
autres        : 0
```

**Résultat :** 31 requêtes acceptées, 29 rejetées avec `503 Service Temporarily
Unavailable`. La limite est de 10 req/s avec une rafale tolérée de 20 ; les
premières requêtes passent, l'excédent est rejeté immédiatement (`nodelay`).
Aucune requête n'a produit d'erreur autre que le 503 attendu.

Le journal Nginx confirme le rejet au niveau du proxy, sans appel au backend :

```
"GET /api/whoami HTTP/1.1" 503 190 ... upstream=- rt=0.000 urt=-
```

`upstream=-` signifie qu'aucun backend n'a été contacté : la requête a été
bloquée par Nginx avant transmission. C'est exactement le comportement voulu —
protéger l'application d'un pic de trafic.

### Test 7 — Compression gzip

```powershell
curl.exe -s -o NUL -w "sans gzip : %{size_download} octets`n" http://localhost:8089/
curl.exe -s -H "Accept-Encoding: gzip" -o NUL -w "avec gzip : %{size_download} octets`n" http://localhost:8089/
```

```
sans gzip : 2042 octets
avec gzip : 902 octets
```

**Résultat : 2042 → 902 octets, soit 56 % de réduction.** L'en-tête
`Content-Encoding: gzip` est bien renvoyé et `Vary: Accept-Encoding` est présent,
ce qui indique aux caches de ne pas servir une version compressée à un client
qui ne la comprend pas.

### Test 8 — Endpoint sécurisé à travers le proxy

```powershell
curl.exe -s -o NUL -w "status=%{http_code}`n" http://localhost:8089/api/secure
curl.exe -s -o NUL -w "status=%{http_code}`n" -H "api-key: wrongkey" http://localhost:8089/api/secure
curl.exe -s -w "`nstatus=%{http_code}`n" -H "api-key: mysecretkey" http://localhost:8089/api/secure
```

```
status=422
status=401
{"message":"Welcome to the secure endpoint!"}
status=200
```

Les trois cas sont corrects : en-tête absent → 422 (validation FastAPI),
mauvaise clé → 401 (refus applicatif), bonne clé → 200. Les en-têtes HTTP
personnalisés traversent le proxy sans altération.

### Test 9 — En-têtes de sécurité

```powershell
curl.exe -sI http://localhost:8089/
```

```
HTTP/1.1 200 OK
Server: nginx
X-Frame-Options: SAMEORIGIN
X-Content-Type-Options: nosniff
Referrer-Policy: no-referrer-when-downgrade
X-Proxy-By: nginx-projet-devops
Vary: Accept-Encoding
Content-Type: text/html
```

Quatre en-têtes de sécurité sont présents. L'en-tête `Server` affiche `nginx`
**sans numéro de version** : `server_tokens off` fonctionne.

### Test 10 — Gestion du 404

```powershell
curl.exe -s -o NUL -w "status=%{http_code}`n" http://localhost:8089/inexistant
```

```
404
```

Une route inconnue renvoie un 404 propre, sans exposer l'application.

### Test 11 — Santé du proxy

```powershell
curl.exe http://localhost:8089/nginx-health
```

```
nginx ok
```

Cet endpoint ne dépend d'aucun backend. Il permet de distinguer « Nginx est
mort » de « Nginx va bien mais les applications sont en panne » — distinction
essentielle en supervision.

> **Capture :** `captures/05_nginx_health.png`

### Récapitulatif des tests

| # | Test | Résultat attendu | Résultat obtenu | Statut |
|---|---|---|---|---|
| 1 | Page statique | 200 + HTML | 200 | ✅ |
| 2 | Proxy `/api/` | `{"message":"it works !"}` | Identique | ✅ |
| 3 | Endpoints via proxy | 4 réponses correctes | 4/4 | ✅ |
| 4 | Répartition de charge | Alternance api1/api2 | 6/6 parfait | ✅ |
| 5 | Failover | 0 erreur après arrêt d'api2 | 8/8 servies | ✅ |
| 6 | Limitation de débit | Rejet au-delà du seuil | 31 OK / 29 × 503 | ✅ |
| 7 | Compression gzip | Réduction significative | 2042 → 902 octets (−56 %) | ✅ |
| 8 | Endpoint sécurisé | 422 / 401 / 200 | Conforme | ✅ |
| 9 | En-têtes de sécurité | 4 en-têtes + version masquée | Conforme | ✅ |
| 10 | 404 | 404 propre | 404 | ✅ |
| 11 | Santé du proxy | `nginx ok` | Conforme | ✅ |

**11 tests sur 11 passés.**

---

## 6. Difficultés rencontrées et solutions

### 6.1 Le démon Docker n'était pas démarré

`docker info` renvoyait :

```
failed to connect to the docker API at npipe:////./pipe/dockerDesktopLinuxEngine
```

Le CLI Docker était installé mais le moteur ne tournait pas. Solution : lancer
Docker Desktop et attendre que le moteur Linux soit prêt (`docker info` doit
répondre avec la version du serveur). Un `docker compose up` lancé trop tôt
échoue avec la même erreur.

### 6.2 Ports 80, 8080 et 8088 déjà occupés

Trois services occupaient déjà ces ports sur la machine. Plutôt que d'arrêter des
services système, le port **8089** a été utilisé pour l'exposé public. La
configuration interne reste inchangée sur le port 80 : seul le mapping Docker
change. C'est un avantage du conteneur — le port interne d'une image est
indépendant du port publié sur l'hôte.

### 6.3 Nginx démarrait avant les applications

Sans `depends_on: condition: service_healthy`, Nginx démarrait en même temps que
les API et les premières requêtes renvoyaient `502 Bad Gateway` : le nom `api1`
n'était pas encore résolvable ou l'application n'écoutait pas encore. Solution :
un `healthcheck` sur chaque API, et `depends_on` avec la condition
`service_healthy`. Nginx attend désormais que les deux réplicas répondent
réellement avant de démarrer.

### 6.4 La répartition de charge était invisible

Les deux réplicas renvoyant exactement la même réponse, rien ne permettait de
vérifier que le répartiteur fonctionnait. Solution : ajout de l'endpoint
`/whoami` qui renvoie l'identifiant de l'instance, et de l'en-tête
`X-Upstream-Addr` qui expose l'adresse du backend choisi. La preuve devient
visible dans la réponse elle-même, sans consulter les journaux.

### 6.5 Le préfixe `/api` cassait les routes

Un `proxy_pass http://fastapi_backend;` sans réécriture transmettait
`/api/addition` tel quel, et FastAPI répondait 404 puisque sa route est
`/addition`. Solution : `rewrite ^/api/(.*)$ /$1 break;` avant le `proxy_pass`.
L'alternative — déclarer `proxy_pass http://fastapi_backend/;` avec une barre
finale — fonctionne aussi mais est moins lisible et se comporte différemment
selon la forme du `location`.

### 6.6 Alpine et les dépendances Python natives

L'image du TP4 (`python:3.10-alpine`) repose sur musl libc. Certaines dépendances
Python compilées échouent ou produisent des binaires instables. Le passage à
`python:3.12-slim` (Debian) supprime cette classe de problèmes pour un surcoût
d'image d'environ 30 Mo.

---

## 7. Hébergement : est-ce nécessaire ?

**Non. Ce projet n'a pas besoin d'hébergement.**

### 7.1 Pourquoi ce n'est pas nécessaire

Le sujet demande trois choses : du code sur GitLab/GitHub, un rapport avec
captures, et une mise en œuvre qui fonctionne. Aucune ne requiert un serveur
public.

L'ensemble tourne sur une machine locale avec Docker. N'importe qui — y compris
l'enseignante — peut cloner le dépôt et lancer la pile en deux commandes :

```powershell
git clone https://github.com/Marwen-Daoud/projet-devops-nginx.git
cd projet-devops-nginx
docker compose up -d --build
```

Puis ouvrir <http://localhost:8089/>. Le résultat est identique à celui des
captures. C'est reproductible, et c'est ce qui compte.

### 7.2 Ce que l'hébergement apporterait — et ce qu'il coûterait

Un hébergement public permettrait de montrer la pile sur une vraie URL, ce qui
est plus flatteur en démonstration. Mais il introduit trois problèmes que le
sujet n'exige pas de résoudre :

| Problème | Détail |
|---|---|
| **Coût** | Un VPS correct représente 5 à 10 € par mois. Non justifié pour un projet noté sur le code et le rapport. |
| **Sécurité** | Exposer un service sur Internet demande TLS, pare-feu, mises à jour. Une pile Docker mal configurée sur un VPS public est repérée et scannée en quelques heures. |
| **Travail hors sujet** | Configurer un domaine, un certificat, un reverse proxy en amont — c'est un autre sujet que la répartition de charge. |

### 7.3 Si l'hébergement devenait nécessaire

Deux cas le justifieraient : une démonstration en direct devant la classe, ou une
exigence explicite de l'enseignante. Dans ce cas, la marche à suivre serait :

1. Louer un VPS Linux (2 Go de RAM suffisent pour cette pile).
2. Y installer Docker et Docker Compose.
3. Cloner le dépôt et lancer `docker compose up -d`.
4. Ouvrir les ports 80 et 443 dans le pare-feu.
5. Ajouter un certificat TLS avec Certbot.
6. Pointer un nom de domaine vers l'IP du VPS.

La configuration Nginx du projet fonctionnerait telle quelle : seul le mapping
de port changerait (`80:80` au lieu de `8089:80`), et un bloc `listen 443 ssl`
serait ajouté pour la terminaison TLS.

**Conclusion sur ce point :** le projet est complet sans hébergement. Le dépôt
GitHub et le rapport constituent les livrables attendus.

---

## 8. Conclusion

### 8.1 Ce qui a été réalisé

Le sujet n° 9 est couvert dans son intégralité :

- **Présentation** du projet, du problème qu'il résout et du choix de Nginx
  (section 1).
- **Installation et configuration** de Nginx 1.27.5 en conteneur, avec une
  configuration découpée en deux niveaux (global / site) et validée par
  `nginx -t` (section 3).
- **Mise en œuvre pratique** d'un reverse proxy devant deux réplicas de
  l'application FastAPI des TP, avec répartition de charge `least_conn`,
  tolérance aux pannes, limitation de débit, compression et en-têtes de sécurité
  (section 4).
- **Tests** : 11 tests couvrant le fonctionnement nominal, la répartition, le
  failover, la limitation de débit, la compression et la sécurité. Tous passés
  (section 5).
- **Documentation** de chaque étape, avec les sorties réelles des commandes.

### 8.2 Ce que le projet démontre

Trois observations concrètes tirées des tests :

1. **La disponibilité ne coûte presque rien.** Arrêter un réplica n'a produit
   aucune erreur côté client. Deux conteneurs et trois lignes de configuration
   suffisent à supprimer un point de panne unique.
2. **La limitation de débit protège réellement l'application.** Les 29 requêtes
   rejetées n'ont jamais atteint FastAPI (`upstream=-` dans les journaux).
   L'application n'a pas eu à absorber le pic.
3. **Une politique de sécurité centralisée est plus fiable qu'une politique
   répartie.** Les en-têtes sont appliqués en un seul endroit, pour toutes les
   instances, sans dépendre de ce que chaque application implémente.

### 8.3 Limites et pistes d'approfondissement

- **Health-check passif uniquement.** Nginx Open Source ne fait pas de
  vérification active périodique ; il déduit l'état d'un backend de ses échecs.
  Un backend qui échoue lentement (réponses à 29 s) reste dans le pool jusqu'au
  timeout. Le health-check actif est une fonctionnalité NGINX Plus.
- **Backends déclarés statiquement.** Ajouter un troisième réplica impose de
  modifier la configuration et de recharger. La découverte dynamique de services
  (DNS, Consul, Kubernetes) résoudrait cela.
- **Pas de TLS.** Le projet tourne en HTTP. Ajouter HTTPS avec un certificat
  Let's Encrypt (via Certbot) serait l'étape suivante naturelle, et illustrerait
  la terminaison TLS.
- **Pas de cache de réponses.** `proxy_cache` réduirait la charge sur les
  backends pour les requêtes répétitives. Non pertinent ici (les réponses
  dépendent des paramètres), mais essentiel sur une API de lecture.

---

## Annexe — Arborescence du dépôt

```
projet-nginx/
├── app/
│   ├── __init__.py
│   └── main.py                  # application FastAPI (TP4 + /whoami)
├── nginx/
│   ├── nginx.conf               # configuration globale + upstream
│   ├── conf.d/
│   │   └── default.conf         # site : proxy, sécurité, limitation
│   └── html/
│       └── index.html           # page d'accueil statique
├── captures/                    # captures d'écran des tests
│   ├── 01_page_accueil_nginx.png
│   ├── 02_proxy_api_root.png
│   ├── 03_whoami_api1.png
│   ├── 04_proxy_addition.png
│   ├── 05_nginx_health.png
│   └── preuves_console.txt
├── scripts/
│   ├── test_load_balancing.ps1  # script de test automatisé
│   └── build_docx.py            # génération de ce rapport
├── logs/                        # journaux Nginx (volume)
├── Dockerfile                   # image de l'application
├── docker-compose.yml           # pile : api1 + api2 + nginx
├── requirements.txt
├── .gitignore
├── .dockerignore
└── README.md
```

### Commandes essentielles

```powershell
# Démarrer la pile
docker compose up -d --build

# État
docker compose ps

# Valider la configuration Nginx
docker exec projet-nginx nginx -t

# Recharger à chaud
docker exec projet-nginx nginx -s reload

# Journaux en direct
docker compose logs -f nginx

# Test de répartition de charge
.\scripts\test_load_balancing.ps1

# Arrêter
docker compose down
```

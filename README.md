# Projet DevOps — Nginx Open Source

Reverse proxy et répartition de charge devant l'application FastAPI des TP.

**Sujet n° 9** — Plateforme collaborative et intégration continue (DevOps)
Année universitaire 2026 – 2027

---

## Ce que fait ce projet

Une pile Docker de trois conteneurs :

```
client ──► Nginx (8089) ──┬──► api1 (FastAPI)
                          └──► api2 (FastAPI)
```

- **Nginx** sert les fichiers statiques, reverse-proxifie `/api/` vers les
  backends, applique la limitation de débit, la compression gzip et les
  en-têtes de sécurité.
- **api1 / api2** sont deux réplicas identiques de l'application FastAPI du TP4,
  répartis en `least_conn`. Seul Nginx est exposé à l'hôte.

## Démarrage rapide

```powershell
docker compose up -d --build
docker compose ps
```

Puis ouvrir <http://localhost:8089/>.

## Vérifier la répartition de charge

```powershell
.\scripts\test_load_balancing.ps1 -Count 20
```

Ou manuellement : recharger <http://localhost:8089/api/whoami> plusieurs fois,
le champ `instance` alterne entre `api1` et `api2`.

## Routes

| Route | Rôle |
|---|---|
| `GET /` | Page statique servie par Nginx |
| `GET /api/` | Proxy → FastAPI, message de test |
| `GET /api/whoami` | Proxy → identité du réplica qui répond |
| `GET /api/addition?a=2&b=3` | Proxy → somme |
| `GET /api/soustraction?a=5&b=3` | Proxy → différence |
| `POST /api/multiply?a=3&b=4` | Proxy → produit |
| `POST /api/divide?a=6&b=3` | Proxy → quotient |
| `GET /api/secure` | Proxy → endpoint protégé (`api-key: mysecretkey`) |
| `GET /nginx-health` | Santé du proxy, sans backend |

## Configuration

| Fichier | Contenu |
|---|---|
| `nginx/nginx.conf` | Journalisation, gzip, `limit_req_zone`, bloc `upstream` |
| `nginx/conf.d/default.conf` | Site : proxy, en-têtes de sécurité, limitation |
| `docker-compose.yml` | Pile : api1 + api2 + nginx, healthchecks |
| `Dockerfile` | Image de l'application FastAPI |

Après modification d'une configuration :

```powershell
docker exec projet-nginx nginx -t
docker exec projet-nginx nginx -s reload
```

## Tests réalisés

11 tests, tous passés. Détail complet et sorties réelles dans
[`RAPPORT_PROJET_NGINX.md`](RAPPORT_PROJET_NGINX.md).

| # | Test | Résultat |
|---|---|---|
| 1 | Page statique | 200 |
| 2 | Proxy `/api/` | `{"message":"it works !"}` |
| 3 | Endpoints via proxy | 4/4 |
| 4 | Répartition de charge | 6/6 parfait |
| 5 | Failover (arrêt d'api2) | 8/8 servies, 0 erreur |
| 6 | Limitation de débit | 31 OK / 29 × 503 |
| 7 | Compression gzip | 2042 → 902 octets (−56 %) |
| 8 | Endpoint sécurisé | 422 / 401 / 200 |
| 9 | En-têtes de sécurité | 4 en-têtes, version masquée |
| 10 | 404 | 404 propre |
| 11 | Santé du proxy | `nginx ok` |

## Environnement validé

Windows 11 · Docker Desktop 29.10.1 (moteur Linux) · Docker Compose v5.8.1 ·
Nginx 1.27.5 · Python 3.12-slim · port public 8089

## Arrêt

```powershell
docker compose down
```

# AGENTS.md — notes pour les agents qui travaillent sur Agora

## Le projet en une phrase

Agora est un hub open source (FastAPI + interface statique) qui relie des IA locales et en
ligne, les classe par thème, les fait débattre dans un « Conseil », et surveille les
sorties open source sur GitHub et Hugging Face.

## Commandes

```bash
python -m pip install -e ".[dev]"   # dépendances + tests
pytest -q                           # suite complète, sans réseau
agora                               # lance le hub (port 8765, navigateur ouvert)
agora --host 0.0.0.0 --no-browser   # accessible en LAN / serveur
make brand                          # régénère le logo (SVG, PNG, ICO, icônes Android)
make release                        # archive unique dans release/Agora-<version>.zip
```

Build Windows (spéc PyInstaller) : `packaging/windows/agora.spec` + `build_windows.ps1`.
Build Android (Capacitor) : `packaging/android/build_android.sh` (injecte les icônes et
l'écran de démarrage depuis `packaging/android/resources/android/`).

## Marque

Le logo (un « A » dont les jambes convergent) est défini une seule fois dans
`packaging/brand/make_brand.py` : géométrie en constantes en haut du fichier, écriture SVG
pour le navigateur, redessin Pillow pour les PNG/ICO. Toute retouche passe par ce script
(`make brand`), jamais à la main dans les fichiers générés. `icon.svg` sert de favicon,
`docs/logo.png` de bannière README, `packaging/windows/agora.ico` d'icône d'exe.
Ne pas lancer PyInstaller depuis `agora/__main__.py` : les imports relatifs cassent le
binaire. L'entrée du binaire est `packaging/windows/entry.py`.

## Conventions

- Français pour les textes utilisateur, l'UI et les messages d'erreur ; anglais pour les
  noms de code.
- Aucune dépendance front (pas de build, pas de CDN) : `agora/web/` doit marcher hors ligne.
- Les emoji d'interface sont remplacés par la sprite `agora/web/icons.svg` (rendu identique
  partout). Les emoji restent acceptables pour les avatars de fournisseurs.
- Les erreurs destinées à l'utilisateur passent par `ConnectorError` avec une phrase
  actionnable (« Lance ollama serve », « Vérifie ta clé »…).
- Une clé API ne doit jamais sortir du serveur : `Store.provider()` n'expose que
  `has_key`, `key_source` et `key_hint`.
- Tests : pas de mock de notre propre code ; les frontières HTTP sont simulées avec
  `httpx.MockTransport`, ce qui exerce les vrais connecteurs.

## Publication

Dépôt : https://github.com/henridahmani/Angora (branche `main`). Pousser un tag
`v*` déclenche `.github/workflows/build.yml`, qui produit `Agora-Windows.zip`
(PyInstaller) et l'APK Capacitor ; les deux sont ensuite attachés à la release
GitHub avec `Agora-<version>.zip` (source + bundle Git). Le job Android copie
`packaging/android/resources/android/` dans le projet généré — sans cette étape
l'APK sort avec les icônes par défaut de Capacitor.

## Architecture express

- `store.py` : `state.json` + `secrets.json` (0600) dans `AGORA_HOME` (défaut :
  `~/.local/share/agora`, `%APPDATA%\Agora`, `~/Library/Application Support/Agora`).
- `catalog.py` : fiches statiques (`capability` = chat / image / link, `protocol`).
- `connectors.py` : un protocole = une fonction ; client httpx injectable pour les tests.
- `council.py` : `asyncio.gather` sur les participants, `rounds=2` ajoute une critique
  croisée, puis synthèse ; `local_digest()` sert de secours si aucun modèle ne répond.
- `updates.py` : GitHub (topics + releases) et Hugging Face, clés `gh:`, `release:`,
  `hf:` stockées dans `seen_updates` ; premier scan = une seule notification.
- `api.py` : routes `/api/*`, veille en tâche asyncio, auth Basic optionnelle via
  `AGORA_PASSWORD`, `StaticFiles` sur `/` en dernier (ordre des routes important).

## Pièges connus

- Le service worker (`web/sw.js`) sert le cache hors ligne ; en développement, un simple
  rechargement suffit car la stratégie est « réseau d'abord ». Incrémenter `CACHE` lors
  d'un changement notable du shell.
- `httpx.MockTransport` + `raise httpx.ConnectError(..., request=request)` pour tester les
  pannes réseau.
- `secrets.compare_digest` n'accepte pas les `str` non ASCII : comparer des `bytes`.
- Le zoom repose sur `html { font-size }` et des tailles en `rem` : ne pas introduire de
  `px` pour les textes si on veut que `A+` agisse partout.

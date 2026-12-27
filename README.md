<p align="center">
  <img src="docs/logo.png" alt="Agora — les IA réunies" width="600">
</p>

# Agora — les IA réunies

Agora est un hub **open source** qui rassemble tes intelligences artificielles au même
endroit : celles qui tournent **chez toi** (Ollama, LM Studio, Stable Diffusion) et celles
qui sont **en ligne** (ChatGPT, Claude, Gemini, Perplexity, Mistral, Groq, OpenRouter,
Hugging Face, OpenHands…).

Une seule interface, légère et ludique : on cherche par thème, on connecte une IA en
collant une clé, et on peut faire travailler **plusieurs IA sur le même projet** — elles
répondent, se critiquent, puis une synthèse tranche.

Tout est local : tes clés API ne quittent jamais ta machine, et aucune donnée n'est
envoyée à un serveur Agora (il n'y en a pas).

## Télécharger

| Pour | Fichier | Comment |
| --- | --- | --- |
| **Windows 10/11** | **[Agora.exe](https://github.com/henridahmani/Angora/releases/latest/download/Agora.exe)** (17 Mo) | Double-clic, rien à installer. Si Windows affiche « Windows a protégé votre PC » : *Informations complémentaires* → *Exécuter quand même* (l'exécutable n'est pas signé). |
| **Android 8+** | **[Agora.apk](https://github.com/henridahmani/Angora/releases/latest/download/Agora.apk)** (4 Mo) | Ouvre le lien depuis le téléphone, autorise l'installation de sources inconnues. L'app demande ensuite l'adresse de ton hub. |

La page [Releases](https://github.com/henridahmani/Angora/releases/latest) propose aussi
`Agora-Windows.zip` (exe + notice + licence) et l'archive complète du projet.

---

## Ce qu'Agora fait

| Besoin | Réponse dans Agora |
| --- | --- |
| Interface simple et ludique | Cartes colorées par thème, avatars, animations discrètes |
| Loupe / police adaptable | Boutons `A−` / `A+` (85 % → 170 %), mode loupe `Ctrl+L` qui suit la souris |
| Mode clair / sombre | Bouton lune/soleil, ou « automatique » selon le système |
| Connecter une IA en un clic | « Connecter » → colle la clé (ou l'URL d'un serveur compatible OpenAI) |
| Classer les IA par thème | Menus Texte, Image, Vidéo, Audio, Code, Local, Mes IA |
| Plusieurs IA sur un projet | Le **Conseil** : réponses en parallèle, critique croisée, synthèse |
| Veille automatique | Scan de GitHub et Hugging Face, recherche des nouveaux modèles open source |
| Notifications | Cloche + messages à chaque nouveauté trouvée ou mise à jour |
| Local **et** en ligne | Même application : sur ton PC, sur ton réseau, ou hébergée en Docker |
| Windows et Android | `Agora.exe` (Python embarqué) et application Android / PWA |

Agora ne fournit pas de modèle : c'est le hub qui relie ceux que tu choisis. La
trentaine de fiches du catalogue indiquent où obtenir une clé, et les moteurs locaux
fonctionnent sans clé ni internet.

---

## Démarrage rapide

### 1. Avec Python (le plus simple)

```bash
git clone <ton-depot> agora && cd agora
python -m pip install -e .
agora
```

L'interface s'ouvre sur <http://localhost:8765>. Options utiles :

```bash
agora --port 9000            # autre port
agora --host 0.0.0.0         # accessible depuis le téléphone (même Wi-Fi)
agora --data-dir ./mes-donnees
agora --no-browser
```

### 2. Avec Docker (pour l'héberger en ligne)

```bash
AGORA_PASSWORD="un-mot-de-passe-solide" docker compose up -d
```

Le hub est alors sur <http://localhost:8765>, données conservées dans le volume
`agora-data`.

### 3. Avec l'exécutable Windows

Double-clique sur `Agora.exe` : le serveur démarre et le navigateur s'ouvre. Aucun
Python à installer. Voir [Applications Windows et Android](#applications-windows-et-android)
pour compiler le tien.

---

## Brancher une IA

1. Ouvre le catalogue, choisis une carte (par exemple **ChatGPT (OpenAI)**).
2. Clique sur **Connecter**.
3. Colle la clé API (le lien « Obtenir une clé » ouvre la bonne page), ajuste le modèle
   si besoin, puis **Enregistrer** ou **Tester**.

La clé est écrite dans `secrets.json` (droits `600`) du dossier de données :

| Système | Dossier |
| --- | --- |
| Windows | `%APPDATA%\Agora` |
| macOS | `~/Library/Application Support/Agora` |
| Linux | `~/.local/share/agora` |

Tu peux aussi passer par des variables d'environnement, qui ont la priorité :
`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `PERPLEXITY_API_KEY`,
`MISTRAL_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`, `DEEPSEEK_API_KEY`, `HF_TOKEN`,
`OPENHANDS_API_KEY`, `CODESTRAL_API_KEY`.

### Les IA locales (sans clé, sans internet)

```bash
# Ollama
ollama pull llama3.2
ollama serve
```

Agora parle déjà à `http://localhost:11434` : ouvre **Ollama (local)** → *Discuter*.
Même principe pour **LM Studio** (serveur local sur le port 1234) et pour tout serveur
compatible OpenAI que tu héberges (`llama.cpp`, vLLM…). En image, **Stable Diffusion
WebUI** (lancé avec `--api`) et **ComfyUI** sont proposés.

### Les IA « site officiel »

Certaines fiches (Runway, Suno, Midjourney, ElevenLabs, Whisper…) ouvrent simplement le
site officiel : Agora les classe et les garde à portée de clic, sans inventer d'API.

---

## Le Conseil : plusieurs IA sur le même projet

1. Onglet **Conseil**, sélectionne deux IA ou plus.
2. Écris la question, coche éventuellement **deuxième tour** (les IA lisent les réponses
   des autres et s'améliorent).
3. Choisis un **président de séance** (ou laisse « automatique »).
4. **Lancer le conseil** : chaque réponse s'affiche, puis la synthèse (accords,
   divergences, recommandation).

Chaque conseil est archivé dans **Projets**, exportable en Markdown. Si aucune IA ne peut
présider, Agora produit une synthèse locale honnête plutôt que d'échouer.

---

## Veille et notifications

Agora interroge trois sources publiques :

- les dépôts GitHub récents par thème (`topic:llm`, `topic:text-to-image`…) ;
- les dernières versions des projets suivis (Ollama, llama.cpp, vLLM, ComfyUI, OpenHands…) ;
- les modèles qui montent sur Hugging Face.

Chaque découverte devient une **notification** (cloche en haut à droite). La veille est
lancée automatiquement toutes les 6 à 72 h selon tes réglages, et peut être forcée avec
**Nouveautés → Scanner maintenant**. Au tout premier scan, Agora installe la veille sans
inonder la cloche : un seul message récapitulatif.

`GITHUB_TOKEN` est optionnel mais évite les limites de l'API GitHub.

---

## Confort d'usage

- **Thème** : bouton 🌙/☀️ dans la barre, ou *Réglages → Thème → Automatique*.
- **Taille du texte** : `A−` / `A+` (toute l'interface grandit) ou le curseur des réglages.
- **Mode loupe** : bouton loupe ou `Ctrl+L` ; une lentille grossissante suit la souris.
- **Recherche** : `Ctrl+K` met le curseur dans la recherche.
- **Mobile** : menu latéral, mise en page adaptée, installable comme application.
- Sans réseau, un bandeau le signale : seules les IA locales répondent.

---

## Applications Windows et Android

### Windows (`Agora.exe`)

Sur une machine Windows avec Python 3.10+ :

```powershell
powershell -ExecutionPolicy Bypass -File packaging\windows\build_windows.ps1
```

Le script crée `dist\Agora.exe` et `release\Agora-Windows.zip` (exécutable + notice).
Le workflow `.github/workflows/build.yml` produit la même archive automatiquement sur un
runner Windows, sans avoir Python chez toi.

### Android

Deux façons :

1. **PWA** (aucun APK) : ouvre le hub dans Chrome sur Android, puis
   *menu → Ajouter à l'écran d'accueil*. L'interface se comporte comme une application.
2. **APK** : l'application Android d'Agora est un lanceur qui se connecte à ton hub.

```bash
cd packaging/android
./build_android.sh          # nécessite Node 20+, JDK 21 et le SDK Android
# → release/Agora-Android-debug.apk
```

Au premier lancement, saisis l'adresse du hub (`http://192.168.1.20:8765` sur le même
Wi-Fi, ou l'adresse de ton serveur en ligne). Les clés API restent sur le hub, pas sur le
téléphone.

### Le « fichier compressé »

```bash
make zip      # release/agora-1.0.0-source.zip (code source complet)
```

---

## Mettre Agora en ligne

Agora fonctionne à l'identique en local et en ligne : c'est un serveur web.

```bash
AGORA_PASSWORD="mot-de-passe" agora --host 0.0.0.0
```

- `AGORA_PASSWORD` active une authentification HTTP (le navigateur la demande) : à
  utiliser **impérativement** dès que le hub sort de ta machine.
- Place-le derrière un reverse proxy HTTPS (Caddy, Nginx, Cloudflare Tunnel, Tailscale
  Funnel) plutôt que d'exposer le port brut.
- Le port par défaut est `8765` ; le serveur choisit un port libre si celui-ci est pris.
- Pour un déploiement Docker : `docker compose up -d` avec `AGORA_PASSWORD` défini.

Sans mot de passe, quiconque atteint l'URL peut utiliser tes clés : Agora écoute donc
sur `127.0.0.1` par défaut.

---

## Vie privée

- Aucune télémétrie, aucun compte Agora, aucune régie.
- Les clés ne sont jamais renvoyées au navigateur (seuls les 4 derniers caractères
  peuvent apparaître comme repère).
- Les conversations et projets restent dans `state.json` sur ta machine.
- Les seuls appels sortants sont ceux que tu déclenches : ton fournisseur d'IA et, pour
  la veille, l'API publique de GitHub et Hugging Face.

---

## Développement

```bash
python -m pip install -e ".[dev]"
pytest -q                 # 60 tests, sans réseau (transports HTTP simulés)
agora --reload            # rechargement à chaud
```

Structure :

```
agora/
  api.py         routes FastAPI, authentification optionnelle, veille planifiée
  catalog.py     catalogue des IA (thèmes, protocoles, liens)
  connectors.py  appels HTTP : OpenAI, Anthropic, Gemini, Ollama, images, erreurs traduites
  council.py     le Conseil (fan-out, critique croisée, synthèse, secours local)
  updates.py     veille GitHub + Hugging Face, dédoublonnage, notifications
  store.py       persistance locale (réglages, clés, projets, notifications)
  web/           interface (HTML/CSS/JS sans build, PWA, icônes SVG)
packaging/       Windows (PyInstaller) et Android (Capacitor)
tests/           catalogue, connecteurs, conseil, veille, API, stockage
```

Ajouter une IA au catalogue : une entrée dans `agora/catalog.py` suffit si son API est
compatible OpenAI, Anthropic, Gemini ou Ollama. Sinon, `connectors.py` contient un
`protocol` à ajouter (une fonction, quelques lignes) et le test correspondant.

---

## Licence

MIT — voir [LICENSE](LICENSE). Fais-en bon usage, et garde tes clés pour toi.

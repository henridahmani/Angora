#!/usr/bin/env bash
# Construit l'APK Android d'Agora (icônes et écran de démarrage inclus).
# Prérequis : Node 20+, JDK 21, Android SDK (ANDROID_HOME).
set -euo pipefail

cd "$(dirname "$0")"
ROOT="$(cd ../.. && pwd)"
RES="android/app/src/main/res"

echo "1/5 - Dépendances JavaScript"
npm install --no-audit --no-fund

echo "2/5 - Projet Android (une seule fois)"
if [ ! -d "android" ]; then
  npx cap add android
fi

echo "3/5 - Synchronisation de l'interface"
npx cap sync android

echo "4/5 - Icônes, icône adaptative et écran de démarrage"
if [ -d "resources/android" ]; then
  for source in resources/android/*/; do
    name="$(basename "$source")"
    mkdir -p "$RES/$name"
    cp -Rf "$source." "$RES/$name/"
  done
fi

echo "5/5 - Compilation de l'APK"
(
  cd android
  chmod +x ./gradlew
  ./gradlew assembleDebug
)

APK="android/app/build/outputs/apk/debug/app-debug.apk"
if [ -f "$APK" ]; then
  mkdir -p "$ROOT/release"
  cp "$APK" "$ROOT/release/Agora-Android-debug.apk"
  echo "APK prêt : $ROOT/release/Agora-Android-debug.apk"
else
  echo "APK introuvable, regarde la sortie Gradle ci-dessus." >&2
  exit 1
fi

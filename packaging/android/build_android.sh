#!/usr/bin/env bash
# Construit un APK de debug pour Android.
# Prérequis : Node 20+, JDK 21, Android SDK (ANDROID_HOME), Gradle fourni par Capacitor.
set -euo pipefail

cd "$(dirname "$0")"
ROOT="$(cd ../.. && pwd)"

echo "1/4 - Dépendances JavaScript"
npm install

echo "2/4 - Projet Android (une seule fois)"
if [ ! -d "android" ]; then
  npx cap add android
fi

echo "3/4 - Synchronisation de l'interface"
npx cap sync android

echo "4/4 - Compilation de l'APK"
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

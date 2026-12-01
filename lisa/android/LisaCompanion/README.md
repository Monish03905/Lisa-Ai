# Lisa Companion (Android)

Kotlin/Jetpack Compose companion for the Lisa desktop agent.

## Status

Source-only reference implementation. It has **not** been compiled or run on a
device/emulator in this repository; there is no APK and no CI for it. Treat it
as a starting point and expect to fix Gradle versions for your Android Studio.

## What it does

- Pair with the laptop hub using a `lisa://pair?host=…&port=…&code=…` link or
  by typing host/port/code.
- Store the device token with Android Keystore-backed EncryptedSharedPreferences.
- Long-poll `GET /messages` for reports, task updates and reminders; the laptop
  hub keeps an offline queue so nothing is lost while the phone is away.
- Foreground microphone service (`MicService`) that only runs while the user
  starts it and always shows a notification. It does not bypass OS restrictions.

Transport is authenticated HTTP JSON long-polling (not WebSocket yet). The hub
is loopback-only by default; to reach it from a phone on your LAN set
`DEVICE_HUB_HOST=0.0.0.0` on the laptop and open the firewall port, understanding
that anyone on the network can reach `/pair` until the code expires.

## Build

```bash
cd android/LisaCompanion
# Requires Android Studio / Gradle 8.7+ and JDK 17
./gradlew :app:assembleDebug
```

## Laptop side

In Lisa: `pair my phone` prints a pairing link/code, `device status` lists paired
devices, and `send report to my phone` queues a message for every paired device.

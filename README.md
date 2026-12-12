# Sunshare Glory für Home Assistant – mit Boost-Laden und Boost-Automatik

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/) ![Version](https://img.shields.io/badge/Version-1.0.1-green) ![Lizenz](https://img.shields.io/badge/Lizenz-AGPL--3.0-blue)

Eine Home-Assistant-Integration für den **Sunshare Glory** (Mikrowechselrichter mit Speicher fürs Balkonkraftwerk).
Sie liest alle wichtigen Werte aus der Sunshare-Cloud, steuert die **Ausgangsleistung** und kann – als erste Integration – das **Boost-Laden** schalten: Der Glory lädt dann zusätzlich aus dem Netz bzw. aus dem Überschuss deiner anderen Anlage.
Dazu kommt eine eingebaute **Boost-Automatik**, die bei Überschuss selbst startet und sicher wieder beendet.

👉 Ausführliche Anleitung auf Deutsch: **[bjoernsyoutubewelt.de/energie/sunshare-glory-home-assistant/](https://bjoernsyoutubewelt.de/energie/sunshare-glory-home-assistant/)**

> ⚠️ Inoffiziell. Die Integration nutzt die nicht dokumentierte Cloud-Schnittstelle der Sunshare-App. Sunshare kann sie jederzeit ändern. Nutzung auf eigenes Risiko.

## Was die Integration kann

| Entität | Beschreibung |
|---|---|
| Sensoren | PV-Eingang (gesamt und je String), Ausgangsleistung, Batterieleistung, Hausverbrauch, Netzleistung, Ladezustand, Batterietemperatur, Restenergie, Ertrag heute, Gesamtertrag, CO₂, Lade-/Entladegrenze, Status |
| `number` Ausgangsleistung | Feste Ausgangsleistung 0 … 800 W (bzw. Ländergrenze) |
| `switch` Boost-Laden | Boost von Hand starten und beenden |
| `switch` Boost-Automatik | Schaltet die eingebaute Automatik an/aus (bleibt nach Neustart erhalten) |
| `binary_sensor` Lädt per Boost aus dem Netz | An, solange der Glory wirklich aus dem Netz lädt |

## So funktioniert Boost-Laden beim Glory

Herausgefunden im Praxisbetrieb:

- Boost ist in der Cloud die **Betriebsart 2** (`emsStrategyType 2`) mit Ausgangsleistung 0 W – genau wie in der App.
- **Jeder neue Wert für die Ausgangsleistung beendet einen laufenden Boost.** Steuerst du die Ausgangsleistung mit einer eigenen Automation, muss sie während des Boosts pausieren (Tipp: Bedingung „Lädt per Boost aus dem Netz = aus“).
- Die Cloud braucht **bis zu 2 Minuten**, bis der Glory nach dem Befehl tatsächlich lädt.
- Am sichersten erkennt man einen laufenden Boost an der **Netzleistung des Glory über 50 W**.
- Beim Beenden stellt die Integration die Ausgangsleistung von vorher wieder her.

## Die Boost-Automatik

Einstellbar unter *Einstellungen → Geräte & Dienste → Sunshare Glory → Konfigurieren*:

| Option | Standard | Bedeutung |
|---|---|---|
| Messwert am Hausanschluss | – | Dein Netz-Sensor (z. B. Shelly 3EM, Stromzähler-Lesekopf), alternativ ein Überschuss-Sensor |
| Sensor misst Netzleistung | an | an = negativ heißt Einspeisung; aus = positiver Überschuss-Sensor |
| Boost starten ab Überschuss | 600 W | |
| Überschuss muss so lange anliegen | 5 min | verhindert Starts bei kurzen Sonnenlücken |
| Nur starten unter Ladestand | 95 % | |
| Boost beenden bei Ladestand | 100 % | gilt auch für einen in der App gestarteten Boost |
| Beenden bei Netzbezug über | 150 W | |
| Netzbezug muss so lange anliegen | 120 s | |
| Mindestlaufzeit des Boosts | 150 s | am Anfang braucht der Glory Zeit, die Last zu übernehmen |
| Sperrzeit nach dem Beenden | 15 min | gegen ständiges An und Aus |
| Wartezeit auf Reaktion | 120 s | reagiert der Glory nicht, gibt es ein Ereignis `no_response` |

### Benachrichtigungen

Die Automatik löst das Ereignis `sunshare_glory_boost` aus (`type`: `started`, `stopped`, `no_response`; `reason`: `ueberschuss`, `voll`, `kein_ueberschuss`, `manuell`, `keine_reaktion`; dazu `soc`). Beispiel:

```yaml
triggers:
  - trigger: event
    event_type: sunshare_glory_boost
actions:
  - action: notify.notify
    data:
      title: "Glory Boost: {{ trigger.event.data.type }}"
      message: "Grund: {{ trigger.event.data.reason }}, Ladestand {{ trigger.event.data.soc }} %"
```

## Installation

**Über den Marketplace (Home Assistant 2026.11 und neuer, früher HACS):**

1. *Einstellungen → Marketplace* öffnen, oben rechts **„Über Link hinzufügen“** wählen.
2. `https://github.com/bgoetze32-afk/ha-sunshare-glory` eingeben, Kategorie **Integration**.
3. **Sunshare Glory** herunterladen.
4. *Einstellungen → Geräte & Dienste → Integration hinzufügen → Sunshare Glory* und mit den Zugangsdaten der Sunshare-App anmelden.

**Von Hand:** Den Ordner `custom_components/sunshare_glory` nach `/config/custom_components/` kopieren und Home Assistant neu starten.

### Tipp: zweites Konto

Sunshare erlaubt pro Konto nur eine Anmeldung gleichzeitig. Meldet sich die Integration an, fliegt die Handy-App raus und umgekehrt. Lege in der App ein **zweites Konto** an, **teile** den Glory damit und nutze dieses Konto in Home Assistant.

## Datenschutz

Die Zugangsdaten bleiben in deinem Home Assistant. In den Diagnosedaten werden E-Mail, Passwort, Seriennummer und Geräte-ID geschwärzt.

## Herkunft und Lizenz

Die Kommunikation mit der Sunshare-Cloud basiert auf dem Reverse Engineering von
[DelphiXE5/homeassistant-sunshare](https://github.com/DelphiXE5/homeassistant-sunshare) – vielen Dank!
Diese Integration ist eine eigenständige Weiterentwicklung mit Boost-Steuerung, Boost-Automatik, Tests und deutscher Oberfläche.
Lizenz: **GNU AGPL-3.0**, wie das Ursprungsprojekt.

---

### English (short)

Home Assistant integration for the **Sunshare Glory** micro inverter with battery: sensors, output power control, **boost charging** (`emsStrategyType 2`) and a built-in **auto boost** that starts on surplus and stops when full or when the house draws from the grid. Install via Marketplace/HACS as a custom repository. Based on the API work of DelphiXE5/homeassistant-sunshare, AGPL-3.0.

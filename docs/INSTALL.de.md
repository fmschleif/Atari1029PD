# Installation unter Linux

Atari1029PD verbindet einen Atari 1029 über Lothareks **10502PC/SIO2PC-USB** direkt mit Linux. Ein Atari-Rechner ist nicht nötig. Enthalten sind ein CUPS-2-Treiber und Werkzeuge für Text, Bilder und PDF-Seiten.

## Voraussetzungen

Getestet: Ubuntu 24.04, CUPS 2.4, Python 3.12 und eine neuere Lotharek-Adapterrevision. Der Installer verwendet die Debian/Ubuntu-Verzeichnisse und systemd/udev. Andere Distributionen oder frühe Adapter mit invertierter RTS-Leitung sind nicht physisch geprüft; der CUPS-Backend unterstützt derzeit die neuere Leitungspolarität.

Nur Adapter und Drucker am SIO-Bus anschließen. Atari-Rechner, FujiNet und andere SIO-Geräte trennen. SIO-Kabel bei ausgeschalteten Geräten umstecken, Papier und Farbband einlegen.

## Pakete und Quellcode

```sh
sudo apt update
sudo apt install git build-essential pkg-config libftdi1-2 libusb-1.0-0-dev \
  python3-pil python3-serial poppler-utils cups cups-client cups-filters \
  cups-filters-core-drivers acl

git clone https://github.com/fmschleif/Atari1029PD.git
cd Atari1029PD
make check PYTHON=/usr/bin/python3
/usr/bin/python3 tools/test_cups_pipeline.py
./atari1029pd devices
```

Die Prüfungen arbeiten mit simuliertem SIO und drucken nichts. `devices` liest nur Systeminformationen. Der Modusumschalter wird auf dem Zielrechner aus Quellcode gebaut; das Repository enthält kein fertig kompiliertes Programm.

## Einrichten

```sh
sudo /usr/bin/python3 tools/install_cups.py --install
```

Genau ein passender Adapter wird automatisch erkannt. Der normale Benutzer wird aus `SUDO_USER` übernommen. Bei Bedarf beides ausdrücklich angeben:

```sh
sudo /usr/bin/python3 tools/install_cups.py --install \
  --desktop-user DEIN_BENUTZER --serial DEINE_ADAPTER_SERIENNUMMER
```

Installiert werden eine root-eigene Laufzeit unter `/opt/Atari1029PD`, CUPS-Filter und Backend, eine Druckerbeschreibung sowie eine auf die Adapter-Seriennummer begrenzte USB-Regel. Der Dienst läuft mit den Rechten der CUPS-Gruppe `lp`; das Backend benötigt keine Rootrechte. Protokolle liegen unter `/var/log/atari1029pd` und sind für den ausgewählten Benutzer zugänglich.

Die Warteschlange **Atari1029** wird angelegt, ohne Netzwerkfreigabe und ohne den Standarddrucker zu ändern. Es wird kein Testdruck gestartet. Existiert schon eine andere Warteschlange dieses Namens, diese vorher umbenennen. Eine vorhandene USB-Regel wird für den Rückbau gesichert.

**Danach den Adapter USB-seitig abziehen und wieder einstecken.**

```sh
lpstat -p Atari1029 -v
./atari1029pd status --execute
lp -d Atari1029 -o page-ranges=1 examples/pdf-test.pdf
```

Erwarteter Status: `00001429`. Status sendet keine Druckdaten, setzt aber Druckereinstellungen zurück. Nicht während eines anderen Druckauftrags abfragen.

## Aus GIMP und anderen Anwendungen drucken

Im Druckdialog **Atari1029** wählen. Standard sind Dithering, Kompaktmodus und Hochformat. Im GIMP-Druckdialog ebenfalls Hochformat wählen; ausdrücklich gewählte Anwendungseinstellungen können die Vorgabe übersteuern.

Farben werden in Graustufen und schwarze Punktmuster umgesetzt. Die Vorschau der Anwendung kann trotzdem farbig bleiben. Der Treiber passt PDF-Seiten in ein Feld von maximal 180 × 270 mm ein. Im Kompaktmodus werden danach weiße Außenränder entfernt; es folgt kein Vorschub auf eine volle Seite. Bei etwa 60 × 63 Punkten pro Zoll gehen sehr kleine Schrift und feine Details verloren. Große Bilder werden verkleinert, nicht automatisch als Poster aufgeteilt.

Eine Kopie pro Auftrag, maximal 50 PDF-Seiten. Für erhaltene Ränder und Seitenvorschub:

```sh
lp -d Atari1029 -o ContentLayout=Page dokument.pdf
```

Der A4-Vorschub ist auf 7-Punkt-Streifen gerundet, etwa 296,33 mm. Bei langen Endlosformularen kann Nachjustieren nötig sein. Der Drucker meldet nicht, ob Papier eingelegt ist.

## Vorschau ohne Druck

```sh
./atari1029pd image bild.png --width-mm 150 --method dither
./atari1029pd pdf dokument.pdf --page 1
```

Die Vorschau `preview.png`, das exakte Raster und die Protokolle stehen im ausgegebenen Laufordner. Erst `--execute` aktiviert die Hardware. `--mock` simuliert den Versand.

## Aktualisieren und entfernen

Vor einem Update offene Aufträge mit `lpstat -o Atari1029` prüfen und einen fehlgeschlagenen/teilweise gedruckten Auftrag bewusst abbrechen. Dann:

```sh
git pull --ff-only
make check PYTHON=/usr/bin/python3
sudo /usr/bin/python3 tools/install_cups.py --install
```

Der Installer aktualisiert die separate Systemkopie und verweigert ein Update bei wartenden Aufträgen. Protokolle bleiben erhalten.

Entfernen, nachdem offene Aufträge geprüft und beendet wurden:

```sh
sudo /usr/bin/python3 tools/uninstall_cups.py --uninstall
```

Die Warteschlange und die Projekt-Systemdateien werden entfernt; eine vorherige USB-Regel wird wiederhergestellt. Druckprotokolle und gemeinsame Sperrdateien bleiben erhalten. Danach USB neu verbinden. Gemeinsam verwendete Systempakete und andere Drucker werden nicht entfernt.

## Fehler

Bei einem Backendfehler hält die Warteschlange an. Nicht einfach erneut aktivieren: Der Auftrag könnte teilweise schon gedruckt sein.

```sh
lpstat -o Atari1029
cancel Atari1029-AUFTRAGSNUMMER
cupsenable Atari1029
```

Papier prüfen und einen neuen Auftrag bewusst senden. Details unter `/var/log/atari1029pd`, gegebenenfalls `journalctl -u cups -n 80 --no-pager` und `/var/log/cups/error_log`.

Nach USB-/Berechtigungsänderungen den Adapter neu verbinden. Falls gedreht wird:

```sh
lpoptions -p Atari1029 -o pdftopdfAutoRotate=false -o orientation-requested=3
```

Dann den Druckdialog neu öffnen. Weitere Optionen: [CUPS](CUPS.md), [CLI](BILD_UND_PDF.md), [vollständige englische Installation](INSTALL.md).

## LibreOffice, Text und Druckgroesse

Fuer Dokumente: **A4 Hochformat**, **eine Seite pro Blatt**, **100 % / Originalgroesse**.
Der Installer setzt **Document size → Actual size (100 percent)**,
**Graphics → Black and white** und **Output Layout → Preserve page margins and advance**.
Der Treiber verkleinert die A4-Seite damit nicht mehr zusaetzlich.
Die maximale Druckbreite ist 203,2 mm; auf A4 werden aussen etwa 3,4 mm je Seite abgeschnitten.
Normale Dokumentraender einhalten. Text wird weiterhin als Grafik mit 60 × 63 dpi gedruckt.
Fuer Fotos/GIMP **Grayscale dots** waehlen; fuer Text ist **Black and white** meist klarer.

Bestehende Installation nach Ende laufender Auftraege mit dem aktuellen Installer aktualisieren:

```sh
make
sudo /usr/bin/python3 tools/install_cups.py --install --desktop-user "$USER"
lpoptions -p Atari1029 -o DocumentScale=Actual -o RasterMode=Threshold -o ContentLayout=Page -o scaling=100 -o number-up=1
```

Danach den Druckdialog neu oeffnen. Details: [CUPS.md](CUPS.md).

### Schriftwahl und Lesbarkeit

LibreOffice-Text wird vom CUPS-Treiber als Grafik mit **60 × 63 dpi** ausgegeben,
nicht mit den eingebauten Druckerzeichen. Bei 12 pt umfasst bereits die gesamte
Schriftkegelhoehe nur etwa zehn vertikale Rasterpunkte; die sichtbaren Buchstaben
sind kleiner. Feine Striche, Serifen und enge Zwischenraeume koennen deshalb
verschwinden oder zusammenlaufen. Originalgroesse korrigiert die Skalierung,
erhoeht aber nicht die Rasteraufloesung.

Als Ausgangspunkt **DejaVu Sans oder Liberation Sans in 12–14 pt** ausprobieren.
Bei zu duennen Strichen kann Fettdruck helfen; bei ohnehin engen Buchstaben
kann er dagegen Zwischenraeume schliessen. Fuer kleine oder feine Schriften
gegebenenfalls weiter vergroessern. Diese Vorschlaege sind keine Garantie fuer
jede Schrift und jedes Dokument.

Fuer Text **Graphics → Black and white**, **Actual size (100 percent)** und
eine Seite pro Blatt verwenden. **Grayscale dots** ist eher fuer Fotos und
Graustufen gedacht und kann Schriftkanten ausfransen lassen.

Ein CUPS-Modus mit den eingebauten Druckerzeichen ist derzeit nicht implementiert.
Er koennte fuer einfachen Text geeigneter sein, wuerde aber beliebige
LibreOffice-Schriftarten und das genaue Dokumentlayout nicht erhalten.

## IPP-Anbindung fuer CUPS 2 und CUPS 3

Die separate IPP-Printer-Application ist ohne PPD im Dienst nutzbar und verarbeitet
PWG- und Apple-Raster. Getestet sind die CUPS-2-Desktop-Filterkette sowie Client,
Server und Rasterbibliothek aus libcups 3.0.3. Ein Austausch des installierten
CUPS ist nicht erforderlich. Die alte Warteschlange bleibt erhalten.

Laufende Druckauftraege abschliessen und eine eventuell noch laufende
`printer_app.py`-Sitzung mit Strg+C beenden. Dann:

```sh
sudo apt install cups-ipp-utils cups-client cups-filters avahi-daemon
make
sudo /usr/bin/python3 tools/install_ipp.py --install --execute
```

Ohne `--execute` wird ein reiner Simulationsdienst installiert. Nach der
Hardwareinstallation den USB-Adapter neu verbinden. Die Installation sendet
keinen Druckauftrag. Dienst und Protokolle pruefen:

```sh
systemctl status atari1029pd-ipp
sudo journalctl -u atari1029pd-ipp -n 50 --no-pager
```

Die zusaetzliche Desktop-Warteschlange einrichten:

```sh
sudo lpadmin -p Atari1029-IPP -E \
  -v ipp://localhost:8631/ipp/print -m everywhere \
  -o printer-is-shared=false -o printer-error-policy=stop-printer
lpoptions -p Atari1029-IPP -o media=iso_a4_210x297mm \
  -o sides=one-sided -o number-up=1 -o print-scaling=none
```

Danach **Atari1029-IPP** in LibreOffice/GIMP auswaehlen: A4 Hochformat,
eine Seite pro Blatt, eine Kopie, Originalgroesse. Der Dienst laeuft im
Hintergrund; ein Terminal muss nicht offen bleiben. Standardmaessig stoppt er
nach dem letzten bedruckten Streifen, ohne den weissen A4-Rest vorzuschieben.
Leere Seiten werden uebersprungen. Nur mit `--layout Page` beim Installieren
wird stattdessen bis zum naechsten Seitenanfang vorgeschoben. Die Druckqualitaet bleibt
auf die native Grafikaufloesung von 60 × 63 dpi begrenzt.

Ein PDF-Test ohne Desktop-Warteschlange (druckt bei aktivem Hardwaredienst):

```sh
/usr/bin/python3 tools/ipp_submit.py examples/pdf-test.pdf --pages 1
```

Bei einem Fehler keine automatische Wiederholung: Papier und Protokolle pruefen,
unbeabsichtigte Auftraege abbrechen und erst danach die Fehlersperre aufheben.
Die vollstaendige Anleitung mit Dienststeuerung, Wiederanlauf, Deinstallation,
Grenzen und Tests steht in [CUPS3.md](CUPS3.md). Der komplette CUPS-3-Desktop
wurde nicht getestet; die libcups-3-Protokoll- und Rasteranbindung dagegen schon.

### IPP: Nach Neustart oder Abbruch druckt nichts

Bei „Drucker nicht verfuegbar“ zuerst `systemctl status atari1029pd-ipp`
und die Dienstprotokolle pruefen. Aeltere Versionen konnten beim Booten ohne
USB-Adapter aussteigen. Die aktuelle Version startet auch ohne angeschlossenen
Adapter; vor dem Drucken muss dieser verbunden sein. Ein Dienststart mit
`sudo systemctl start atari1029pd-ipp` kann einen wartenden Auftrag freigeben:
keine zweite Kopie senden.

Ein abgebrochener Druck hinterlaesst eine Fehlersperre. Papier pruefen/ausrichten
und unerwuenschte Auftraege in der Warteschlange loeschen, dann:

```sh
sudo systemctl stop atari1029pd-ipp
sudo /usr/bin/python3 /opt/Atari1029PD-IPP/tools/printer_app.py \
  --state-dir /var/lib/atari1029pd-ipp --clear-failure
sudo systemctl start atari1029pd-ipp
```

Das Aufheben der Sperre druckt nichts. Falls ein Update mit
`Unresolved transmission failure` blockiert wurde, statt des letzten Befehls
im aktualisierten Projektordner den Installer ausfuehren:

```sh
sudo /usr/bin/python3 tools/install_ipp.py --install --execute
```

Der Installer startet den Dienst. Ein bereits abgewiesener Auftrag wird nicht
erneut gesendet; bei leerer Warteschlange das Dokument einmal neu drucken.

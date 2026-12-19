# Prusa MK3.5/MK4 Input Shaper Tuner

[English](README.md) | **Čeština**

> Neoficiální komunitní nástroj, nejde o produkt ani nástroj Prusa Research. Používáš ho na vlastní riziko.

Desktopová aplikace pro Windows s průvodcem pro tiskárnu Prusa MK3.5 (MK4, MK4S a MK3.9 experimentálně):
1. připojí tiskárnu přes USB,
2. provede měření akcelerometrem po jednotlivých bodech (`M958`), v několika polohách hlavy a podložky,
3. vyhodnotí všechna měření najednou,
4. doporučí nastavení input shaperu, které jde rovnou poslat do tiskárny.

Volitelně vytvoří PDF report a testovací věž. Rozhraní je **česky i anglicky** (přepínač na úvodní stránce), PDF report i souhrn se vytvoří ve zvoleném jazyce.

## Jak spustit na Windows

Hotové `InputShaperTuner.exe` je ke stažení v [Releases](https://github.com/hanezzzz00/prusa-mk3.5-mk4-input-shaper-tuner/releases).

**Varianta A: sestavit .exe (jednou)**
1. Nainstaluj Python 3.11 nebo novější z https://www.python.org/downloads/ (zaškrtni „Add python.exe to PATH“).
2. Spusť `build_exe.bat` ve složce `app`.
3. Asi za 5 minut vznikne `InputShaperTuner.exe` o složku výš, vedle složky `app` (~110 MB, jeden soubor, Python už pak nepotřebuje). Python prostředí je v `%LOCALAPPDATA%\InputShaperTuner\buildenv` a dočasné soubory v `%TEMP%`, takže ve složce se zdrojáky (např. na Google Disku) nic navíc nevznikne.

**Varianta B: spustit bez sestavení:** dvojklik na `run_app.bat` (poprvé nainstaluje balíčky do stejného prostředí v `%LOCALAPPDATA%`).

**Terminál** (v bočním panelu po připojení): ukazuje veškerou komunikaci s tiskárnou i během měření a dovolí poslat vlastní G-kód (během měření zablokované).

## MK4, MK4S, MK3.9 (experimentální)
Aplikace pozná model z `M115`. MK4 má tříosý akcelerometr (volitelný doplněk, X zespodu na topný blok, Y mezi plát a podložku), takže se senzor neotáčí a kolmý směr se měří zároveň. Testy: 1 (hlava, buzení X), 3 (hlava, buzení Y), 4 (podložka, buzení X), 2 (podložka, buzení Y). Kritéria podle profilů MK4IS/MK4S v PrusaSliceru (SPEED: 4000 mm/s² včetně vnějších perimetrů, STRUCTURAL: vnější perimetry 1500). Na skutečné MK4 zatím neověřeno, simulace MK4 skládá data z měření MK3.5.

## Průvodce

| Krok | Co se děje |
|---|---|
| Připojení | Výběr COM portu, `M115` (kontrola MK3.5 a verze firmwaru: do 9.2.0 akcelerometr ±2 g, od 9.2.1 ±4 g), záloha aktuálního `M593`, strop akcelerace stroje (`M201` z `M503`). Volba **Simulace** přehraje měření ze 7. 12. 2026 bez tiskárny. Tlačítko **Otevřít uložené měření** přeskočí rovnou na výsledky. |
| Nastavení | Testy: rychlý (1, 2), standardní (1, 6, 2), důkladný (1–7). Polohy: jen střed, kříž (5, výchozí), mřížka 3×3. Kritéria: akcelerace z profilu vybraného v PrusaSliceru (pokud je na PC), jinak MK3.5 SPEED (shaper musí unést 4000 mm/s² s rezervou 5 % při vyhlazení 0,12 mm), STRUCTURAL, tichý režim, obecné. Odhad doby měření. |
| Měření | Pro každý test: pokyn, kam a jak natočit senzor → **Zkontrolovat natočení** (`M958` 20 Hz) → **Spustit měření**: všechny polohy testu za sebou (`G1` do polohy, rozmítání `M958` bod po bodu, živý graf). `M958` nemění shaper a nemůže shodit firmware jako `M959` u křížových testů (ZV tlumení ≥ 1 → chybová obrazovka). Když měřená amplituda dojde blízko rozsahu čipu, poloha se změří znovu se slabším buzením. Po pádu nebo odpojení se aplikace sama znovu připojí a dokončí zbývající polohy. **STOP** = `M112`. Testy se senzorem na podložce jedou ve výšce Z 60 mm, aby hlava nenarazila do senzoru. Testy jsou pojmenované podle toho, co měří (např. „Podložka · buzení Y“), číslo je jen typ testu, ne pořadí, a ke každému je vysvětlení. |
| Výsledky | Volba **priority**: ostřejší rohy, vyvážené (výchozí) nebo víc potlačení vibrací. U každé varianty filtr, zbytek vibrací a vyhlazení rohů při akceleraci perimetrů i výplně se slovním hodnocením. Doporučení pro X a Y s G-kódem, varianta jen z typů v menu tiskárny, srovnání s Klipperem, průvodcem na displeji a původním nastavením. Grafy. Akceleraci a vyhlazení lze změnit a přepočítat. |
| Použít | **Odeslat do tiskárny** (platí do restartu), **Uložit natrvalo** (`M593 W1`), **Vrátit původní**. Dále **PDF report** a volitelně **testovací věž**. |

Každé měření se ukládá do `Dokumenty\InputShaperTuner\<datum_čas>\`: surové výstupy `test_N_<poloha>.txt` (s hlavičkou: firmware, buzení, poloha), `project.json` a výsledky ve `vysledky\`.

## Příkazová řádka (volitelně)

```
pip install -r requirements.txt
python -m tuner analyze data/2026-12-07/project.json      # grafy + souhrn.md
python -m tuner report  data/2026-12-07/project.json      # PDF
python -m tuner tower vez.gcode -o vez_X.gcode --band X=EI@58 --band X=EI@55 --fixed Y=EI@49.2
python -m tuner rate data/2026-12-07/project.json --schedule vez_X.rozvrh.json --score 1=5 2=3
python -m pytest tests                                     # 31 testů
```

## Struktura

| Soubor | Co dělá |
|---|---|
| `tuner/app.py` | GUI průvodce (PySide6) |
| `tuner/printer.py` | sériová komunikace, M115/M593/M503/M958/M959, simulátor |
| `tuner/tests_matrix.py` | testy 1–7, pokyny k senzoru, režimy |
| `tuner/session.py` | uložení měření (raw + project.json) |
| `tuner/parse.py` | parser výstupu M959/M958 |
| `tuner/analysis.py` | odezva osy, špičky, tlumení, výběr shaperu |
| `tuner/shapers.py` | shapery (vzorce z firmwaru), metriky podle Klipperu |
| `tuner/report.py`, `tuner/pdf.py` | grafy, souhrn, PDF |
| `tuner/tower.py`, `tuner/validation.py` | volitelná testová věž a její hodnocení |
| `tuner/selftest.py` | automatický průchod průvodcem v simulaci (`TUNER_SELFTEST=1`) |
| `sim_data/` | data pro simulaci (měření 7. 12. 2026) |

## Stav ověření
- Verze 0.4: správný strop akcelerace z profilů PrusaSliceru (M201 X/Y místo zděděné hodnoty 1250 „extruding“), křížové testy bez falešných špiček, vyhlazení při akceleraci tisku, volba priority, CZ/EN, terminál, bezpečná výška Z u testů podložky. Ověřeno na skutečném měření MK3.5 v 5 polohách: X 2HUMP_EI 63 Hz, Y EI 53 Hz (vyvážené) / 2HUMP_EI 58 Hz (víc potlačení).
- Verze 0.4.1: PDF report, souhrn i grafy ve zvoleném jazyce (česky nebo anglicky), tabulka priorit se vejde do okna.
- Verze 0.4.2: přepnutí jazyka už aplikaci neshodí (okno se přestaví na místě místo nového spuštění exe).
- Verze 0.4.3: vyhlazení rohů se hodnotí při akceleraci vnějších perimetrů (výplň a přejezdy se nepočítají); nižší strop M201 z tiskárny se ukáže jako viditelná volba místo tichého snížení profilu; výpis nastavení tiskárny (M503) se ukládá k měření.
- Verze 0.3.2: oprava občasného pádu po měření nebo při zavření (uvolnění běžícího vlákna Qt). project.json se ukládá průběžně po každém měření.
- Verze 0.3.1: volitelná „Poznámka k senzoru“ v Nastavení (uloží se do měření a reportu), např. pro porovnání senzoru na podložce vepředu a vzadu.
- Verze 0.3 (MK4 experimentálně) a 0.2: simulace standard × kříž včetně simulovaného pádu tiskárny a opakování kvůli ořezu prošla. 
- Celý průvodce prošel automaticky v simulaci (Linux, i jako sestavený jednosouborový program). Režim „důkladný“ dává stejný výsledek jako analýza z příkazové řádky (X 2HUMP_EI 64,6 Hz, Y EI 49,2 Hz).
- Ověřeno na Windows 11 (sestavení a simulace) a na skutečné MK3.5 s firmwarem 9.2.0 (měření `M958` po bodech). Na skutečné MK4 zatím neověřeno.

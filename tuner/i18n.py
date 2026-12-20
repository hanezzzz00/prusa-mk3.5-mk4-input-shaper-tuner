"""Přepínání jazyka CZ/EN.

Texty v aplikaci jsou psané česky. V angličtině je překládá funkce `tr`: nejdřív hledá celý text ve slovníku,
jinak nahradí známé české fráze (od nejdelších). Funkce `install` napojí `tr` na konstruktory a settery
widgetů Qt, takže se překládají i texty skládané za běhu (f-stringy).
"""
from __future__ import annotations

import re

LANG = "cs"
_INSTALLED = False


def set_lang(lang: str) -> None:
    global LANG
    LANG = "en" if lang == "en" else "cs"


def pick(cs: str, en: str) -> str:
    """Text podle jazyka (pro reporty, kde se věty skládají s čísly)."""
    return en if LANG == "en" else cs


def num(x: float, d: int = 2) -> str:
    """Desetinné číslo: v češtině s čárkou."""
    s = f"{x:.{d}f}"
    return s if LANG == "en" else s.replace(".", ",")


def thousands(x: float) -> str:
    s = f"{x:,.0f}"
    return s if LANG == "en" else s.replace(",", " ")


EN: dict[str, str] = {
    # --- kroky a obecné ---
    "Úvod": "Start", "Připojení": "Connect", "Nastavení": "Settings", "Měření": "Measure", "Výsledky": "Results",
    "Použít": "Apply", "frekvence [Hz]": "frequency [Hz]", "zesílení [–]": "gain [–]",
    "pro Prusa MK3.5 a MK4": "for Prusa MK3.5 and MK4", "verze ": "version ",
    "Další  ›": "Next  ›", "‹  Zpět": "‹  Back", "Dokončit": "Finish", "Zavřít": "Close",
    "Terminál": "Terminal", "Komunikace s tiskárnou a vlastní G-kód": "Printer communication and custom G-code",
    "Jazyk / Language:": "Language / Jazyk:",
    # --- úvod ---
    "Ladění input shaperu pro Prusa MK3.5": "Input shaper tuning for Prusa MK3.5",
    "Průvodce změří rezonance tiskárny akcelerometrem a doporučí nastavení input shaperu.":
        "The wizard measures the printer's resonances with the accelerometer and recommends input shaper settings.",
    "<p style='margin-top:0'><b>Co se bude dít</b></p><ol style='margin-left:-20px'><li>Připojíš tiskárnu USB kabelem. "
    "Aplikace zjistí verzi firmwaru a zazálohuje nastavení input shaperu.</li><li>Podle režimu provedeš 2–7 testů. Před "
    "každým ti aplikace řekne, kam a jak natočit akcelerometr. Každý test proběhne v několika polohách hlavy a podložky "
    "na jedno kliknutí.</li><li>Aplikace vyhodnotí všechna měření najednou a doporučí typ a frekvenci filtru pro osy X a Y "
    "podle kritérií pro tiskové profily MK3.5.</li><li>Doporučení můžeš poslat do tiskárny, uložit natrvalo a vytvořit PDF "
    "report.</li></ol>":
        "<p style='margin-top:0'><b>What will happen</b></p><ol style='margin-left:-20px'><li>Connect the printer with a USB "
        "cable. The app detects the firmware version and backs up the input shaper settings.</li><li>Depending on the mode "
        "you run 2–7 tests. Before each one the app tells you where to mount the accelerometer and how to orient it. Each "
        "test runs at several head and bed positions with a single click.</li><li>The app evaluates all measurements "
        "together and recommends the filter type and frequency for the X and Y axes based on criteria for the MK3.5 print "
        "profiles.</li><li>You can send the recommendation to the printer, save it permanently and create a PDF "
        "report.</li></ol>",
    "<p style='margin-top:0'><b>Než začneš</b></p>": "<p style='margin-top:0'><b>Before you start</b></p>",
    "<p>Tiskárna má být studená (senzor se upevňuje u trysky), na podložce nic neleží a v dráze os nejsou předměty. Nech "
    "kabel senzoru volný, aby dosáhl do všech rohů. Aplikace udělá homing a jezdí ve výšce Z 20 mm, u testů se senzorem na "
    "podložce ve výšce Z 60 mm, aby se hlava nezachytila o senzor na okraji podložky.</p>":
        "<p>The printer should be cold (the sensor is mounted near the nozzle), nothing should lie on the bed and nothing "
        "should be in the way of the axes. Leave the sensor cable loose so it reaches all corners. The app homes the printer "
        "and moves at Z 20 mm; for tests with the sensor on the bed it moves at Z 60 mm so the head cannot catch the sensor "
        "on the edge of the bed.</p>",
    "<p>Měří se po jednotlivých bodech příkazem <code>M958</code>. Na rozdíl od <code>M959</code> nemění nastavení shaperu "
    "a nemůže shodit firmware u testů, kde senzor měří kolmo na buzení. Kdyby se tiskárna přesto restartovala, aplikace se "
    "znovu připojí a test zopakuje.</p>":
        "<p>Measurement runs point by point with <code>M958</code>. Unlike <code>M959</code> it does not change the shaper "
        "settings and cannot crash the firmware in tests where the sensor measures perpendicular to the excitation. If the "
        "printer restarts anyway, the app reconnects and repeats the test.</p>",
    "<p><b>MK4, MK4S a MK3.9</b> jsou podporované experimentálně: jejich akcelerometr měří obě vodorovné osy naráz, takže "
    "se senzor neotáčí. Na skutečné MK4 zatím aplikace neběžela.</p>":
        "<p><b>MK4, MK4S and MK3.9</b> are supported experimentally: their accelerometer measures both horizontal axes at "
        "once, so the sensor does not need to be rotated. The app has not run on a real MK4 yet.</p>",
    "<p>Bez tiskárny můžeš aplikaci vyzkoušet v režimu <b>Simulace</b> nebo otevřít dřív uložené měření.</p>":
        "<p>Without a printer you can try the app in <b>Simulation</b> mode or open a previously saved measurement.</p>",
    # --- připojení ---
    "Připojení tiskárny": "Connect the printer",
    "Vyber sériový port tiskárny (USB) a připoj se.": "Select the printer's serial (USB) port and connect.",
    "Bez tiskárny": "Without a printer", "Otevřít uložené měření…": "Open saved measurement…",
    "Připojuji…": "Connecting…", "Otevřít měření": "Open measurement", "Připojit": "Connect", "Obnovit": "Refresh", "Obnovit seznam": "Refresh list", "Hodnocení": "Rating",
    "Port:": "Port:", "Projekt (project.json)": "Project (project.json)",
    "Máš už měření uložené? Otevři jeho <code>project.json</code> a přeskoč rovnou na výsledky.":
        "Already have a saved measurement? Open its <code>project.json</code> and skip straight to the results.",
    "Simulace MK3.5 – přehrát měření ze 7. 12. 2026 (bez tiskárny)":
        "MK3.5 simulation – replay a reference measurement (no printer)",
    "Simulace MK4 – data složená z měření MK3.5 (jen na vyzkoušení)":
        "MK4 simulation – data assembled from MK3.5 measurements (for trying out only)",
    "Žádný port nenalezen – připoj tiskárnu a klikni na Obnovit": "No port found – connect the printer and click Refresh",
    ": akcelerometr měří jen do ±2 g. Rezonance hlavy MK3.5 se k této mezi blíží a měření se pak ořízne. Aplikace to "
    "hlídá a v takovém případě test v dané poloze zopakuje se slabším buzením. Od firmwaru 9.2.1 je rozsah ±4 g.":
        ": the accelerometer measures only up to ±2 g. MK3.5 head resonances come close to this limit and the measurement "
        "then clips. The app watches for this and repeats the test at that position with weaker excitation. From firmware "
        "9.2.1 the range is ±4 g.",
    ": akcelerometr ±4 g, ořez měření nehrozí.": ": accelerometer ±4 g, no risk of clipping.",
    "<br><small>Měření nastavení shaperu nemění. Záloha se použije, kdybys chtěl na konci vrátit původní stav.</small>":
        "<br><small>Measuring does not change the shaper settings. The backup is used if you want to restore the original "
        "state at the end.</small>",
    "Připojení selhalo:": "Connection failed:",
    "<br>Zkontroluj kabel a jestli port nedrží jiný program (PrusaSlicer, Pronterface, OctoPrint).":
        "<br>Check the cable and whether another program holds the port (PrusaSlicer, Pronterface, OctoPrint).",
    "MK4 / MK4S / MK3.9: experimentální podpora.": "MK4 / MK4S / MK3.9: experimental support.",
    " Tříosý akcelerometr (volitelný doplněk) musí být připojený. Test na skutečné MK4 zatím neproběhl, výsledky si ověř "
    "tiskem.": " The three-axis accelerometer (optional accessory) must be connected. It has not been tested on a real MK4 "
               "yet, verify the results with a print.",
    "Pozor: tiskárna se nehlásí jako MK3.5 ani MK4. Pokračuj jen na vlastní riziko.":
        "Warning: the printer reports neither MK3.5 nor MK4. Continue at your own risk.",
    "Připojeno.": "Connected.", "<br>Aktuální input shaper: <b>": "<br>Current input shaper: <b>",
    ", kompenzace hmotnosti vypnutá": ", weight compensation off", ", kompenzace hmotnosti ": ", weight compensation ",
    "Soubor nejde načíst: ": "Cannot load file: ", "Složku nejde vytvořit: ": "Cannot create folder: ",
    "neznámá verze": "unknown version", " (akcelerometr ±": " (accelerometer ±", "firmware ": "firmware ",
    " (experimentální)": " (experimental)",
    # --- nastavení ---
    "Nastavení měření": "Measurement settings",
    "Zvol testy, polohy a kritéria, podle kterých se bude vybírat shaper.":
        "Choose the tests, positions and the criteria used to select the shaper.",
    "Testy": "Tests", "Polohy hlavy a podložky": "Head and bed positions", "Kritéria vyhodnocení": "Evaluation criteria",
    "Profil:": "Profile:", "Akcelerace vnějších perimetrů:": "External perimeter acceleration:",
    "Max. vyhlazení rohů:": "Max. corner smoothing:", "Rozsah a ukládání": "Range and saving", "Frekvence:": "Frequency:",
    "od": "from", "do": "to", "krok": "step", "Vybrat…": "Browse…", "Ukládat do:": "Save to:",
    "Složka pro výsledky": "Results folder",
    "nepovinné, např. „podložka: senzor vzadu“": "optional, e.g. “bed: sensor at the back”",
    "Poznámka k senzoru:": "Sensor note:", "Vlastní": "Custom",
    "podložka: senzor vepředu": "bed: sensor at the front", "podložka: senzor vzadu": "bed: sensor at the back",
    "podložka: senzor uprostřed": "bed: sensor in the middle",
    "<small>Standardní režim stačí na běžnou kalibraci. Důkladný použij po změně mechaniky nebo když výsledek nesedí s "
    "výtiskem.</small>": "<small>Standard mode is enough for routine calibration. Use thorough after mechanical changes or "
                         "when the result does not match the print.</small>",
    "<small>Rezonance se mění s polohou (délka řemenu, vyložení hlavy). Shaper se vybere tak, aby fungoval ve všech "
    "polohách. Senzor se mezi polohami nepřendává.</small>":
        "<small>Resonances change with position (belt length, head overhang). The shaper is chosen to work at all "
        "positions. The sensor stays in place between positions.</small>",
    "<small>Uloží se k měření a objeví se v reportu. Hodí se pro porovnání dvou měření, např. senzor na podložce vepředu "
    "vs. vzadu.</small>": "<small>Saved with the measurement and shown in the report. Useful for comparing two "
                          "measurements, e.g. sensor at the front vs. back of the bed.</small>",
    "<small>Vlastní hodnoty, rezerva akcelerace 5 %.</small>": "<small>Custom values, acceleration margin 5 %.</small>",
    " Strop stroje z tiskárny (M201): ": " Machine limit from the printer (M201): ",
    " Vyhlazení 0,12 mm je výchozí hodnota Klipperu.</small>": " Smoothing 0.12 mm is Klipper's default.</small>",
    " testy × ": " tests × ", " poloh = ": " positions = ", " rozmítání</b>, čistý čas měření asi ": " sweeps</b>, net "
    "measuring time about ", " (bez přendávání senzoru).": " (without moving the sensor).",
    "Rozsah frekvencí je příliš malý.": "The frequency range is too small.",
    "Rychlý (2 testy: hlava X, podložka Y)": "Quick (2 tests: head X, bed Y)",
    "Standardní (3 testy: + hlava při buzení Y) – doporučeno": "Standard (3 tests: + head during Y excitation) – recommended",
    "Důkladný (všech 7 typů testů)": "Thorough (all 7 test types)", "Důkladný (všechny 4 typy testů)": "Thorough (all 4 test types)",
    "Jen střed (1 poloha, jako průvodce na displeji)": "Centre only (1 position, like the on-printer wizard)",
    "Kříž: střed + kraje X a Y (5 poloh) – doporučeno": "Cross: centre + X and Y edges (5 positions) – recommended",
    "Mřížka 3×3 (9 poloh)": "Grid 3×3 (9 positions)",
    "MK3.5 – profily SPEED (výchozí)": "MK3.5 – SPEED profiles (default)", "MK3.5 – profily STRUCTURAL": "MK3.5 – STRUCTURAL profiles",
    "MK3.5 – tichý režim (stealth)": "MK3.5 – stealth mode", "Obecné (jako Klipper)": "Generic (like Klipper)",
    "MK4/MK4S – profily SPEED (výchozí)": "MK4/MK4S – SPEED profiles (default)",
    "MK4/MK4S – profily STRUCTURAL": "MK4/MK4S – STRUCTURAL profiles", "MK4/MK4S – tichý režim (stealth)": "MK4/MK4S – stealth mode",
    "0.15/0.20mm SPEED: výplň a přejezdy 4000 mm/s², vnější perimetry 2500–3000 mm/s².":
        "0.15/0.20mm SPEED: infill and travel 4000 mm/s², external perimeters 2500–3000 mm/s².",
    "Výplň 4000 mm/s², vnější perimetry 1500 mm/s².": "Infill 4000 mm/s², external perimeters 1500 mm/s².",
    "0.15/0.20mm SPEED: vnější perimetry 2500–3000 mm/s², výplň 4000 mm/s². Vyhlazení se hlídá při akceleraci viditelných "
    "ploch, výplň a přejezdy ho na povrchu neovlivní.":
        "0.15/0.20mm SPEED: external perimeters 2500–3000 mm/s², infill 4000 mm/s². Smoothing is checked at the "
        "acceleration of visible surfaces; infill and travel do not affect it on the surface.",
    "Vnější perimetry 1500 mm/s², výplň 4000 mm/s².": "External perimeters 1500 mm/s², infill 4000 mm/s².",
    "“. Vyhlazení se hlídá při akceleraci viditelných ploch ": "”. Smoothing is checked at the acceleration of visible surfaces ",
    " mm/s² (vnější perimetry, horní plochy). Výplň ": " mm/s² (external perimeters, top surfaces). Infill ",
    " a přejezdy ": " and travel ", " vyhlazení na povrchu neovlivní.": " do not affect smoothing on the surface.",
    "Strop stroje v tichém režimu 2500 mm/s².": "Machine limit in stealth mode 2500 mm/s².",
    "Bez vazby na profil: akcelerace tisku 4000 mm/s² s rezervou 10 %.":
        "Not tied to a profile: print acceleration 4000 mm/s² with 10 % margin.",
    "0.15/0.20mm SPEED: výplň a přejezdy 4000 mm/s², vnější perimetry 2500–4000 mm/s². U těžkých výtisků slicer snižuje "
    "strop až na 2500 mm/s².": "0.15/0.20mm SPEED: infill and travel 4000 mm/s², external perimeters 2500–4000 mm/s². For "
                               "heavy prints the slicer lowers the limit down to 2500 mm/s².",
    "Z PrusaSliceru: ": "From PrusaSlicer: ", "Tiskárna „": "Printer “", "“. Nejvyšší akcelerace v profilu ": "”. Highest "
    "acceleration in the profile ", " (jiná tiskárna)": " (different printer)",
    "Tovární profil 0.20mm SPEED: vnější perimetry ": "Factory profile 0.20mm SPEED: external perimeters ",
    "Tovární profil STRUCTURAL: vnější perimetry ": "Factory profile STRUCTURAL: external perimeters ",
    " mm/s², strop stroje ": " mm/s², machine limit ",
    "Strop stroje v tichém režimu 2500 mm/s² omezí vnější perimetry profilu SPEED.":
        "The stealth mode machine limit of 2500 mm/s² caps the external perimeters of the SPEED profile.",
    "Bez vazby na profil: vnější perimetry 4000 mm/s².": "Not tied to a profile: external perimeters 4000 mm/s².",
    "“. Vnější perimetry ": "”. External perimeters ", ", strop stroje ": ", machine limit ",
    " (omezí vnější perimetry).": " (caps the external perimeters).",
    "Varianty nastavení": "Setting options", "Testovací věž…": "Test tower…",
    # --- měření ---
    "Postupně proveď všechny testy ze seznamu. Před každým nastav senzor podle pokynu.":
        "Run all tests in the list one by one. Before each, mount the sensor as instructed.",
    "1. Zkontrolovat natočení senzoru": "1. Check sensor orientation", "2. Spustit měření": "2. Start measurement",
    "Znovu připojit": "Reconnect", "STOP": "STOP", "Kontroluji natočení…": "Checking orientation…",
    "Co tento test měří a jak číst výsledek?": "What does this test measure and how to read the result?",
    "<p><b>Senzor:</b> ": "<p><b>Sensor:</b> ", "</p><p><b>Účel:</b> ": "</p><p><b>Purpose:</b> ",
    "Hotovo, můžeš ho zopakovat.": "Done, you can repeat it.",
    "<p><b>Polohy:</b> ": "<p><b>Positions:</b> ",
    ". Proběhnou za sebou bez zásahu, nech kabel senzoru volný.</p>": ". They run one after another without "
    "intervention, leave the sensor cable loose.</p>",
    "<p><small>Kontrola natočení vybudí osu ": "<p><small>The orientation check excites axis ",
    " na 20 Hz. Očekávané zesílení: ": " at 20 Hz. Expected gain: ",
    "Zesílení při 20 Hz: ": "Gain at 20 Hz: ", "odpovídá": "matches",
    "NEODPOVÍDÁ – zkontroluj natočení a upevnění senzoru": "DOES NOT MATCH – check sensor orientation and mounting",
    ").</b> Očekáváno ": ").</b> Expected ", "Měřím osu ": "Measuring axis ",
    " Hz. Tiskárna se rozvibruje, nesahej na ni.": " Hz. The printer will vibrate, do not touch it.",
    "Chyba:": "Error:", "> M112 (nouzové zastavení)": "> M112 (emergency stop)",
    "Nouzově zastavit tiskárnu (M112)?\n\nTiskárna se zastaví okamžitě a bude potřeba ji restartovat. Aplikace se pak musí "
    "znovu připojit.": "Emergency stop the printer (M112)?\n\nThe printer stops immediately and will need a restart. The app "
                       "then has to reconnect.",
    " Kvůli rozsahu akcelerometru se měřilo se slabším buzením (": " Because of the accelerometer range, weaker excitation "
    "was used (", "Test „": "Test “", "“ hotový.": "” done.", " Pokračuj dalším testem.": " Continue with the next test.",
    " Všechno je změřené, klikni na Další.": " Everything is measured, click Next.",
    "Tiskárna se odpojila nebo restartovala.": "The printer disconnected or restarted.",
    " Hotové polohy zůstaly uložené. Zkouším se znovu připojit…": " Finished positions are saved. Trying to reconnect…",
    "tiskárna se neozývá (": "printer not responding (", "znovu připojeno: ": "reconnected: ",
    "Nepodařilo se znovu připojit.": "Could not reconnect.",
    "<br>Pokud tiskárna ukazuje chybovou obrazovku, restartuj ji (otoč knoflíkem nebo vypni a zapni), počkej na hlavní "
    "obrazovku a klikni na Znovu připojit.": "<br>If the printer shows an error screen, restart it (turn the knob or switch "
    "it off and on), wait for the main screen and click Reconnect.",
    "Znovu připojeno.": "Reconnected.", " Tiskárna udělá při dalším měření homing. ": " The printer will home before the "
    "next measurement. ", " v poloze <b>": " at position <b>", "), buzení ": "), excitation ",
    " mm/s². Nesahej na tiskárnu.": " mm/s². Do not touch the printer.",
    "Klikni na Spustit měření, dokončí se zbývající polohy (": "Click Start measurement to finish the remaining positions (",
    "! poloha ": "! position ", ": špička ": ": peak ", " % rozsahu čipu, opakuji se slabším buzením A": " % of the chip "
    "range, repeating with weaker excitation A", "Přerušeno.": "Aborted.", ": zesílení ": ": gain ",
    "kontrola testu ": "check of test ", "Hlava": "Head", "Podložka": "Bed", " · buzení ": " · excitation ",
    " · kolmo": " · cross", " (typ testu ": " (test type ", ", senzor ve směru ": ", sensor in direction ",
    "  ·  typ ": "  ·  type ",
    "asi 1 (díl kopíruje pohyb motoru)": "about 1 (the part follows the motor)",
    "blízko 0 (díl se s motorem nehýbe)": "close to 0 (the part does not move with the motor)",
    # pokyny k testům
    "Senzor na hlavě (extruderu) v oficiálním směru: měřená osa čipu míří ve směru X.":
        "Sensor on the head (extruder) in the official orientation: the measured chip axis points in X.",
    "hlavní rezonance osy X": "main X axis resonance",
    "Senzor nech na hlavě, jak je (směr X). Budí se ale osa Y.": "Leave the sensor on the head as it is (direction X). "
    "The Y axis is excited.",
    "kývání hlavy od pohybu podložky": "head wobble caused by bed motion",
    "Senzor na hlavě otoč o 90°, aby měřená osa čipu mířila ve směru Y.": "Rotate the sensor on the head by 90° so the "
    "measured chip axis points in Y.",
    "kývání hlavy přes převislý motor extruderu": "head wobble through the overhanging extruder motor",
    "Senzor nech na hlavě otočený (směr Y). Budí se osa Y.": "Leave the sensor on the head rotated (direction Y). The Y axis "
    "is excited.",
    "kmitá hlava od pohybu podložky?": "does the head vibrate from bed motion?",
    "Senzor přesuň na podložku (jazýček mezi plát a podložku) otočený tak, aby měřil ve směru X.": "Move the sensor to the "
    "bed (tab between the sheet and the bed), rotated to measure in X.",
    "přenáší se kmitání osy X na podložku?": "does X axis vibration transfer to the bed?",
    "Senzor na podložce v oficiálním směru: měřená osa čipu míří ve směru Y.": "Sensor on the bed in the official "
    "orientation: the measured chip axis points in Y.",
    "hlavní rezonance podložky (osa Y)": "main bed resonance (Y axis)",
    "Senzor nech na podložce ve směru Y. Budí se osa X.": "Leave the sensor on the bed in direction Y. The X axis is excited.",
    "rozkmitá pohyb hlavy podložku přes rám?": "does head motion shake the bed through the frame?",
    "Akcelerometr na hlavě: nasaď ho zespodu na topný blok podle návodu Prusa, kabel veď volně.": "Accelerometer on the "
    "head: attach it to the heater block from below per the Prusa guide, route the cable loosely.",
    "hlavní rezonance osy X a kývání hlavy ve směru Y": "main X axis resonance and head wobble in Y",
    "Akcelerometr nech na hlavě (topný blok). Budí se ale osa Y.": "Leave the accelerometer on the head (heater block). The "
    "Y axis is excited.",
    "kmitá hlava od pohybu podložky přes rám?": "does the head vibrate from bed motion through the frame?",
    "Akcelerometr přesuň na podložku: jazýček mezi plát a podložku, v orientaci podle návodu Prusa. Budí se osa X.":
        "Move the accelerometer to the bed: tab between the sheet and the bed, oriented per the Prusa guide. The X axis is "
        "excited.",
    "Akcelerometr nech na podložce (mezi plátem a podložkou).": "Leave the accelerometer on the bed (between the sheet and "
    "the bed).",
    "hlavní rezonance podložky (osa Y) a její boční kmitání": "main bed resonance (Y axis) and its sideways vibration",
    # vysvětlení testů (skládané)
    "Přímý test: motor osy ": "Direct test: the motor of axis ",
    " kmitá na jednotlivých frekvencích a senzor měří pohyb ": " oscillates at each frequency and the sensor measures the "
    "motion of the ", " ve stejném směru. Zesílení 1 znamená, že díl jen kopíruje motor. Špička nad 1 je rezonance, kterou má "
    "input shaper osy ": " in the same direction. Gain 1 means the part just follows the motor. A peak above 1 is a "
    "resonance the input shaper of axis ", " potlačit. Tohle je hlavní podklad pro doporučení.": " should suppress. This is "
    "the main basis of the recommendation.",
    "Křížový test: budí se osa ": "Cross test: axis ", ", ale senzor měří ": " is excited but the sensor measures the ",
    " v jiném směru. Zjišťuje, jestli se kmitání přenáší napříč (rám, převislý motor, vůle). Zesílení blízko 0 je v "
    "pořádku. Špičky nad 1 se při výběru shaperu osy ": " in another direction. It checks whether vibration transfers across "
    "(frame, overhanging motor, play). Gain close to 0 is fine. Peaks above 1 are taken into account when choosing the "
    "shaper of axis ", " berou v úvahu, slabší se ignorují jako šum.": "; weaker ones are ignored as noise.",
    "hlavy (extruderu)": "head (extruder)", "podložky": "bed",
    # --- výsledky ---
    "Výsledky a doporučené nastavení": "Results and recommended settings",
    "Max. vyhlazení:": "Max. smoothing:", "Přepočítat": "Recalculate",
    "Počítám… (asi 10–30 s)": "Calculating… (about 10–30 s)", "Analýza selhala:": "Analysis failed:",
    "Priorita:": "Priority:", "Ostřejší rohy": "Sharper corners", "Vyvážené (doporučeno)": "Balanced (recommended)", "Víc potlačení vibrací (výchozí)": "More vibration suppression (default)",
    "Víc potlačení vibrací": "More vibration suppression", "Vyvážené": "Balanced", "Víc potlačení": "More suppression",
    "Vychází stejně jako jiná varianta.": "Same result as another option.",
    "Osa": "Axis", "Varianta": "Option", "Filtr": "Filter", "Zbytek vibrací": "Residual vibration",
    "Vyhlazení perimetry (": "Smoothing perimeters (", "Vyhlazení výplň (": "Smoothing infill (",
    "Zbytek\nvibrací": "Residual\nvibration", "Vyhlazení\nperimetry (": "Smoothing\nperimeters (",
    "Vyhlazení\nvýplň (": "Smoothing\ninfill (", " (v ": " (at ", "g) na ": "g) at ", "polohách, nejvíc ": "positions, worst ",
    "Hodnocení vyhlazení": "Smoothing rating", "téměř nepostřehnutelné": "practically invisible",
    "běžné (výchozí mez Klipperu)": "normal (Klipper's default limit)", "mírně zaoblené rohy": "slightly rounded corners",
    "výrazné, rohy viditelně zaoblené": "strong, visibly rounded corners",
    "Zbytek na špičkách": "Residual at peaks", "Max. odezva": "Max. response", "±posun": "±shift",
    "Vyhlazení při ": "Smoothing at ", "Max. akcelerace": "Max. acceleration", "Doporučeno": "Recommended",
    "Nejlepší z menu": "Best from menu", "Průvodce na displeji": "On-printer wizard", "Původní v tiskárně": "Current in printer",
    "Tovární": "Factory", "Klipper": "Klipper", "Test": "Test", "Rozsah": "Range",
    "odezva ": "response ", ", max. akcelerace ": ", max. acceleration ", ", vyhlazení při ": ", smoothing at ",
    "<br>Typ není v menu tiskárny. Varianta z menu: <b>": "<br>This type is not in the printer menu. Menu option: <b>",
    "</b> (odezva ": "</b> (response ", "Proti současnému nastavení (": "Compared with the current setting (",
    ", zbytek ": ", residual ", ") je zlepšení malé. Ponechat současné nastavení je v pořádku.": ") the improvement is small. "
    "Keeping the current setting is fine.",
    ": hlavní rezonance se mezi polohami mění v rozsahu ": ": the main resonance varies between positions within ",
    "max. akcelerace ": "max. acceleration ", "<b>Priorita:</b>": "<b>Priority:</b>",
    ", měření mohlo být ořezané.": ", the measurement may have clipped.", ", blízko meze akcelerometru.": ", close to the "
    "accelerometer limit.", "otevřít složku": "open folder", "<br><small>Kritéria: ": "<br><small>Criteria: ",
    ". Rezerva akcelerace ": ". Acceleration margin ", "<br><small>Senzor: ": "<br><small>Sensor: ",
    "bez výrazné špičky": "no significant peak", " – křížový, orientačně": " – cross, indicative only",
    "typ ": "type ", "druhá osa čipu (odhad)": "second chip axis (estimate)", "hlava": "head", "podložka": "bed",
    "střed": "centre", "vlevo": "left", "vpravo": "right", "vpředu": "front", "vzadu": "back",
    "Tiskárna hlásí nižší strop akcelerace než profil": "The printer reports a lower acceleration limit than the profile",
    "Podle stropu tiskárny: ": "Use the printer limit: ", " mm/s² (rychleji nepojede)": " mm/s² (it will not go faster)",
    "Podle profilu: ": "Use the profile: ", " mm/s² (když tisk strop zvedne; ověř v Terminálu: M201)":
        " mm/s² (if the print raises the limit; check in Terminal: M201)",
    "nižší než profil ": "lower than the profile ", " (strop tiskárny M201 ": " (printer limit M201 ", ", profil ": ", profile ",
    "Firmware nikdy nejede rychleji, než dovolí M201. Hodnotu nastavuje G-kód tisku (profil ji může posílat "
    "před každou vrstvou), tichý režim nebo výchozí nastavení firmwaru. Zjistíš ji v Terminálu příkazem M201: "
    "pošli ho po zapnutí tiskárny a po dokončení tisku. Ručně ji zvedne M201 X4000 Y4000 (bez M500 platí do vypnutí).":
        "The firmware never moves faster than M201 allows. The value is set by the print G-code (the profile may send it "
        "before each layer), by stealth mode or by the firmware default. Check it in the Terminal with M201: send it after "
        "switching the printer on and after a print. M201 X4000 Y4000 raises it manually (without M500 it lasts until power-off).",
    "Tiskárna teď hlásí strop M201 ": "The printer currently reports an M201 limit of ",
    " mm/s², nižší než profil.": " mm/s², lower than the profile.",
    "Hodnotu nastavuje G-kód tisku, proto se počítá s profilem. Pokud tiskneš s nižším stropem, zadej akceleraci ručně.":
        "This value is set by the print G-code, so the profile value is used. If you print with a lower limit, enter the "
        "acceleration manually.",
    "Měření ": "Measurement ", " (simulace)": " (simulation)", "špička ": "peak ", " % rozsahu ±": " % of range ±", " polohách, nejvíc ": " positions, "
    "max ", "Osa ": "Axis ", " Hz při ": " Hz at ", ": nejvyšší zesílení ": ": highest gain ",
    # --- použít ---
    "Použít nastavení": "Apply settings",
    "Pošli doporučení do tiskárny, ulož ho natrvalo a vytvoř report.": "Send the recommendation to the printer, save it "
    "permanently and create a report.", "Tiskárna": "Printer", "Doporučené nastavení": "Recommended settings",
    "Jen typy z menu tiskárny (ZVD, MZV, EI)": "Only types from the printer menu (ZVD, MZV, EI)",
    "Odeslat do tiskárny (do restartu)": "Send to printer (until restart)",
    "Uložit do tiskárny natrvalo (M593 W1)": "Save to printer permanently (M593 W1)",
    "Vrátit původní nastavení": "Restore original settings", "Report": "Report", "Vytvořit PDF report": "Create PDF report",
    "Otevřít složku s výsledky": "Open results folder", "Volitelně: ověřit tiskem": "Optional: verify with a print",
    "Vytvořit testovací věž…": "Create test tower…", "Vytvářím PDF…": "Creating PDF…",
    "Do nasliceované ringing věže (textový .gcode) vloží po pásmech doporučené nastavení a alternativy, aby šly porovnat na "
    "výtisku.": "Inserts the recommended setting and alternatives band by band into a sliced ringing tower (text .gcode) so "
               "they can be compared on the print.",
    "Tiskárna není připojená (otevřené uložené měření). G-kód výše můžeš zkopírovat do terminálu nebo do počátečního G-kódu "
    "ve slicer profilu.": "The printer is not connected (saved measurement opened). You can copy the G-code above into a "
                          "terminal or into the start G-code of your slicer profile.",
    "Uložit nastavení do tiskárny natrvalo (EEPROM)?\n\nDoporučení je model. Pokud chceš mít jistotu, nejdřív ho ověř "
    "testovacím tiskem.": "Save the settings to the printer permanently (EEPROM)?\n\nThe recommendation is a model. To be "
                         "sure, verify it with a test print first.",
    "Uloženo natrvalo": "Saved permanently", "Odesláno (platí do restartu)": "Sent (valid until restart)",
    ".</b> Tiskárna hlásí: ": ".</b> The printer reports: ", "Vráceno původní nastavení: ": "Original settings restored: ",
    " (bez uložení do EEPROM).": " (not saved to EEPROM).", "Report uložen:": "Report saved:",
    "Nasliceovaná věž": "Sliced tower", "G-kód (*.gcode)": "G-code (*.gcode)",
    "Kterou osu chceš na věži porovnat? Druhá zůstane na doporučené hodnotě.": "Which axis do you want to compare on the "
    "tower? The other one stays at the recommended value.", "Uloženo: ": "Saved: ", "pásmo ": "band ",
    "\n\nKompenzace hmotnosti je ve věži vypnutá (M74 W0).": "\n\nWeight compensation is off in the tower (M74 W0).",
    "\n\nPOZOR: model je nižší než poslední pásmo.": "\n\nWARNING: the model is lower than the last band.",
    # --- terminál ---
    "Terminál tiskárny": "Printer terminal",
    "<small>Zobrazuje všechno, co aplikace s tiskárnou vyměňuje, i během měření. Vlastní příkazy jdou rovnou do tiskárny, "
    "posílej jen ty, kterým rozumíš. Během měření se posílání zablokuje.</small>":
        "<small>Shows everything the app exchanges with the printer, also during measurement. Custom commands go straight "
        "to the printer, only send those you understand. Sending is blocked during measurement.</small>",
    "G-kód, např. M105": "G-code, e.g. M105", "Odeslat": "Send", "Opravdu poslat ": "Really send ",
    "— tiskárna není připojená —": "— printer not connected —", "firmware": "firmware", "teploty": "temperatures",
    "poloha": "position", "input shaper": "input shaper", "nastavení": "settings",
}

# Samostatná slova se nahrazují jen celá (jména poloh a míst senzoru ve skládaných textech)
_WORDS = {"hlava", "podložka", "střed", "vlevo", "vpravo", "vpředu", "vzadu", "Hlava", "Podložka", "Tovární",
          "Doporučeno", "odpovídá"}
_EXACT_ONLY = {"od", "do", "krok", "Test", "Osa", "Filtr", "Rozsah", "Report", "Klipper", "firmware", "poloha",
               "nastavení", "Tiskárna", "Testy", "Port:", "Profil:", "STOP", "input shaper", "Vlastní", "Varianta",
               "teploty", "Použít", "Měření", "Výsledky", "Nastavení", "Připojení", "Úvod", "Odeslat", "Připojit",
               "Obnovit", "Terminál", "Priorita:"}
_PHRASES = sorted((k for k in EN if k not in _WORDS and k not in _EXACT_ONLY and len(k) >= 3), key=len, reverse=True)
_WORD_RE = re.compile(r"(?<![\wáčďéěíňóřšťúůýžÁČĎÉĚÍŇÓŘŠŤÚŮÝŽ])(" + "|".join(
    sorted((re.escape(w) for w in _WORDS), key=len, reverse=True)) + r")(?![\wáčďéěíňóřšťúůýžÁČĎÉĚÍŇÓŘŠŤÚŮÝŽ])")
_CZ_DEC = re.compile(r"(\d),(\d)")


def tr(s):
    """Přeloží text do aktuálního jazyka (v češtině ho vrátí beze změny)."""
    if LANG == "cs" or not isinstance(s, str) or not s:
        return s
    if s in EN:
        return EN[s]
    out = s
    for k in _PHRASES:
        if k in out:
            out = out.replace(k, EN[k])
    out = _WORD_RE.sub(lambda m: EN[m.group(1)], out)
    return _CZ_DEC.sub(r"\1.\2", out)


def install() -> None:
    """Napojí tr() na widgety Qt (konstruktory i settery s textem). V češtině tr() nic nemění, takže napojení
    může zůstat i po přepnutí jazyka za běhu. Opakované volání nic nedělá."""
    global _INSTALLED
    if _INSTALLED:
        return
    _INSTALLED = True
    from PySide6 import QtWidgets as W

    def wrap_setter(cls, name, idx=0):
        orig = getattr(cls, name)

        def f(self, *a, **k):
            a = list(a)
            if len(a) > idx and isinstance(a[idx], str):
                a[idx] = tr(a[idx])
            return orig(self, *a, **k)
        setattr(cls, name, f)

    def wrap_list(cls, name):
        orig = getattr(cls, name)

        def f(self, items, *a, **k):
            return orig(self, [tr(x) for x in items], *a, **k)
        setattr(cls, name, f)

    def wrap_init(cls):
        orig = cls.__init__

        def f(self, *a, **k):
            a = list(a)
            if a and isinstance(a[0], str):
                a[0] = tr(a[0])
            orig(self, *a, **k)
        cls.__init__ = f

    for cls in (W.QLabel, W.QPushButton, W.QRadioButton, W.QCheckBox, W.QGroupBox, W.QTableWidgetItem, W.QListWidgetItem):
        wrap_init(cls)
    for cls, name in ((W.QLabel, "setText"), (W.QAbstractButton, "setText"), (W.QGroupBox, "setTitle"),
                      (W.QWizardPage, "setTitle"), (W.QWizardPage, "setSubTitle"), (W.QWidget, "setToolTip"),
                      (W.QWidget, "setWindowTitle"), (W.QLineEdit, "setPlaceholderText"), (W.QTableWidgetItem, "setText"),
                      (W.QListWidgetItem, "setText"), (W.QPlainTextEdit, "setPlaceholderText")):
        wrap_setter(cls, name)
    wrap_setter(W.QFormLayout, "addRow")
    wrap_setter(W.QTabWidget, "addTab", 1)
    wrap_setter(W.QWizard, "setButtonText", 1)
    wrap_setter(W.QComboBox, "addItem")
    wrap_list(W.QComboBox, "addItems")
    wrap_list(W.QTableWidget, "setHorizontalHeaderLabels")
    for name in ("question", "warning", "information", "critical"):
        orig = getattr(W.QMessageBox, name)

        def mb(parent, title, text, *a, _o=orig, **k):
            return _o(parent, tr(title), tr(text), *a, **k)
        setattr(W.QMessageBox, name, staticmethod(mb))
    for name in ("getOpenFileName", "getExistingDirectory", "getSaveFileName"):
        orig = getattr(W.QFileDialog, name)

        def fd(parent=None, caption="", *a, _o=orig, **k):
            return _o(parent, tr(caption), *a, **k)
        setattr(W.QFileDialog, name, staticmethod(fd))

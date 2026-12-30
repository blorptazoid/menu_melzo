"""Legge il menù settimanale Iperal (PDF) e aggiorna i dati dentro index.html.

Uso: python aggiorna.py menu.pdf index.html
Se qualcosa non torna si ferma con un errore e NON modifica la pagina.
"""
import datetime as dt, json, re, sys, unicodedata
import pdfplumber

GIORNI = ["lunedi", "martedi", "mercoledi", "giovedi", "venerdi", "sabato"]
MESI = "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre".split()
SEZIONI = [("primi", "🍝 Primi"), ("secondi", "🍖 Secondi"), ("contorni", "🥦 Contorni"),
           ("piattifreddi", "🥗 Piatti freddi"), ("perfinire", "🍰 Dolci e frutta")]
SPECIALE = "⭐ Piatto speciale"


class Errore(Exception):
    pass


def serve(cond, msg):
    if not cond:
        raise Errore(msg)


def norm(t):
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFD", t.lower()).encode("ascii", "ignore").decode())


# --- lettura del PDF -------------------------------------------------------

def parole(pagina):
    ws = pagina.extract_words(extra_attrs=["size"], keep_blank_chars=False)
    return [dict(x=w["x0"], y=w["top"], s=w["size"], t=w["text"]) for w in ws]


def righe(ws, tol=4):
    """Testo in ordine di lettura: righe dall'alto, poi da sinistra."""
    out = []
    for w in sorted(ws, key=lambda w: w["y"]):
        if out and abs(out[-1][0]["y"] - w["y"]) <= tol:
            out[-1].append(w)
        else:
            out.append([w])
    return " ".join(w["t"] for r in out for w in sorted(r, key=lambda w: w["x"]))


def periodo(ws):
    testo = righe([w for w in ws if w["y"] < 110 and w["x"] < 600 and 30 < w["s"] < 50], 12).lower()
    m = re.search(r"dal\s+(\d+)°?\s*([a-z]+)?\s*(\d{4})?\s*al\s+(\d+)°?\s*([a-z]+)\s*(\d{4})", testo)
    serve(m, f"periodo non riconosciuto: {testo!r}")
    g1, m1, a1, g2, m2, a2 = m.groups()
    serve(m2 in MESI and (m1 is None or m1 in MESI), f"mese non riconosciuto: {testo!r}")
    fine = dt.date(int(a2), MESI.index(m2) + 1, int(g2))
    mese1 = MESI.index(m1 or m2) + 1
    anno1 = int(a1) if a1 else fine.year - (mese1 > fine.month)
    lun = dt.date(anno1, mese1, int(g1))
    serve(lun.weekday() == 0 and 4 <= (fine - lun).days <= 6, f"periodo insolito: {lun} - {fine}")
    return lun


def euro(t):
    v = t.replace(".", ",")
    serve(1 <= float(v.replace(",", ".")) <= 25, f"prezzo insolito: {t}")
    return v


PREZZO = re.compile(r"^\d{1,2}[.,]\d{2}$")


def colonna(ws):
    """Piatti di un giorno: {sezione: [(nome, prezzo)]}; {} se il giorno non ha sezioni."""
    tit = {}
    for y in sorted({round(w["y"]) for w in ws if 16.5 < w["s"] < 20}):
        n = norm(righe([w for w in ws if 16.5 < w["s"] < 20 and abs(w["y"] - y) < 3]))
        for chiave, _ in SEZIONI:
            if n.startswith(chiave):
                tit[chiave] = y
    if not tit:
        return {}
    serve(len(tit) == len(SEZIONI), f"sezioni mancanti: trovate {list(tit)}")
    ordine = [tit[c] for c, _ in SEZIONI]
    serve(ordine == sorted(ordine), "sezioni in ordine diverso dal solito")
    res = {}
    for i, (chiave, nome) in enumerate(SEZIONI):
        y0, y1 = ordine[i] + 8, ordine[i + 1] - 4 if i + 1 < len(ordine) else ordine[i] + 75
        dentro = [w for w in ws if y0 < w["y"] < y1]
        punti = sorted(w["y"] for w in dentro if w["t"] == "•")
        prezzi = sorted([w for w in dentro if PREZZO.match(w["t"])], key=lambda w: (round(w["y"] / 6), w["x"]))
        testo = [w for w in dentro if w["t"] not in ("•", "€") and not PREZZO.match(w["t"]) and w["s"] > 12.35]
        serve(punti and prezzi, f"{nome}: piatti o prezzi mancanti")
        serve(all(w["y"] > punti[0] - 5 for w in testo), f"{nome}: testo prima del primo piatto")
        piatti = [(y, righe([w for w in testo if y - 5 < w["y"] < (punti[k + 1] - 5 if k + 1 < len(punti) else 9e9)]))
                  for k, y in enumerate(punti)]
        serve(all(len(n) > 3 for _, n in piatti), f"{nome}: nome di piatto vuoto")
        if chiave == "perfinire":
            serve(len(prezzi) in (1, 2), f"{nome}: prezzi insoliti")
            res[nome] = [(n, "–".join(euro(p["t"]) for p in sorted(prezzi, key=lambda w: w["x"])) + " €") for _, n in piatti]
            continue
        out, k = [], 0
        for p in prezzi:
            gruppo = 0
            while k < len(piatti) and piatti[k][0] <= p["y"] + 9:
                out.append((piatti[k][1], euro(p["t"]) + " €"))
                k += 1
                gruppo += 1
            serve(gruppo, f"{nome}: prezzo senza piatto")
        serve(k == len(piatti), f"{nome}: piatto senza prezzo")
        res[nome] = out
    return res


def speciali(ws):
    res = {}
    for h in ws:
        g = norm(h["t"])
        if g not in GIORNI or not 28 < h["s"] < 36:
            continue
        x0 = [0, 400, 785][min(2, int(h["x"] // 392))]
        zona = [w for w in ws if x0 <= w["x"] < x0 + 392 and h["y"] - 25 < w["y"] < h["y"] + 290]
        nome = righe([w for w in zona if 12.35 < w["s"] < 22 and w["t"] != "•" and w["y"] < h["y"] + 45])
        prezzi = [w["t"] for w in zona if w["s"] > 40 and PREZZO.match(w["t"])]
        if nome or prezzi:
            serve(len(nome) > 3 and len(prezzi) == 1, f"piatto speciale di {g} non chiaro: {nome!r} {prezzi}")
            res[g] = (nome, euro(prezzi[0]) + " €")
    return res


def leggi(percorso):
    with pdfplumber.open(percorso) as d:
        serve(len(d.pages) == 2, f"pagine: {len(d.pages)} invece di 2")
        p1, p2 = parole(d.pages[0]), parole(d.pages[1])
    lun = periodo(p1)
    base = [w for w in p1 if norm(w["t"]) == "lunedi" and w["s"] > 25]
    altro = [w for w in p1 if norm(w["t"]) == "martedi" and w["s"] > 25]
    serve(len(base) == 1 and len(altro) == 1, "intestazioni dei giorni non trovate")
    x, passo = base[0]["x"], altro[0]["x"] - base[0]["x"]
    serve(120 < passo < 220, f"larghezza delle colonne insolita: {passo}")
    spec, giorni, chiuso_prima = speciali(p2), {}, False
    for i, g in enumerate(GIORNI):
        data = (lun + dt.timedelta(i)).isoformat()
        ws = [w for w in p1 if x - 6 + i * passo <= w["x"] < x - 6 + (i + 1) * passo and w["y"] > base[0]["y"] - 6]
        menu = colonna(ws)
        if menu:
            serve(any(norm(w["t"]) == g for w in ws if w["s"] > 25), f"colonna di {g} non riconosciuta")
            serve(g in spec, f"manca il piatto speciale di {g}")
            giorni[data] = {SPECIALE: [spec[g]], **menu}
            chiuso_prima = False
        else:
            chiuso = any("chius" in norm(w["t"]) for w in ws)
            serve((chiuso or chiuso_prima) and g not in spec, f"{g}: né menù né chiusura chiara")
            giorni[data] = "Chiuso."
            chiuso_prima = True
    serve(any(isinstance(v, dict) for v in giorni.values()), "nessun giorno con il menù")
    giorni[(lun + dt.timedelta(6)).isoformat()] = "La domenica il ristorante è chiuso."
    return lun, giorni


# --- icone (indicative, dal nome del piatto) --------------------------------

def rx(s):
    return re.compile(s, re.I)


NO_G = rx(r"bleu|panat|impan|crosta|gratin|fritt|pastella|torta|hamburger|falafel|scaloppin|spezzatin|salm[iì]\b|tonnat|r[öo]sti"
          r"|goulash|gulasch|polpett|\bpizz(a|e|ett[ae])\b|cr[eê]p|crespell|quiche|sfogl|focacc|\bpane\b|crostin|crouton|farro|orzo|cous|bulgur|seitan"
          r"|cotolett|milanese|arancin|crocchett|sformat|flan|salsa|besciamel|ripien|dessert|\bdolc|torta|salsicc|ortolana|gnocch|lasagn|cannellon|pasta")
SI_G_2 = rx(r"al forno|arrost|grigli|vapore|erbe|piastra|less[oa]|bollit|rucola|pomodorin|insalata|paella|risott|^polenta")
PESCE = rx(r"pesce|tonn|salmon|orata|branzin|spada|polpo|gamber|merluzz|baccal|acciug|alici|sgombr|trota|platess|nasell|calamar|seppi|cozze"
           r"|vongol|di mare|scoglio|nizzarda|sardin|\bsarde\b|persico|halibut|crostace|surimi|pescator|totan|cernia|rombo|sogliol|stoccafiss")
CARNE = rx(r"carne|manzo|vitell|maial|poll[oi]\b|tacchin|cervo|conigl|agnell|anatra|cinghial|salsicc|speck|pancett|prosciutt|crudo|\bcotto\b|bresaola"
           r"|salam|mortadell|guancial|rag[uù]|bolognes|carbonar|amatrician|gricia|sottofesa|roast|hamburger|bleu|scaloppin|spezzatin|goulash|gulasch"
           r"|salm[iì]\b|gallett|cosciott|w[uü]rst|cotechin|zampone|lonza|arrost|spalla|coppa|nduja|luganega|\blard|faraona|tripp|ossobuc|brasat|stinco"
           r"|polpett|fegat|bacon|porchett|selvaggin|cacciator|straccett|tagliata|bistecc|costin|carr[eé]")
DUBBIO = rx(r"valtellinese|milanese|puttanesca|leggera|esotica|affumicat|bufalina|umido|insalata di fagioli|dessert|siciliana|mediterranea|contadina|mare e monti|boscaiola|parmentier")
VERDE = rx(r"caprin|taleggio|formagg|parmig|cacio|pecorin|zucc|spinac|ricott|carciof|asparag|verdur|pomodor|melanzan|peperon|patat|polenta|magro|pere\b"
           r"|curcuma|rucola|fungh|porcin|radicch|falafel|caprese|cavol|broccol|carot|ceci|bianchi di spagna|frutta|macedonia|vegetarian|pizzoccher|pesto"
           r"|r[öo]sti|finocch|fagiolin|cicori|erbett|noci|basilic|margherit|gorgonzol|zola|pisell|squacqueron|zafferano|insalata verde")


def icone(nome, sez):
    if sez == "🍝 Primi":
        g = bool(rx(r"^(riso|paella|polenta)").match(nome))
    elif sez in ("🍖 Secondi", SPECIALE):
        g = bool(SI_G_2.search(nome)) and not NO_G.search(nome)
    else:
        g = not NO_G.search(nome)
    if PESCE.search(nome):
        t = "p"
    elif not CARNE.search(nome) and not DUBBIO.search(nome) and VERDE.search(nome):
        t = "v"
    else:
        t = ""
    return f"{int(g)}|{t}"


# --- aggiornamento della pagina ---------------------------------------------

BLOCCO = re.compile(r'(<script type="application/json" id="data">)(.*?)(</script>)', re.S)


def solo_menu(giorni):
    """Nomi e prezzi soltanto, per capire se il menù è cambiato."""
    return {k: "chiuso" if isinstance(v, str) else {s: ["|".join(r.split("|")[:2]) for r in l] for s, l in v.items()}
            for k, v in giorni.items()}


def aggiorna(html, lun, giorni):
    m = BLOCCO.search(html)
    serve(m, "dati non trovati nella pagina")
    dati = json.loads(m[2])
    note = {}  # icone già assegnate in passato allo stesso piatto
    for w in reversed(dati["weeks"]):
        for v in w["days"].values():
            if isinstance(v, dict):
                for s, l in v.items():
                    for r in l:
                        n, _, resto = r.split("|", 2)
                        note[s, n] = resto
    nuovi = {}
    for k, v in giorni.items():
        if isinstance(v, str):
            nuovi[k] = v
            continue
        nuovi[k] = {}
        for s, piatti in v.items():
            if s == "🍰 Dolci e frutta" and len(piatti) == 1 and norm(piatti[0][0]) == "dessertfruttaomacedonia":
                p = piatti[0][1]
                piatti = [("Dessert", p), ("Frutta o macedonia", p)]
            for n, _ in piatti:
                serve(not re.search(r"[|<>]", n) and len(n) < 130, f"nome insolito: {n!r}")
            nuovi[k][s] = [f"{n}|{p}|{note.get((s, n)) or icone(n, s)}" for n, p in piatti]
    vecchia = next((w for w in dati["weeks"] if w["from"] == lun.isoformat()), None)
    if vecchia:
        if solo_menu(vecchia["days"]) == solo_menu(nuovi):
            return None
        for k, v in vecchia["days"].items():  # conserva i messaggi di chiusura già scritti
            if isinstance(v, str) and isinstance(nuovi.get(k), str):
                nuovi[k] = v
    settimane = [w for w in dati["weeks"] if w["from"] != lun.isoformat()] + [{"from": lun.isoformat(), "days": nuovi}]
    settimane = sorted(settimane, key=lambda w: w["from"], reverse=True)[:3]
    corpo = '{"pdf":' + json.dumps(dati["pdf"]) + ',"weeks":[\n' + ",\n".join(json.dumps(w, ensure_ascii=False) for w in settimane) + "\n]}"
    json.loads(corpo)
    return html[: m.start(2)] + corpo + html[m.end(2):]


def main(pdf, pagina):
    lun, giorni = leggi(pdf)
    oggi = dt.date.today()
    serve(-14 <= (lun - oggi).days <= 14, f"settimana del {lun} troppo lontana da oggi")
    html = open(pagina, encoding="utf-8").read()
    nuovo = aggiorna(html, lun, giorni)
    if nuovo is None:
        print("Già aggiornato:", lun)
        return
    open(pagina, "w", encoding="utf-8").write(nuovo)
    print("Aggiornato: settimana del", lun)


if __name__ == "__main__":
    try:
        main(sys.argv[1], sys.argv[2])
    except Errore as e:
        print("ERRORE:", e)
        sys.exit(1)

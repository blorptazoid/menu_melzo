# Menù Melzo

Pagina non ufficiale con il menù del giorno: https://blorptazoid.github.io/menu_melzo/

`aggiorna.py` legge il PDF settimanale pubblicato da Iperal e aggiorna i dati in `index.html`.
Gira da solo con GitHub Actions (`.github/workflows/menu.yml`). Se il PDF cambia formato si ferma,
lascia la pagina com'è e apre una segnalazione in "Issues".

# IPTV Italia · Svizzera

Generatore Python di playlist M3U in ordine LCN italiano, con RSI subito dopo
i principali canali italiani e guida XMLTV tramite `iptv-org/epg`.

**Stato iniziale: contenuti di terzi sospesi (`withheld`).** La verifica del
7 dicembre 2026 non ha identificato autorizzazioni per redistribuire la sorgente
Netplus, gli endpoint, i loghi o i palinsesti. La build produce perciò una
playlist senza canali, un XMLTV gzip valido senza programmi e una pagina che
spiega il motivo. Non è una playlist già utilizzabile per guardare la TV.
Le evidenze e la procedura di autorizzazione sono in [RIGHTS.md](docs/RIGHTS.md).

GitHub Pages non è ancora attivo: l'API GitHub ha restituito HTTP 422 perché
il piano attuale non supporta Pages per questo repository privato. Il codice
non modifica la visibilità del repository e non acquista un piano GitHub.

## Funzionalità

- Sorgente configurata: <https://iptv-ch.github.io/netplus.mpd>, una M3U estesa
  contenente URL DASH, non un singolo manifest MPD.
- Catalogo di 20 canali, nomi normalizzati, categorie, `tvg-id`, deduplicazione
  e preferenza per la migliore variante autorizzata.
- Ordine: LCN 1–9, RSI LA 1, RSI LA 2, poi le altre LCN crescenti. RSI non
  altera i numeri italiani e non riceve una LCN italiana inventata.
- Loghi dalla sorgente solo con permesso per l'URL specifico. Nessuna copia
  locale di immagini di terzi.
- Raccolta EPG selettiva da `guidatv.sky.it` e `tv.blue.ch` usando una versione
  fissata di `iptv-org/epg`; associazioni esplicite e output XMLTV unificato.
- Gzip riproducibile, fusi orari XMLTV espliciti, controllo di guide scadute,
  rimozione delle immagini dei programmi e validazione degli ID.
- Concessioni separate per sorgente, link ai flussi, loghi e palinsesti.
  Mancanza, scadenza o revoca di una concessione comportano esclusione.
- Test senza rete; Actions alle **00:17 e 12:17 UTC**, oltre a push su `main`,
  pull request e avvio manuale. La pianificazione GitHub può subire ritardi.
- Pubblicazione del solo contenuto validato di `public/`; verifica degli URL
  dopo il deploy mediante hash SHA-256, XMLTV, diritti e SHA del commit.

Dettagli e anomalie note: [catalogo e fonti LCN](docs/CHANNELS.md).
I canali mancanti non vengono inventati: attualmente TV8 è assente. La voce
“Italiana HD” è associata a Rai Scuola su conferma del proprietario del progetto.
Un URL senza `EXTINF` dopo La5 viene
segnalato e ignorato; non diventa un secondo canale.

## Uso locale

Python **3.9 o successivo**, sola libreria standard. Non servono pacchetti pip.

```sh
python3 -m unittest discover -s tests -v
python3 -m iptv prepare
python3 -m iptv build
python3 -m iptv validate
```

Con il registro attuale questi comandi non accedono a sorgenti di terzi.
`prepare` scarica la playlist solo quando la sua derivazione è autorizzata.
`build` e `validate` ricontrollano tutte le concessioni alla data UTC corrente.

Per una verifica in sola lettura della sorgente reale, senza salvare la playlist
o interrogare gli endpoint dei flussi:

```sh
python3 -m iptv audit
```

L'audit stampa soltanto conteggi, ID riconosciuti, anomalie e hash della sorgente.
Una risposta HTTP positiva non attiva alcun diritto di pubblicazione.

Quando sono state registrate concessioni effettive anche per i palinsesti:

```sh
git clone https://github.com/iptv-org/epg.git .epg
git -C .epg checkout e0acda652b2a24d21df2f1fc7ec6eb71f739be15
npm --prefix .epg ci
python3 -m iptv prepare
python3 -m iptv collect
python3 -m iptv build
python3 -m iptv validate
```

La raccolta usa Node.js 22 in CI, scarica tre giorni e limita la concorrenza
a due richieste. Senza concessioni EPG, `collect` non esegue il grabber.
Non usa URL presunti come `iptv-org.github.io/epg/guides/it.xml`: esegue
il generatore ufficiale sui soli canali autorizzati. I file di lavoro sono
ignorati da Git e non vengono caricati negli artefatti Pages.

## Configurazione

Lo script preesistente `scripts/update.py` è conservato per l'uso privato:
non applica il registro dei diritti e non è eseguito dal workflow Pages.
Il suo percorso `output/` è ignorato da Git e non è un artefatto pubblicabile.
Per generare contenuti destinati alla pubblicazione usare esclusivamente
la pipeline `python3 -m iptv` descritta qui.

| File | Contenuto |
| --- | --- |
| `config/settings.json` | Sorgente, URL del sito, revisione EPG |
| `config/channels.json` | Nomi, alias, LCN, categorie e associazioni EPG |
| `config/rights.json` | Concessioni documentate; tutte sospese per impostazione iniziale |
| `docs/RIGHTS.md` | Evidenze, scope richiesti, attribuzioni e revoca |

Per cambiare la revisione EPG, aggiornare sia `settings.json` sia il checkout
nel workflow; ricontrollare gli ID e le condizioni delle fonti. I test rilevano
revisioni incoerenti. Un nuovo endpoint o un nuovo logo non eredita il permesso
del vecchio URL. Non basta impostare un booleano: occorre documentare la
concessione effettiva secondo [RIGHTS.md](docs/RIGHTS.md).

## GitHub Actions e Pages

Il workflow testa Python 3.9 e 3.13. Solo dopo i test prepara la sorgente,
esegue eventualmente il grabber, genera e valida cinque file pubblici:

| File | Funzione |
| --- | --- |
| `playlist.m3u` | Playlist con URL assoluto della guida |
| `epg.xml.gz` | XMLTV compresso |
| `status.json` | Stato, conteggi, esclusioni, hash e commit |
| `index.html` | Stato leggibile e collegamenti |
| `.nojekyll` | Disabilita elaborazioni Jekyll |

L'artefatto Actions ha conservazione di un giorno. `ready` significa che
esistono canali e programmi autorizzati; `playlist_only` indica canali senza
palinsesti pubblicabili; `withheld` indica zero canali. I conteggi e le
esclusioni mostrano la copertura effettiva, che può essere parziale.

Per attivare il deploy, il proprietario deve scegliere un piano che supporti
Pages privato oppure autorizzare esplicitamente il passaggio del repository
a pubblico. Poi selezionare **Settings → Pages → Source: GitHub Actions** e
avviare il workflow. Con Pages disabilitato, build e artefatto sono prodotti,
ma il deploy viene saltato con una spiegazione nel riepilogo Actions.
Il sito Pages può essere pubblico anche quando il repository resta privato.

URL previsti (da considerare operativi solo dopo un deploy verificato):

- <https://gpx75.github.io/iptv-italia-ch/>
- <https://gpx75.github.io/iptv-italia-ch/playlist.m3u>
- <https://gpx75.github.io/iptv-italia-ch/epg.xml.gz>
- <https://gpx75.github.io/iptv-italia-ch/status.json>

```sh
python3 -m iptv verify --url https://gpx75.github.io/iptv-italia-ch
```

La verifica scarica playlist, guida, pagina e stato, valida formato, hash, ID, ordine, concessioni
e freschezza (massimo 26 ore); non apre i flussi video. Il workflow verifica
anche il commit esatto ed effettua tentativi per la propagazione della CDN.
Un player può applicare restrizioni geografiche o richiedere un abbonamento;
non vengono aggirati DRM, autenticazione o limiti territoriali.

In caso di errore della sorgente o della guida autorizzata il workflow fallisce
senza sostituire la pubblicazione precedente. Una revoca urgente richiede
controllare l'esito del deploy; Pages e i client possono avere copie in cache.
Per ritirare tutti i contenuti impostare `source.status` a `revoked` e
rieseguire il workflow: il risultato vuoto viene generato senza dipendere
dalla raggiungibilità delle fonti.

## Test e licenze

I test coprono parsing M3U e righe orfane, ordine LCN/RSI, associazioni e
conflitti, varianti duplicate, concessioni mancanti/scadute/revocate, separazione
dei diritti sui loghi, importazione italiana e svizzera, XML ostile, fusi orari,
guide scadute, build vuote/autorizzate, contaminazione degli artefatti e
integrità dei file pubblicati. Il percorso del grabber è verificato con
input sintetici; la raccolta live rimane disabilitata finché mancano i diritti.

Codice, documentazione e test originali: [MIT](LICENSE). Software EPG:
[Unlicense](https://github.com/iptv-org/epg/blob/e0acda652b2a24d21df2f1fc7ec6eb71f739be15/LICENSE).
Nessuna di queste licenze concede diritti sui contenuti di terzi.

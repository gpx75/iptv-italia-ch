# Verifica dei diritti

Revisione: 7 dicembre 2026. Esito: **nessuna autorizzazione documentata per
pubblicare la playlist Netplus, i suoi flussi/loghi o i palinsesti raccolti**.
Il codice e la documentazione originali sono pubblicabili; gli artefatti
iniziali contengono soltanto intestazioni valide e lo stato `withheld`.

## Evidenze e decisioni

| Risorsa | Evidenza primaria | Decisione di pubblicazione |
| --- | --- | --- |
| Playlist sorgente | Il [README di iptv-ch](https://github.com/iptv-ch/iptv-ch.github.io) e l'intestazione di [netplus.mpd](https://iptv-ch.github.io/netplus.mpd) indicano uso domestico privato. L'API GitHub `/license` restituisce 404, quindi non è stata identificata una licenza standard. | Nessun diritto di ripubblicare una playlist derivata documentato: bloccata. L'assenza di licenza riconosciuta non è una concessione di diritti. |
| Flussi Netplus | Le [condizioni dell'operatore](https://www.netplus.ch/fr/mentions-legales/) e le [condizioni TV Mobile](https://www.netplus.ch/media/document/0/conditions-particulieres-tv-mobile-netplus.pdf) descrivono limiti di uso privato. | Nessuna concessione identificata per distribuire pubblicamente questi endpoint tramite un altro servizio. Non vengono verificati o scaricati segmenti audio/video. |
| RSI | Le [condizioni RSI/SSR](https://www.rsi.ch/la-rsi/Condizioni-di-utilizzo--1869737.html) disciplinano diritti e utilizzo dei contenuti. | La fruibilità sul sito dell'emittente non documenta diritti di redistribuzione tramite questo progetto. Esclusa senza concessione specifica. |
| Loghi | I riferimenti nella sorgente puntano a `picserve.netplus.ch`; non è stata trovata una concessione di riuso applicabile al progetto. | Esclusi anche come `tvg-logo` finché non autorizzati separatamente. Nessun logo scaricato o copiato. |
| Software EPG | La [LICENSE di iptv-org/epg](https://github.com/iptv-org/epg/blob/e0acda652b2a24d21df2f1fc7ec6eb71f739be15/LICENSE) è Unlicense. | Il software può essere utilizzato. La licenza del software non è una licenza sui contenuti dei siti interrogati. |
| EPG italiana | Le [note legali Sky](https://www.sky.it/info/note-legali.html) riservano diritti sui contenuti. Il grabber `guidatv.sky.it` è un mezzo tecnico di accesso. | Nessun permesso di redistribuzione XMLTV identificato: raccolta e pubblicazione disabilitate. |
| EPG svizzera | Le [condizioni Swisscom blue TV](https://www.swisscom.ch/content/dam/swisscom/nl/rechtliches/res/nutzungsbedingungen-blue-app-en.pdf) non forniscono una concessione individuata per questo mirror XMLTV. | Il supporto tecnico di `tv.blue.ch` in iptv-org non documenta il diritto di ripubblicare i dati: raccolta e pubblicazione disabilitate. |

Questa è una verifica documentale delle fonti consultate, non una dichiarazione
che ogni collegamento a un canale sia vietato. La regola richiesta per questo
progetto è pubblicare soltanto risorse con autorizzazione riscontrabile. Accesso
HTTP 200, assenza di DRM, disponibilità gratuita, abbonamento personale e uso
non commerciale non vengono considerati prove sufficienti di tale autorizzazione.

## Registro delle concessioni

`config/rights.json` è l'unico registro usato dalla pipeline. Non esiste un flag
per saltare i controlli. Ogni concessione approvata deve avere:

- `status: "approved"`, `rights_holder`, `reviewer`, `basis` ed `evidence_url` HTTPS;
- `reviewed_on` e `valid_until` in formato `YYYY-MM-DD`, non scaduti né futuri;
- `territory: "worldwide"`: GitHub Pages non limita l'accesso al solo territorio svizzero;
- `resources`: elenco di URL esatti (o nomi esatti dei siti per l'EPG), senza wildcard;
- `channels`: ID esatti del catalogo per flussi, loghi ed EPG;
- `scope` specifico per la risorsa, secondo la tabella seguente.

| Sezione | Scope | Risorsa |
| --- | --- | --- |
| `source` (oggetto) | `playlist-derivative` | URL esatto della playlist sorgente |
| `streams` (lista) | `stream-link-publication` | URL esatto del flusso, canale per canale |
| `logos` (lista) | `logo-link-publication` | URL esatto dell'immagine, canale per canale |
| `epg` (lista) | `xmltv-redistribution` | `guidatv.sky.it` oppure `tv.blue.ch`, con i canali coperti |

Il revisore deve verificare che la prova copra l'uso pubblico nel progetto,
la derivazione della playlist e i diritti eventualmente detenuti da terzi.
`approved` registra quella verifica: il codice non autentica documenti o firme,
né interpreta automaticamente condizioni contrattuali. `basis` deve indicare
come vengono soddisfatti anche attribuzioni e altre condizioni applicabili.
Non inserire credenziali, documenti riservati o concessioni di esempio nel registro.

Se una concessione copre soltanto l'uso privato o il territorio CH, non è idonea
alla pubblicazione su Pages. Per approvare un canale servono sia i diritti
sulla sorgente sia quelli sul suo endpoint; loghi ed EPG restano indipendenti.
Per revocare una risorsa, rimuovere la concessione o impostarla su `revoked`
e avviare immediatamente il workflow. La scadenza è inclusiva fino alla fine
del giorno UTC indicato; la rimozione avviene alla successiva pubblicazione.
Pages e i client possono mantenere copie in cache: la schedulazione non è
una revoca istantanea delle copie già distribuite.

## Confini delle licenze

La [licenza MIT](../LICENSE) copre soltanto codice, test e documentazione
originali del progetto. Non concede diritti su marchi, loghi, flussi, palinsesti
o dati delle fonti. Il progetto non contiene una copia della playlist Netplus
né immagini o palinsesti di terzi. I test usano dati sintetici su `example.org`.


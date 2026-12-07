# Catalogo, LCN e associazioni

Revisione manuale: 7 dicembre 2026. Il catalogo è una selezione nazionale
italiana più RSI. Non è il piano LCN completo e non include le emittenti locali,
le cui assegnazioni possono dipendere dall'area tecnica.

L'ordine è LCN 1–9, RSI LA 1, RSI LA 2, poi le altre LCN crescenti.
I numeri italiani non vengono spostati per inserire RSI. Alcuni player ignorano
l'ordine M3U o riordinano per `tvg-chno`: in quel caso scegliere l'ordine della
playlist nel player. Non vengono inventate LCN italiane per i due canali svizzeri.

| LCN | Canale | tvg-id di uscita |
| --- | --- | --- |
| 1 | Rai 1 | Rai1.it |
| 2 | Rai 2 | Rai2.it |
| 3 | Rai 3 | Rai3.it |
| 4 | Rete 4 | Rete4.it |
| 5 | Canale 5 | Canale5.it |
| 6 | Italia 1 | Italia1.it |
| 7 | LA7 | LA7.it |
| 8 | TV8 | TV8.it |
| 9 | Nove | Nove.it |
| — | RSI LA 1 | RSILa1.ch |
| — | RSI LA 2 | RSILa2.ch |
| 29 | LA7 Cinema | LA7d.it |
| 30 | La5 | La5.it |
| 42 | Rai Gulp | RaiGulp.it |
| 48 | Rai News 24 | RaiNews24.it |
| 52 | DMAX | DMAX.it |
| 54 | Rai Storia | RaiStoria.it |
| 57 | Rai Scuola | RaiScuola.it |
| 58 | Rai Sport | RaiSport.it |
| 70 | Radio Italia TV | RadioItaliaTV.it |

Fonti di riferimento: [piano LCN AGCOM](https://www.agcom.it/competenze/media/servizi-media/numerazione-automatica-lcn),
[numerazione Rai](https://www.televideo.rai.it/televideo/pub/catturaSottopagine.jsp?pagina=749&regione=),
[LA7 Cinema al 29](https://www.la7.it/la7/nasce-la7-cinema),
[La5 al 30](https://mediasetinfinity.mediaset.it/news/mediasetinfinity/lovereasongeteven/love-reason-get-even-serie-la5_SE000000002332_t3QkL7EiMlgSskSOb1KnnAh),
[Radio Italia TV al 70](https://www.radioitalia.it/news/irama-la-sua-antologia-della-vita-e-della-morte-arriva-su-radio-italia-tv-656052).
Le LCN sono configurabili: variazioni editoriali richiedono revisione, non un
aggiornamento cieco basato sul nome ricevuto.

## Associazioni EPG

`config/channels.json` contiene i riferimenti esatti a `site`, `site_id`,
`xmltv_id` e `lang`. Sono stati confrontati con i file di
[Sky](https://github.com/iptv-org/epg/blob/e0acda652b2a24d21df2f1fc7ec6eb71f739be15/sites/guidatv.sky.it/guidatv.sky.it.channels.xml)
e [blue TV](https://github.com/iptv-org/epg/blob/e0acda652b2a24d21df2f1fc7ec6eb71f739be15/sites/tv.blue.ch/tv.blue.ch.channels.xml)
della revisione fissata. I suffissi come `@HD` e `@SD` sono ID del palinsesto
in ingresso; l'uscita usa esattamente il `tvg-id` della playlist. L'associazione
a una guida SD non modifica la qualità del flusso selezionato.

- TV8 è nel catalogo ma manca nella sorgente osservata: non viene aggiunto un URL inventato.
- La sorgente chiama `raiscuola.it` **Italiana HD**. Il proprietario del progetto
  ha confermato l'associazione a Rai Scuola: l'alias esplicito `Italiana`
  mantiene nome Rai Scuola, LCN 57 e guida `RaiScuola.it@SD`. La conferma
  riguarda l'identità del canale e non modifica i permessi di pubblicazione.
- LA7 Cinema conserva l'ID storico `LA7d.it` usato dalla guida blue TV; il nome
  e la LCN sono aggiornati. La voce Sky denominata LA7 con ID LA7d non è usata.
- `VideoItalia.it`/Video Italia è associato a `RadioItaliaTV.it` tramite la
  voce Video Italia TV, `site_id=647`, del catalogo blue TV.
- `Raisport1.it` viene normalizzato a `RaiSport.it`.

Audit HTTP della sorgente: 189 voci leggibili, 19 canali associati
(17 italiani e 2 RSI, includendo l'alias Rai Scuola confermato); SHA-256
`c3f0f92c215b17cf17d0a4f8af3c276a44656663dc693b27f2fffea58b45a27f`.
È presente un URL orfano alla riga 282, ignorato. Questo audit verifica il
formato e le identità, non autorizza la pubblicazione e non testa la riproduzione.

Sono accettate differenze di maiuscole, spazi e suffissi di qualità. Il nome
deve concordare con un ID riconosciuto, quando presente. Non si usa ricerca
approssimativa. Duplicati: migliore variante autorizzata, poi URL in ordine
lessicografico; una sola voce per ID. Canali sconosciuti non sono pubblicati.

# Party Mixer DJ – sito web

Sito statico dell'app (GitHub Pages, branch `main`, cartella radice):
<https://partymixer.it/> (dominio in `CNAME`, DNS su Register.it)

- `/` sceglie la lingua (hash, scelta salvata, lingua del browser) e rimanda a `/<lingua>/`
- `/<lingua>/` pagina dell'app in 6 lingue (it, en, de, es, fr, pt)
- `/<lingua>/manual/` manuale online, lo stesso che c'è nell'app
- `/privacy/` informativa sulla privacy (scritta a mano, URL usato nella scheda Play: non spostare)
- `/video/` video per la dichiarazione del servizio in primo piano su Play

## Rigenerare

Pagine delle lingue, manuale, screenshot e `sitemap.xml` sono generati dai testi e dalle immagini
della scheda Play (`fastlane/`) e dal manuale dell'app, presi da HEAD del repo Android:

```bash
python3 tools/build_site.py ../party-mixer-android
```

Serve Python 3 con Pillow. Non modificare a mano i file generati: si rifanno a ogni build.
I testi dell'interfaccia del sito (menu, pulsanti) sono nel dizionario `UI` dello script.
Font: Space Grotesk (SIL Open Font License).

/* Banner cookie + Google Analytics 4 solo dopo il consenso.
   Uso: <script src="/assets/consent.js" data-ga="G-XXXX" data-lang="it" defer></script>
   Finché il visitatore non accetta, gtag.js non viene nemmeno scaricato: nessun cookie, nessuna richiesta a Google.
   La scelta resta in localStorage ("pm-consent" = granted | denied) e si cambia dal link "Cookie" nel footer. */
(function () {
  var me = document.currentScript, GA = me && me.dataset.ga, KEY = 'pm-consent';
  if (!GA) return;
  var T = {
    it: ['Usiamo cookie statistici (Google Analytics) per capire quante persone visitano il sito e quali pagine leggono. Partono solo se accetti.', 'Accetta', 'Rifiuta', 'Privacy'],
    en: ['We use analytics cookies (Google Analytics) to understand how many people visit the site and which pages they read. They only run if you accept.', 'Accept', 'Reject', 'Privacy'],
    de: ['Wir verwenden Statistik-Cookies (Google Analytics), um zu verstehen, wie viele Menschen die Website besuchen und welche Seiten sie lesen. Sie werden nur gesetzt, wenn du zustimmst.', 'Akzeptieren', 'Ablehnen', 'Datenschutz'],
    es: ['Usamos cookies estadísticas (Google Analytics) para saber cuántas personas visitan el sitio y qué páginas leen. Solo se activan si aceptas.', 'Aceptar', 'Rechazar', 'Privacidad'],
    fr: ['Nous utilisons des cookies de mesure d\'audience (Google Analytics) pour savoir combien de personnes visitent le site et quelles pages elles lisent. Ils ne s\'activent que si tu acceptes.', 'Accepter', 'Refuser', 'Confidentialité'],
    pt: ['Usamos cookies estatísticos (Google Analytics) para entender quantas pessoas visitam o site e quais páginas leem. Eles só são ativados se você aceitar.', 'Aceitar', 'Recusar', 'Privacidade']
  };
  var lang = me.dataset.lang || (T[location.hash.slice(1)] ? location.hash.slice(1) : (document.documentElement.lang || 'en').slice(0, 2));
  var t = T[lang] || T.en;

  function get() { try { return localStorage.getItem(KEY); } catch (e) { return null; } }
  function set(v) { try { localStorage.setItem(KEY, v); } catch (e) {} }

  var loaded = false;
  function load() {
    if (loaded) return; loaded = true;
    window.dataLayer = window.dataLayer || [];
    window.gtag = function () { dataLayer.push(arguments); };
    gtag('consent', 'default', { ad_storage: 'denied', ad_user_data: 'denied', ad_personalization: 'denied', analytics_storage: 'granted' });
    gtag('js', new Date());
    gtag('config', GA, { allow_google_signals: false, allow_ad_personalization_signals: false, cookie_expires: 60 * 60 * 24 * 425 });
    var s = document.createElement('script');
    s.async = true; s.src = 'https://www.googletagmanager.com/gtag/js?id=' + encodeURIComponent(GA);
    document.head.appendChild(s);
  }
  function clearGa() {
    // revoca: cancella i cookie _ga* del dominio e ricarica, così gtag non resta in memoria
    document.cookie.split(';').forEach(function (c) {
      var n = c.split('=')[0].trim();
      if (/^_ga/.test(n)) ['', '.' + location.hostname, location.hostname].forEach(function (d) {
        document.cookie = n + '=; Max-Age=0; path=/' + (d ? '; domain=' + d : '');
      });
    });
  }

  var bar;
  var CSS = '.consent{position:fixed;left:1rem;right:1rem;bottom:1rem;z-index:50;max-width:40rem;margin:0 auto;background:#12141A;color:#EEF0F6;border:1px solid #2E323E;border-radius:16px;padding:1rem 1.1rem;box-shadow:0 12px 40px rgba(0,0,0,.5);font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}.consent p{margin:0 0 .75rem}.consent a{color:#45C8FF}.consent-btns{display:flex;gap:.6rem;flex-wrap:wrap;justify-content:flex-end}.consent .btn{padding:.55rem 1.1rem;cursor:pointer;font:inherit;font-weight:600;background:transparent;color:#EEF0F6;border:1px solid #2E323E;border-radius:12px}.consent .btn:hover{border-color:#45C8FF}.consent[hidden],[data-consent-open][hidden]{display:none!important}';
  function show() {
    if (bar) { bar.hidden = false; return; }
    var st = document.createElement('style'); st.textContent = CSS; document.head.appendChild(st);
    bar = document.createElement('div');
    bar.className = 'consent'; bar.setAttribute('role', 'dialog'); bar.setAttribute('aria-live', 'polite');
    bar.setAttribute('aria-label', 'Cookie');
    var p = document.createElement('p'); p.textContent = t[0] + ' ';
    var a = document.createElement('a'); a.href = '/privacy/#' + lang; a.textContent = t[3]; p.appendChild(a);
    var row = document.createElement('div'); row.className = 'consent-btns';
    function btn(label, cls, v) {
      var b = document.createElement('button'); b.type = 'button'; b.className = cls; b.textContent = label;
      b.addEventListener('click', function () {
        var was = get(); set(v); bar.hidden = true;
        if (v === 'granted') load();
        else if (was === 'granted') { clearGa(); location.reload(); }
      });
      return b;
    }
    // stesso peso visivo per le due scelte (nessun "dark pattern")
    row.appendChild(btn(t[2], 'btn ghost', 'denied'));
    row.appendChild(btn(t[1], 'btn ghost', 'granted'));
    bar.appendChild(p); bar.appendChild(row);
    document.body.appendChild(bar);
  }

  function init() {
    document.querySelectorAll('[data-consent-open]').forEach(function (el) {
      el.hidden = false;
      el.addEventListener('click', function (e) { e.preventDefault(); show(); });
    });
    var c = get();
    if (c === 'granted') load(); else if (c !== 'denied') show();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();

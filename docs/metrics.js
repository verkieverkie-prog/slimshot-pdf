/* Website only. The extension does not load analytics. */
(() => {
  if (location.protocol !== 'https:' || window.self !== window.top || navigator.doNotTrack === '1' || navigator.globalPrivacyControl || window.goatcounter) return;
  const pages = {index: '/slimshot-pdf/', pro: '/slimshot-pdf/pro.html', privacy: '/slimshot-pdf/privacy.html'};
  const key = document.body.dataset.page;
  if (!Object.hasOwn(pages, key)) return;

  // Count marked arrivals on Pro, never both an outbound click and its arrival.
  const url = new URL(location.href);
  const upgrade = key === 'pro' && ['site', 'ext'].includes(url.searchParams.get('src'));
  if (upgrade) {
    url.searchParams.delete('src');
    history.replaceState(history.state, '', url); // A refresh is just a pageview.
  }

  const gc = window.goatcounter = {no_onload: true, no_events: true};
  const script = document.createElement('script');
  script.dataset.goatcounter = 'https://slimshotpdf.goatcounter.com/count';
  script.src = 'https://gc.zgo.at/count.js';
  script.crossOrigin = 'anonymous';
  script.referrerPolicy = 'no-referrer';
  script.integrity = 'sha384-2UjvVpptg4JlEVgJI2PdscrjOjPcil/4F1ZvIMJ81CShQnEDSlPI+l4PfogvTLYi';
  script.onload = () => {
    // The pinned script otherwise adds location.search even with a custom path.
    // Only these fixed application values enter its URL/beacon builder.
    gc.get_data = ({path, event}) => ({p: path, e: event});
    gc.count({path: pages[key]});
    if (upgrade) gc.count({path: 'event/pro-upgrade-clicked', event: true});
  };
  document.head.appendChild(script);
})();

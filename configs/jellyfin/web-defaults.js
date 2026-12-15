/* Ohara: default for Jellyfin Web's "Still Watching Prompt".
 *
 * The web client keeps this choice in the browser only, per signed-in user, and
 * falls back to "disabled". This sets the preset named on the script tag for a
 * user who has no saved choice in this browser; any saved choice, including
 * "disabled", is left alone. See docs/jellyfin-theme.md.
 */
(function () {
  'use strict';
  var script = document.currentScript;
  var preset = script && script.getAttribute('data-ohara-still-watching');
  if (['short', 'default', 'long', 'veryLong'].indexOf(preset) === -1) return;

  function apply() {
    try {
      var servers = (JSON.parse(localStorage.getItem('jellyfin_credentials') || '{}').Servers) || [];
      servers.forEach(function (server) {
        if (!server || !/^[0-9a-fA-F-]{32,36}$/.test(server.UserId || '')) return;
        var key = server.UserId + '-stillWatchingPrompt';
        if (localStorage.getItem(key) === null) localStorage.setItem(key, preset);
      });
    } catch (error) {
      /* Storage is unavailable or unreadable: keep the client's own default. */
    }
  }

  apply();
  /* A sign-in after this page loaded stores the user later; the client then navigates. */
  window.addEventListener('hashchange', apply);
  window.addEventListener('popstate', apply);
  document.addEventListener('viewshow', apply);
})();

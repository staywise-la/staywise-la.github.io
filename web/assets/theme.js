// Light / dark mode switch for every page. Loaded in <head> (not deferred) so the saved
// choice is applied before the page is drawn. Without a saved choice the page follows
// the system setting (site.css). The choice is kept in localStorage on this device only.
(() => {
  const KEY = "staywise-theme";
  const root = document.documentElement;
  const saved = (() => { try { return localStorage.getItem(KEY); } catch { return null; } })();
  if (saved === "light" || saved === "dark") root.dataset.theme = saved;

  const current = () => root.dataset.theme ||
    (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
  const label = (btn) => {
    const next = current() === "dark" ? "light" : "dark";
    btn.setAttribute("aria-label", `Switch to ${next} mode`);
    btn.title = `Switch to ${next} mode`;
  };

  document.addEventListener("DOMContentLoaded", () => {
    const btn = document.getElementById("theme-toggle");
    if (!btn) return;
    label(btn);
    btn.addEventListener("click", () => {
      const next = current() === "dark" ? "light" : "dark";
      root.dataset.theme = next;
      try { localStorage.setItem(KEY, next); } catch { /* private mode: not saved */ }
      label(btn);
    });
    // Keep the label right if the system setting changes while no choice is saved.
    matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => label(btn));
  });
})();

// Inside the opaque sandbox. No real browser storage or workspace API access.
(() => {
  let values = new Map();
  try { values = new Map(JSON.parse(window.name)); } catch { /* Empty preview. */ }
  window.name = "";
  const save = () => parent.postMessage(JSON.stringify([...values]), "*");
  Object.defineProperty(window, "localStorage", {
    value: {
      get length() { return values.size; },
      key: (i) => [...values.keys()][i] ?? null,
      getItem: (k) => values.get(String(k)) ?? null,
      setItem(k, v) { values.set(String(k), String(v)); save(); },
      removeItem(k) { values.delete(String(k)); save(); },
      clear() { values.clear(); save(); },
    },
  });
})();

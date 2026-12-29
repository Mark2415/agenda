// 📪 Dibuat oleh Mark (github.com/Mark2415)
// Shows notices as browser notifications. Runs only while the app's tab is open.
(({ user, notices, button }) => {
  const flag = `agenda-notify-${user}`, seenKey = `agenda-seen-${user}`;
  const isOn = () => "Notification" in window && Notification.permission === "granted" && localStorage.getItem(flag) === "on";
  const show = (title, body, tag) => {
    // Most phone browsers refuse this constructor.
    try {
      const popup = new Notification(title, { body, tag });
      popup.onclick = () => { window.focus(); popup.close(); };
      return true;
    } catch { return false; }
  };
  const remember = (keys) => {
    const old = JSON.parse(localStorage.getItem(seenKey) || "[]").filter((k) => !keys.includes(k));
    localStorage.setItem(seenKey, JSON.stringify([...old, ...keys].slice(-500)));
  };

  if (notices) {
    window.agendaNoticeKeys = notices.map((n) => n.key);
    if (!isOn()) return;
    const seen = JSON.parse(localStorage.getItem(seenKey) || "[]");
    const fresh = notices.filter((n) => !seen.includes(n.key));
    // Saved first: a second open tab then finds nothing new.
    remember(window.agendaNoticeKeys);
    fresh.slice(0, 3).forEach((n) => show(n.title, n.body, n.key));
    if (fresh.length > 3) show("Agenda", `${fresh.length - 3} pemberitahuan lain`, "agenda-more");
  }

  const element = button && document.getElementById(button);
  if (element) {
    const label = () => {
      const blocked = "Notification" in window && Notification.permission === "denied";
      element.disabled = blocked || !("Notification" in window);
      element.textContent = !("Notification" in window) ? "Notifikasi tidak didukung di perangkat ini"
        : blocked ? "Notifikasi diblokir browser" : isOn() ? "Matikan notifikasi" : "Aktifkan notifikasi";
    };
    element.onclick = async () => {
      if (isOn()) { localStorage.removeItem(flag); return label(); }
      if ((await Notification.requestPermission()) !== "granted") return label();
      // What is already on the screen is not news.
      remember(window.agendaNoticeKeys || []);
      if (show("Agenda", "Notifikasi aktif", "agenda-on")) { localStorage.setItem(flag, "on"); return label(); }
      element.disabled = true;
      element.textContent = "Notifikasi tidak didukung di perangkat ini";
    };
    label();
  }
})

self.addEventListener("push", (event) => {
  let payload;
  try {
    payload = event.data ? event.data.json() : {};
  } catch {
    payload = { title: "AI Medical reminder", body: event.data?.text() || "" };
  }
  event.waitUntil(
    self.registration.showNotification(payload.title || "AI Medical reminder", {
      body: payload.body || "A medical reminder is due.",
      icon: "/icon.svg",
      badge: "/favicon.svg",
      data: { url: payload.url || "/?view=reminders" },
      tag: payload.notification_id || "ai-medical-reminder",
    })
  );
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const destination = new URL(event.notification.data?.url || "/?view=reminders", self.location.origin).href;
  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((clients) => {
      const existing = clients.find((client) => new URL(client.url).origin === self.location.origin);
      if (existing) {
        return existing.navigate(destination).then(() => existing.focus());
      }
      return self.clients.openWindow(destination);
    })
  );
});

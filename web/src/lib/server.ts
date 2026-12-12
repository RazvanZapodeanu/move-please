/** Where the server is. Served by the server itself (:8000, or the quick tunnel's https URL), a page
 * talks back to its own origin (wss when the page is on https), so one static build works on the
 * laptop and through any tunnel URL. Only `next dev` on :3000 has no server behind it: there
 * NEXT_PUBLIC_WS_URL is used (default ws://127.0.0.1:8000). */
export function serverBase() {
  const { protocol, host, origin, port } = window.location;
  if (port !== "3000") return { http: origin, ws: `${protocol === "https:" ? "wss:" : "ws:"}//${host}` };
  const ws = (process.env.NEXT_PUBLIC_WS_URL || "ws://127.0.0.1:8000").replace(/\/$/, "");
  return { http: ws.replace(/^ws/, "http"), ws };
}

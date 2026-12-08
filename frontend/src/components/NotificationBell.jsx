import { useEffect, useRef, useState } from "react";
import { listMyNotifications, markAllNotificationsRead, markNotificationRead } from "../api/notifications.js";
import { useLoad } from "../hooks/useLoad.js";
import { countUnread } from "../utils/interviews.js";
import { formatDate } from "../utils/format.js";

const POLL_MS = 60000;

// Bell with an unread count and a dropdown of the newest notifications.
// Loads on mount, whenever it is opened, and once a minute.
export default function NotificationBell() {
  const { data, error, reload } = useLoad(listMyNotifications);
  const [open, setOpen] = useState(false);
  const rootRef = useRef(null);

  useEffect(() => {
    const timer = setInterval(reload, POLL_MS);
    return () => clearInterval(timer);
  }, [reload]);

  useEffect(() => {
    if (!open) return undefined;
    function onPointerDown(event) {
      if (rootRef.current && !rootRef.current.contains(event.target)) setOpen(false);
    }
    function onKeyDown(event) {
      if (event.key === "Escape") setOpen(false);
    }
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  const items = data || [];
  const unread = countUnread(items);

  function toggle() {
    if (!open) reload();
    setOpen(!open);
  }

  async function handleRead(item) {
    if (item.is_read) return;
    try {
      await markNotificationRead(item.id);
    } finally {
      reload();
    }
  }

  async function handleReadAll() {
    try {
      await markAllNotificationsRead();
    } finally {
      reload();
    }
  }

  return (
    <div className="relative" ref={rootRef}>
      <button
        type="button"
        onClick={toggle}
        className="relative inline-flex h-9 w-9 items-center justify-center rounded-full text-slate-600 transition hover:bg-slate-100 hover:text-slate-900"
        aria-label={unread > 0 ? "Notifications, " + unread + " unread" : "Notifications"}
        aria-expanded={open}
      >
        <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9" />
          <path d="M13.7 21a2 2 0 0 1-3.4 0" />
        </svg>
        {unread > 0 && (
          <span className="absolute -right-0.5 -top-0.5 inline-flex min-w-[1.1rem] items-center justify-center rounded-full bg-indigo-600 px-1 text-[0.65rem] font-semibold leading-4 text-white">
            {unread > 9 ? "9+" : unread}
          </span>
        )}
      </button>

      {open && (
        <div className="absolute right-0 z-20 mt-2 w-80 max-w-[calc(100vw-2rem)] overflow-hidden rounded-xl border border-slate-200 bg-white shadow-lg">
          <div className="flex items-center justify-between border-b border-slate-100 px-4 py-2.5">
            <p className="text-sm font-semibold text-slate-900">Notifications</p>
            <button
              type="button"
              className="text-xs font-medium text-indigo-600 hover:text-indigo-800 disabled:cursor-not-allowed disabled:text-slate-400"
              disabled={unread === 0}
              onClick={handleReadAll}
            >
              Mark all read
            </button>
          </div>
          {error ? (
            <p className="px-4 py-6 text-center text-sm text-red-700">{error}</p>
          ) : items.length === 0 ? (
            <p className="px-4 py-6 text-center text-sm text-slate-500">Nothing here yet.</p>
          ) : (
            <ul className="max-h-80 divide-y divide-slate-100 overflow-y-auto">
              {items.map((item) => (
                <li key={item.id}>
                  <button
                    type="button"
                    onClick={() => handleRead(item)}
                    className={"block w-full px-4 py-3 text-left transition hover:bg-slate-50 " + (item.is_read ? "" : "bg-indigo-50/40")}
                  >
                    <p className={"text-sm " + (item.is_read ? "text-slate-600" : "font-medium text-slate-900")}>{item.message}</p>
                    <p className="mt-0.5 text-xs text-slate-400">{formatDate(item.created_at)}</p>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}

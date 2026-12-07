/* Every timestamp the dashboard renders is Kuala Lumpur time, whatever
   timezone the browser or the server runs in. */
export const KL_TZ = "Asia/Kuala_Lumpur";

export const formatKLDateTime = (value: number | string | Date, options?: Intl.DateTimeFormatOptions) =>
  new Date(value).toLocaleString(undefined, { timeZone: KL_TZ, ...options });

export const formatKLTime = (value: number | string | Date) =>
  new Date(value).toLocaleTimeString(undefined, { timeZone: KL_TZ });

/** KL calendar date as YYYY-MM-DD (toISOString() would give the UTC date). */
export const klDateISO = () => {
  const parts = new Intl.DateTimeFormat("en-US", {
    timeZone: KL_TZ,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(new Date());
  const get = (type: string) => parts.find((p) => p.type === type)?.value ?? "";
  return `${get("year")}-${get("month")}-${get("day")}`;
};

const HHMM_RE = /^([01]\d|2[0-3]):([0-5]\d)$/;

/** Evaluate whether `now` falls inside the device's [start, end) quiet-hours window. */
export function isQuietHoursActive(
  opts: {
    enabled?: boolean;
    start?: string;
    end?: string;
    timezone?: string;
  },
  now: Date = new Date()
): boolean {
  if (!opts.enabled) return false;
  const sm = opts.start?.trim().match(HHMM_RE);
  const em = opts.end?.trim().match(HHMM_RE);
  if (!sm || !em) return false;
  const startMin = Number(sm[1]) * 60 + Number(sm[2]);
  const endMin = Number(em[1]) * 60 + Number(em[2]);
  if (startMin === endMin) return false;

  const tz = (opts.timezone || "").trim() || KL_TZ;
  let parts: Intl.DateTimeFormatPart[];
  try {
    parts = new Intl.DateTimeFormat("en-GB", {
      timeZone: tz,
      hour: "2-digit",
      minute: "2-digit",
      hourCycle: "h23",
    }).formatToParts(now);
  } catch {
    parts = new Intl.DateTimeFormat("en-GB", {
      timeZone: KL_TZ,
      hour: "2-digit",
      minute: "2-digit",
      hourCycle: "h23",
    }).formatToParts(now);
  }
  const hh = Number(parts.find((p) => p.type === "hour")?.value ?? 0);
  const mm = Number(parts.find((p) => p.type === "minute")?.value ?? 0);
  const nowMin = (hh % 24) * 60 + mm;

  if (startMin < endMin) {
    return nowMin >= startMin && nowMin < endMin;
  }
  return nowMin >= startMin || nowMin < endMin;
}

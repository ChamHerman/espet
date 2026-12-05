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

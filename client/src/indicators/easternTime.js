import { TickMarkType } from "lightweight-charts";

/** Chart times shown in US Eastern Time, whatever the timezone of the viewer */
const format = (options) => {
  const formatter = new Intl.DateTimeFormat("en-US", {
    timeZone: "America/New_York",
    hourCycle: "h23",
    ...options,
  });
  return (seconds) => formatter.format(seconds * 1000);
};

const hm = { hour: "2-digit", minute: "2-digit" };
const hms = { ...hm, second: "2-digit" };
const day = { month: "short", day: "numeric" };

const axisFormats = {
  [TickMarkType.Year]: format({ year: "numeric" }),
  [TickMarkType.Month]: format(day),
  [TickMarkType.DayOfMonth]: format(day),
  [TickMarkType.Time]: format(hm),
  [TickMarkType.TimeWithSeconds]: format(hms),
};

const crosshair = format({ ...day, ...hms });

export const formatAxisTime = (time, type) => axisFormats[type](time);
export const formatCrosshairTime = (time) => `${crosshair(time)} ET`;

/** Calendar day in New York, for telling trading days apart */
export const easternDay = format({ year: "numeric", month: "numeric", day: "numeric" });

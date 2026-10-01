export const fmtDate = (value?: string | number | Date | null): string => {
  if (!value && value !== 0) return "—";

  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";

  return date.toLocaleDateString("en-GB", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
};

export const fmtTime = (value?: string | number | Date | null): string => {
  if (!value && value !== 0) return "";

  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";

  return date.toLocaleTimeString("en-GB", {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
};

export const dateLine = (value?: string | number | Date | null) => {
  const date = fmtDate(value);
  const time = fmtTime(value);
  return { date, time };
};

export const dateCell = (value?: string | number | Date | null) => {
  const { date, time } = dateLine(value);
  return {
    date,
    time,
    label: time ? `${date} ${time}` : date,
  };
};

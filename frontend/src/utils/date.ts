export const fmtDate = (value?: string | number | Date | null): string => {
  if (!value && value !== 0) return "—";

  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";

  const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const day = String(date.getDate()).padStart(2, "0");
  return `${day} ${months[date.getMonth()]} ${date.getFullYear()}`;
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

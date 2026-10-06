import { dateLine } from "../../utils/date";
import "./EventDates.scss";

interface EventDate {
  label?: string;
  value?: string | null;
  showTime?: boolean;
}

interface EventDatesProps {
  events: EventDate[];
  variant: "card" | "cell" | "list" | "status";
}

// Formats event dates consistently, with optional labels and subdued times.
const EventDates = ({ events, variant }: EventDatesProps) => (
  <div className={`event-dates event-dates--${variant}`}>
    {events.map(({ label, value, showTime }, index) => {
      const { date, time } = dateLine(value);

      return (
        <div
          className="event-date"
          key={`${label || "date"}-${index}`}
          title={variant === "card" ? `${date}${time ? ` ${time}` : ""}` : undefined}
        >
          {label && <span className="event-date-label">{label}</span>}
          <span className="event-date-value">
            <time dateTime={value || undefined}>{date}</time>
            {time && (variant === "cell" || ((variant === "list" || variant === "status") && showTime)) && (
              <time className="event-date-time">{time}</time>
            )}
          </span>
        </div>
      );
    })}
  </div>
);

export default EventDates;
